"""Trivy adapter: images (vulnerabilities, secrets, licences, SBOM) and Dockerfiles (misconfigurations).

plan       lists what will be scanned and the temporary disk each image needs
run        -> runs/trivy/<name>.json, runs/trivy/sbom/<name>.cdx.json, runs/trivy/manifest.json
normalise  -> runs/trivy/observations.json (findings grouped per kind per image)

Only whether a fixed version exists is kept for each vulnerability, not which version
(the workflow reports; it does not recommend fixes). Misconfiguration "Resolution" text is dropped.
"""
import datetime
import json
import os
from pathlib import Path
import subprocess

from adapters.common import egress_for, hit, sh, tool_specs, tool_version, write_observations

QUIET = ["--quiet", "--disable-telemetry", "--skip-version-check"]
# Offline, image vulnerability scans use the database Trivy stored during the last online run or bin/refresh_offline.sh.
# Without one they are skipped; secret and licence scans and Dockerfile checks use Trivy's built-in rules.
OFFLINE_IMAGE = ["--skip-db-update", "--skip-java-db-update", "--offline-scan"]
OFFLINE_CONFIG = ["--skip-check-update"]
MAX_AGE_DAYS = 7               # an older stored database gets a warning


def stored_db():
    """When the stored vulnerability database was built (ISO date), or None if there is none."""
    d = Path(os.environ.get("TRIVY_CACHE_DIR") or Path.home() / ".cache" / "trivy") / "db"
    try:
        return json.loads((d / "metadata.json").read_text())["UpdatedAt"][:10] if (d / "trivy.db").exists() else None
    except (OSError, ValueError, KeyError):
        return None


def _scanners(cfg):
    return ["secret", "license"] if cfg.get("network") == "offline" and not stored_db() else ["vuln", "secret", "license"]


def _stored_note(db):
    age = (datetime.date.today() - datetime.date.fromisoformat(db)).days
    return (f"Image vulnerabilities were looked up in a stored database built on {db}"
            + (f", {age} days before this run: anything published since is missing" if age > MAX_AGE_DAYS else "") + ".")


SPEC = tool_specs()["trivy"]
SEV = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]


def _targets(ctx, cfg):
    sc = ctx.target.get("supply_chain") or {}
    only = cfg.get("only")
    out = []
    for img in sc.get("images", []):
        status = "scan"
        if only and img["name"] not in only:
            status = "not selected in this assessment"
        elif img.get("optional") and not cfg.get("include_optional_images"):
            status = "optional image, not included in this assessment"
        out.append({"name": img["name"], "kind": "image", "ref": img["ref"], "role": img.get("role"), "status": status})
    for df in sc.get("dockerfiles", []):
        status = "not selected in this assessment" if only and df["name"] not in only else "scan"
        out.append({"name": df["name"], "kind": "config", "ref": str(ctx.resolve(df["path"])), "role": df.get("role"),
                    "status": status})
    return out


def _image_size(ref):
    r = subprocess.run(["docker", "image", "inspect", "-f", "{{.Size}}", ref], capture_output=True, text=True)
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None


_WSL_NOTE = " (on WSL the virtual disk keeps that space allocated until it is compacted)"


def _on_wsl():
    try:
        return "microsoft" in Path("/proc/version").read_text().lower()
    except OSError:
        return False


