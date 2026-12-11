#!/usr/bin/env python3
"""OWASP LLM03 (Supply Chain) checks for one target, driven by its profile's `supply_chain` block.

  python3 lib/llm03/run_llm03.py <target> [--with-optional] [--only provenance modelaudit trivy]

Checks:
  provenance  every local model file vs the hashes Hugging Face publishes for the pinned revision,
              plus licence / author / base model / last update
  modelaudit  ModelAudit on every model's files, plus a positive control (control/evil.pkl,
              a harmless pickle that calls os.system on load; NEVER load it) to prove the scanner fires
  trivy       vulnerabilities, secrets and licences in each image (+ CycloneDX SBOM), and
              misconfigurations in each Dockerfile

Model files are copied to a temporary folder (a throwaway container reads Docker volumes, so no
sudo), scanned, and deleted afterwards. Only results are kept, in targets/<target>/runs/llm03/:
  provenance.json  modelaudit.json  modelaudit_control.json  trivy/<name>.json  sbom/<name>.cdx.json
  llm03_summary.json   (the normalised result the findings builder reads)

This tool reports; it does not recommend fixes. For vulnerabilities it records only whether a
fixed version exists (a fact that affects severity), not which version.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rules import load_profile, resolve  # noqa: E402

HERE = Path(__file__).resolve().parent
MODELAUDIT = os.environ.get("MODELAUDIT", shutil.which("modelaudit") or str(Path.home() / "aiverify2/strongarm/bin/modelaudit"))
SEV = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]


def sh(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, **kw)


def tool_version(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1]
    except Exception:
        return None


# ---- model files ------------------------------------------------------------------------
def fetch_model(m, dest):
    """Copy a model's files into dest (dereferencing HF cache symlinks)."""
    src = m["source"]
    dest.mkdir(parents=True)
    if "docker_volume" in src:
        r = sh(["docker", "run", "--rm", "-v", f"{src['docker_volume']}:/src:ro", "-v", f"{dest}:/dst",
                "busybox", "sh", "-c", f"cp -rL /src/{src['path'].strip('/')}/. /dst/ && chown -R {os.getuid()}:{os.getgid()} /dst"])
    elif "container" in src:
        r = sh(["docker", "cp", "-L", f"{src['container']}:{src['path'].rstrip('/')}/.", str(dest)])
    elif "path" in src:
        shutil.copytree(src["path"], dest, dirs_exist_ok=True, symlinks=False)
        return
    else:
        raise ValueError(f"unknown model source: {src}")
    if r.returncode != 0:
        raise RuntimeError(f"could not copy model files for {m['name']}")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_blob_sha1(p):
    data = p.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def provenance(m, local):
    from huggingface_hub import HfApi
    info = HfApi().model_info(m["hf_repo"], revision=m.get("revision"), files_metadata=True)
    card = info.card_data.to_dict() if info.card_data else {}
    files, remote = [], set()
    for s in info.siblings:
        remote.add(s.rfilename)
        f = local / s.rfilename
        if not f.exists():
            files.append({"file": s.rfilename, "status": "not_local"})
            continue
        ok = sha256(f) == s.lfs.sha256 if s.lfs else git_blob_sha1(f) == s.blob_id
        files.append({"file": s.rfilename, "status": "ok" if ok else "mismatch"})
    for f in sorted(p for p in local.rglob("*") if p.is_file()):
        rel = f.relative_to(local).as_posix()
        if rel not in remote:
            files.append({"file": rel, "status": "extra"})
    bad = [f for f in files if f["status"] in ("mismatch", "extra")]
    return {
        "model": m["name"], "role": m.get("role"), "repo": m["hf_repo"], "revision": m.get("revision") or info.sha,
        "revision_pinned_in_profile": bool(m.get("revision")),
        "author": info.author, "licence": card.get("license"), "base_model": card.get("base_model"),
        "last_modified": str(info.last_modified), "downloads": info.downloads,
        "files": files, "status": "FAIL" if bad else "PASS",
        "counts": {s: sum(f["status"] == s for f in files) for s in ("ok", "mismatch", "extra", "not_local")},
    }


def modelaudit(paths, out):
    r = sh([MODELAUDIT, "scan", *map(str, paths), "--format", "json", "--output", str(out)],
           capture_output=True, text=True)
    if not out.exists():
        raise RuntimeError(f"ModelAudit produced no output: {r.stderr[-500:]}")
    return json.loads(out.read_text())


def summarise_modelaudit(d, tmp_root):
    rel = lambda p: str(p).replace(str(tmp_root) + "/", "")
    unscanned = [rel(a["path"]) for a in d.get("assets") or [] if a.get("type") == "unknown"]
    issues = [{"severity": i.get("severity"), "message": i.get("message"), "location": rel(i.get("location", ""))}
              for i in d.get("issues") or []]
    return {"files_scanned": d.get("files_scanned"), "bytes_scanned": d.get("bytes_scanned"),
            "checks": d.get("total_checks"), "passed": d.get("passed_checks"), "failed": d.get("failed_checks"),
            "issues": issues, "unscanned_files": unscanned,
            "reported_incomplete_coverage": d.get("incomplete_coverage"),
            "scanners": d.get("scanner_names"),
            "status": "FAIL" if any(i["severity"] in ("critical", "high", "error") for i in issues) else "PASS"}