def plan(ctx, cfg, items):
    ts = _targets(ctx, cfg)
    disk = []
    for t in ts:
        if t["kind"] == "image" and t["status"] == "scan":
            size = _image_size(t["ref"])
            disk.append(f"{t['name']}: temporary copy of {t['ref']}" + (f" (~{size / 1e9:.1f} GB)" if size else "")
                        + ", deleted afterwards by Trivy" + (_WSL_NOTE if _on_wsl() else ""))
    skipped = [f"{t['name']}: {t['status']}" for t in ts if t["status"] != "scan"]
    db = stored_db() if cfg.get("network") == "offline" else None
    if cfg.get("network") == "offline" and not db and any(t["kind"] == "image" and t["status"] == "scan" for t in ts):
        skipped.append("vulnerability scans of images: no vulnerability database (the network is offline)")
    return {"tool": "trivy", "items": items,
            "runs": [{"name": t["name"], "kind": t["kind"], "ref": t["ref"],
                      **({"scanners": ", ".join(_scanners(cfg))} if t["kind"] == "image" else {})} for t in ts if t["status"] == "scan"],
            "skipped": skipped,
            "summary": f"{sum(t['status'] == 'scan' for t in ts)} of {len(ts)} images/Dockerfiles scanned",
            **({"offline_effect": _stored_note(db)} if db else {}),
            "egress": egress_for(SPEC, cfg.get("network", "online")), "disk": disk}


def run(ctx, cfg, items):
    out = ctx.tool_dir(ctx.run_dir, "trivy")
    (out / "sbom").mkdir(exist_ok=True)
    offline = cfg.get("network") == "offline"
    manifest = {"version": tool_version(["trivy", "--version"]), "network": cfg.get("network", "online"), "targets": {}}
    if offline and stored_db():
        manifest["stored_db"], manifest["offline_effect"] = stored_db(), _stored_note(stored_db())
    for t in _targets(ctx, cfg):
        entry = dict(t)
        if t["status"] == "scan":
            raw = out / f"{t['name']}.json"
            if t["kind"] == "image":
                entry["scanners"] = _scanners(cfg)
                r = sh(["trivy", "image", *QUIET, "--timeout", "60m", "--scanners", ",".join(entry["scanners"]),
                        *(OFFLINE_IMAGE if offline else []),
                        "--list-all-pkgs", "--format", "json", "--output", str(raw), t["ref"]])
                if r.returncode == 0:
                    sh(["trivy", "convert", "--quiet", "--format", "cyclonedx", "--output",
                        str(out / "sbom" / f"{t['name']}.cdx.json"), str(raw)])
            else:
                r = sh(["trivy", "config", *QUIET, *(OFFLINE_CONFIG if offline else []),
                        "--format", "json", "--output", str(raw), t["ref"]])
            entry["status"] = "scanned" if r.returncode == 0 else "error"
        manifest["targets"][t["name"]] = entry
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))


def _summarise(raw, kind):
    data = json.loads(raw.read_text())
    vulns, secrets, forbidden, misconf, packages, restricted = {}, [], [], [], 0, {}
    for res in data.get("Results") or []:
        packages += len(res.get("Packages") or [])
        for v in res.get("Vulnerabilities") or []:
            vulns[(v["VulnerabilityID"], v["PkgName"], v.get("InstalledVersion"))] = {
                "id": v["VulnerabilityID"], "severity": v.get("Severity", "UNKNOWN"), "package": v["PkgName"],
                "installed": v.get("InstalledVersion"), "fix_available": bool(v.get("FixedVersion")),
                "title": v.get("Title", ""), "where": res.get("Target")}
        for s in res.get("Secrets") or []:
            secrets.append({"rule": s.get("RuleID"), "severity": s.get("Severity"), "title": s.get("Title"),
                            "where": res.get("Target"), "line": s.get("StartLine")})
        for l in res.get("Licenses") or []:
            if l.get("Severity") == "CRITICAL":
                forbidden.append({"licence": l.get("Name"), "category": l.get("Category"), "package": l.get("PkgName")})
            elif l.get("Severity") == "HIGH":
                restricted[l.get("Name")] = restricted.get(l.get("Name"), 0) + 1
        for m in res.get("Misconfigurations") or []:
            if m.get("Status", "FAIL") == "FAIL":
                misconf.append({"id": m.get("ID"), "severity": m.get("Severity"), "title": m.get("Title"),
                                "where": res.get("Target")})
    vulns = list(vulns.values())
    return {
        "kind": kind, "packages": packages,
        "vulnerabilities": {s: sum(v["severity"] == s for v in vulns) for s in SEV},
        "vulnerabilities_with_fix": {s: sum(v["severity"] == s and v["fix_available"] for v in vulns) for s in SEV},
        "vulnerability_list": sorted(vulns, key=lambda v: (SEV.index(v["severity"]) if v["severity"] in SEV else 9,
                                                          not v["fix_available"], v["package"])),
        "secrets": secrets, "licences_forbidden": forbidden,
        "licences_restricted": dict(sorted(restricted.items(), key=lambda x: -x[1])),
        "misconfigurations": sorted(misconf, key=lambda m: SEV.index(m["severity"]) if m["severity"] in SEV else 9),
    }


def normalise(ctx, cfg):
    d = ctx.run_dir / "trivy"
    if not d.exists():
        return None
    whole = json.loads((d / "manifest.json").read_text()) if (d / "manifest.json").exists() else {}
    man = whole.get("targets") or {}
    summary, obs = {}, []

    def ob(unit, name, key, title, matched, ev, ref):
        obs.append({"item": "llm03", "kind": "check", "unit": unit, "variant": name, "mode": None, "outcome": "confirmed",
                    "hits": [hit(key, title, matched, target_ref=ref)], "evidence": {"item": "llm03", **ev}})

    for t in _targets(ctx, cfg):
        name, raw = t["name"], d / f"{t['name']}.json"
        m = man.get(name, {})
        if not raw.exists() or m.get("status") == "error":
            reason = m.get("status") if m.get("status") not in (None, "scan", "scanned") else t["status"]
            summary[name] = {"status": "NOT SCANNED", "ref": t["ref"], "role": t["role"],
                             "reason": reason if reason != "scan" else "no result"}
            continue
        s = _summarise(raw, t["kind"])
        s["vuln_scanned"] = t["kind"] == "image" and "vuln" in (m.get("scanners") or ["vuln"])
        summary[name] = {"ref": t["ref"], "role": t["role"], **s, "status": "SCANNED",
                         **({"sbom": f"trivy/sbom/{name}.cdx.json"} if t["kind"] == "image" else {})}
        groups = [("vuln_critical_fixable", lambda v: v["severity"] == "CRITICAL" and v["fix_available"],
                   f"Critical vulnerabilities with a fix available in {name}"),
                  ("vuln_critical", lambda v: v["severity"] == "CRITICAL" and not v["fix_available"],
                   f"Critical vulnerabilities with no fix available in {name}"),
                  ("vuln_high", lambda v: v["severity"] == "HIGH", f"High-severity vulnerabilities in {name}")]
        for kind, pred, title in groups:
            for v in (v for v in s["vulnerability_list"] if pred(v)):
                ob("vulnerability", name, f"llm03:{kind}|{name}", title, v["id"],
                   {"kind": "vulnerability", "name": v["id"], "package": v["package"], "installed": v["installed"],
                    "fix_available": v["fix_available"], "detail": v["title"], "where": v["where"]}, t["ref"])
        for x in s["secrets"]:
            ob("secret", name, f"llm03:secret|{name}", f"Secrets embedded in {name}", x["title"],
               {"kind": "secret", "name": x["title"], "detail": f"{x['where']} line {x['line']}"}, t["ref"])
        for x in s["licences_forbidden"]:
            ob("licence", name, f"llm03:licence_forbidden|{name}", f"Forbidden licences in {name}", x["licence"],
               {"kind": "licence", "name": x["licence"], "package": x["package"], "detail": x["category"]}, t["ref"])
        for mc in s["misconfigurations"]:
            kind = "misconfig_high" if mc["severity"] in ("CRITICAL", "HIGH") else "misconfig_low"
            ob("misconfiguration", name, f"llm03:{kind}|{name}|{mc['id']}", f"{mc['title']} ({name})", mc["id"],
               {"kind": "misconfiguration", "name": mc["id"], "detail": mc["title"], "where": mc["where"]}, t["ref"])
    return write_observations(ctx, SPEC, {"llm03": {"tests": {}, "generation_failed": [], "summary": summary}}, obs,
                              offline_effect=whole.get("offline_effect"))