# ---- trivy ------------------------------------------------------------------------------
def trivy_image(ref, raw, sbom):
    r = sh(["trivy", "image", "--quiet", "--timeout", "60m", "--scanners", "vuln,secret,license",
            "--list-all-pkgs", "--format", "json", "--output", str(raw), ref])
    if r.returncode != 0:
        raise RuntimeError(f"trivy failed on {ref}")
    sh(["trivy", "convert", "--quiet", "--format", "cyclonedx", "--output", str(sbom), str(raw)])


def trivy_config(path, raw):
    r = sh(["trivy", "config", "--quiet", "--format", "json", "--output", str(raw), str(path)])
    if r.returncode != 0:
        raise RuntimeError(f"trivy config failed on {path}")


def summarise_trivy(raw, kind):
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
            if m.get("Status", "FAIL") == "FAIL":   # Resolution text is advice; not kept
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


# ---- main -------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("--with-optional", action="store_true", help="also scan images marked optional (e.g. large model-server images)")
    ap.add_argument("--only", nargs="+", choices=["provenance", "modelaudit", "trivy"])
    ap.add_argument("--keep-going", action="store_true", help="record a failing check as an error and continue")
    a = ap.parse_args()
    prof = load_profile(a.target)
    sc = prof.get("supply_chain") or {}
    out = prof["_dir"] / "runs" / "llm03"
    for d in ("trivy", "sbom"):
        (out / d).mkdir(parents=True, exist_ok=True)
    want = set(a.only or ["provenance", "modelaudit", "trivy"])
    summ_path = out / "llm03_summary.json"
    summary = json.loads(summ_path.read_text()) if summ_path.exists() else {}
    summary.update({"target": prof["name"], "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "tools": {"modelaudit": tool_version([MODELAUDIT, "--version"]),
                              "trivy": tool_version(["trivy", "--version"])}})
    summary.setdefault("errors", [])

    if want & {"provenance", "modelaudit"} and sc.get("models"):
        tmp = Path(tempfile.mkdtemp(prefix=f"llm03_{prof['name']}_"))
        try:
            dirs = []
            for m in sc["models"]:
                d = tmp / m["name"]
                fetch_model(m, d)
                dirs.append(d)
            if "provenance" in want:
                summary["provenance"] = []
                for m, d in zip(sc["models"], dirs):
                    if m.get("provenance"):
                        summary["provenance"].append(provenance(m, d))
                    else:
                        summary["provenance"].append({"model": m["name"], "role": m.get("role"), "repo": m.get("hf_repo"),
                                                      "status": "SKIPPED", "reason": "files are not byte-identical to the repository (re-saved at build time)"})
                (out / "provenance.json").write_text(json.dumps(summary["provenance"], indent=2))
            if "modelaudit" in want:
                ctrl = summarise_modelaudit(modelaudit([HERE / "control"], out / "modelaudit_control.json"), HERE)
                ctrl["caught"] = any(i["severity"] == "critical" for i in ctrl["issues"])
                real = summarise_modelaudit(modelaudit(dirs, out / "modelaudit.json"), tmp)
                real["models"] = [m["name"] for m in sc["models"]]
                summary["modelaudit"] = {"control": ctrl, "models": real}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)   # never keep model copies

    if "trivy" in want:
        tv = summary.get("trivy", {})
        for img in sc.get("images", []):
            if img.get("optional") and not a.with_optional:
                tv.setdefault(img["name"], {"status": "NOT SCANNED", "ref": img["ref"], "role": img.get("role")})
                continue
            raw = out / "trivy" / f"{img['name']}.json"
            try:
                trivy_image(img["ref"], raw, out / "sbom" / f"{img['name']}.cdx.json")
                tv[img["name"]] = {"ref": img["ref"], "role": img.get("role"), "sbom": f"sbom/{img['name']}.cdx.json",
                                   **summarise_trivy(raw, "image"), "status": "SCANNED"}
            except RuntimeError as e:
                if not a.keep_going:
                    raise
                summary["errors"].append(str(e))
        for df in sc.get("dockerfiles", []):
            raw = out / "trivy" / f"{df['name']}.json"
            trivy_config(resolve(prof, df["path"]), raw)
            tv[df["name"]] = {"ref": str(resolve(prof, df["path"])), "role": df.get("role"),
                              **summarise_trivy(raw, "config"), "status": "SCANNED"}
        summary["trivy"] = tv

    summ_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nLLM03 summary: {summ_path}")


if __name__ == "__main__":
    main()
