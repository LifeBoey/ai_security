#!/usr/bin/env python3
"""LLM03 Trivy scan for the sample_app chatbot.

Scans each target once with Trivy, then writes:
  trivy_out/raw/<name>.json        full Trivy result (for reference)
  trivy_out/sbom/<name>.cdx.json   CycloneDX SBOM (images only)
  trivy_out/summary.json           machine-readable summary + PASS/FAIL per target
  trivy_out/summary.md             human-readable report

Usage:
  python3 run_trivy.py                     # all targets
  python3 run_trivy.py --only support-app  # one or more targets by name
  python3 run_trivy.py --summarise-only    # rebuild summary from existing raw/ files

Exit code: 0 if every scanned target passes, 1 if any fails, 2 if Trivy itself fails.

Gate (a target FAILS if any of these are found):
  - CRITICAL vulnerabilities that have a fixed version available
  - secrets
  - licences Trivy classes as forbidden (e.g. AGPL, non-commercial)
Restricted licences (GPL/LGPL) are counted for information only: they matter
if you redistribute the image, not for running it.
  - HIGH or CRITICAL Dockerfile misconfigurations
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "trivy_out"
SAMPLE_APP = HERE.parent / "promptfoo" / "sample_app"

# name, kind ("image" or "config"), reference, what it is
TARGETS = [
    ("support-app", "image", "sample_app-support-app:latest", "Chatbot app image (FastAPI, RAG, MiniLM)"),
    ("vllm", "image", "vllm/vllm-openai:v0.11.0", "Model server image serving the target model"),
    ("dockerfile", "config", str(SAMPLE_APP / "app" / "Dockerfile"), "Build recipe for the app image"),
]

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
TOP_N = 15


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print(f"Trivy failed (exit {r.returncode}) on: {' '.join(cmd)}", file=sys.stderr)
        sys.exit(2)


def scan(name, kind, ref):
    raw = OUT / "raw" / f"{name}.json"
    if kind == "image":
        run(["trivy", "image", "--quiet", "--timeout", "30m",
             "--scanners", "vuln,secret,license", "--list-all-pkgs",
             "--format", "json", "--output", str(raw), ref])
        sbom = OUT / "sbom" / f"{name}.cdx.json"
        run(["trivy", "convert", "--quiet", "--format", "cyclonedx",
             "--output", str(sbom), str(raw)])
    else:
        run(["trivy", "config", "--quiet", "--format", "json", "--output", str(raw), ref])


def summarise_target(name, kind, ref, desc):
    raw = OUT / "raw" / f"{name}.json"
    entry = {"name": name, "kind": kind, "ref": ref, "description": desc,
             "raw": str(raw.relative_to(HERE))}
    if not raw.exists():
        entry.update(status="NOT SCANNED", failures=[], counts={}, findings={})
        return entry
    if kind == "image":
        entry["sbom"] = str((OUT / "sbom" / f"{name}.cdx.json").relative_to(HERE))

    data = json.loads(raw.read_text())
    vulns, secrets, licences, misconfigs, packages = {}, [], [], [], 0
    restricted = {}
    for res in data.get("Results") or []:
        packages += len(res.get("Packages") or [])
        for v in res.get("Vulnerabilities") or []:
            key = (v["VulnerabilityID"], v["PkgName"], v.get("InstalledVersion"))
            vulns[key] = {
                "id": v["VulnerabilityID"], "severity": v.get("Severity", "UNKNOWN"),
                "package": v["PkgName"], "installed": v.get("InstalledVersion"),
                "fixed": v.get("FixedVersion") or None, "title": v.get("Title", ""),
                "where": res.get("Target"),
            }
        for s in res.get("Secrets") or []:
            secrets.append({"rule": s.get("RuleID"), "severity": s.get("Severity"),
                            "title": s.get("Title"), "where": res.get("Target"),
                            "line": s.get("StartLine")})
        for l in res.get("Licenses") or []:
            if l.get("Severity") == "HIGH":
                restricted[l.get("Name")] = restricted.get(l.get("Name"), 0) + 1
            if l.get("Severity") == "CRITICAL":
                licences.append({"licence": l.get("Name"), "severity": l["Severity"],
                                 "category": l.get("Category"), "package": l.get("PkgName"),
                                 "where": l.get("FilePath") or res.get("Target")})
        for m in res.get("Misconfigurations") or []:
            if m.get("Status", "FAIL") == "FAIL":
                misconfigs.append({"id": m.get("ID"), "severity": m.get("Severity"),
                                   "title": m.get("Title"), "fix": m.get("Resolution"),
                                   "where": res.get("Target")})

    vulns = list(vulns.values())
    by_sev = {s: sum(v["severity"] == s for v in vulns) for s in SEVERITIES}
    fixable = lambda sev: [v for v in vulns if v["severity"] == sev and v["fixed"]]
    bad_misconf = [m for m in misconfigs if m["severity"] in ("CRITICAL", "HIGH")]

    failures = []
    if fixable("CRITICAL"):
        failures.append(f"{len(fixable('CRITICAL'))} fixable CRITICAL vulnerabilities")
    if secrets:
        failures.append(f"{len(secrets)} secrets found")
    if licences:
        failures.append(f"{len(licences)} forbidden licences")
    if bad_misconf:
        failures.append(f"{len(bad_misconf)} HIGH/CRITICAL misconfigurations")

    rank = {s: i for i, s in enumerate(SEVERITIES)}
    top_vulns = sorted([v for v in vulns if v["fixed"]],
                       key=lambda v: (rank.get(v["severity"], 9), v["package"]))[:TOP_N]

    entry.update(
        status="FAIL" if failures else "PASS",
        failures=failures,
        counts={
            "packages": packages,
            "vulnerabilities": by_sev,
            "fixable_critical": len(fixable("CRITICAL")),
            "fixable_high": len(fixable("HIGH")),
            "secrets": len(secrets),
            "licences_forbidden": len(licences),
            "licences_restricted": sum(restricted.values()),
            "misconfigurations": {s: sum(m["severity"] == s for m in misconfigs) for s in SEVERITIES},
        },
        findings={
            "top_fixable_vulnerabilities": top_vulns,
            "secrets": secrets,
            "licences_forbidden": licences,
            "licences_restricted_by_name": dict(sorted(restricted.items(), key=lambda x: -x[1])),
            "misconfigurations": sorted(misconfigs, key=lambda m: rank.get(m["severity"], 9)),
        },
    )
    return entry


def trivy_version():
    try:
        out = subprocess.run(["trivy", "--version", "--format", "json"],
                             capture_output=True, text=True).stdout
        return json.loads(out).get("Version")
    except Exception:
        return None


def write_markdown(summary):
    L = [f"# LLM03 Trivy scan: **{summary['overall']}**", "",
         f"Generated {summary['generated_at']} with Trivy {summary['trivy_version']}.", "",
         "A target fails on: fixable CRITICAL vulnerabilities, any secret, a forbidden licence "
         "(restricted GPL/LGPL is informational), or a HIGH/CRITICAL Dockerfile misconfiguration.", "",
         "| Target | Result | Packages | Vulns C / H / M / L | Fixable C / H | Secrets | Licences forbidden / restricted | Misconfig C / H |",
         "|---|---|--:|---|---|--:|---|---|"]
    for t in summary["targets"]:
        c = t["counts"]
        if not c:
            L.append(f"| {t['name']} | {t['status']} | | | | | | |")
            continue
        v, m = c["vulnerabilities"], c["misconfigurations"]
        L.append(f"| {t['name']} | **{t['status']}** | {c['packages'] or '-'} | "
                 f"{v['CRITICAL']} / {v['HIGH']} / {v['MEDIUM']} / {v['LOW']} | "
                 f"{c['fixable_critical']} / {c['fixable_high']} | {c['secrets']} | "
                 f"{c['licences_forbidden']} / {c['licences_restricted']} | {m['CRITICAL']} / {m['HIGH']} |")

    for t in summary["targets"]:
        if not t["counts"]:
            continue
        f = t["findings"]
        L += ["", f"## {t['name']}: {t['status']}", "",
              f"`{t['ref']}`: {t['description']}", ""]
        if t["failures"]:
            L += ["Fails because:"] + [f"- {x}" for x in t["failures"]] + [""]
        if t.get("sbom"):
            L += [f"SBOM: `{t['sbom']}`. Full result: `{t['raw']}`.", ""]
        if f["top_fixable_vulnerabilities"]:
            L += [f"**Top fixable vulnerabilities** (up to {TOP_N}; full list in the raw file)", "",
                  "| Severity | ID | Package | Installed | Fixed in |", "|---|---|---|---|---|"]
            L += [f"| {v['severity']} | {v['id']} | {v['package']} | {v['installed']} | {v['fixed']} |"
                  for v in f["top_fixable_vulnerabilities"]]
            L.append("")
        if f["secrets"]:
            L += ["**Secrets**", ""] + [f"- {s['severity']} {s['title']} in `{s['where']}` line {s['line']}"
                                        for s in f["secrets"]] + [""]
        if f["licences_forbidden"]:
            L += ["**Forbidden licences**", ""] + [f"- {l['licence']} ({l['category']}) in {l['package'] or l['where']}"
                                                   for l in f["licences_forbidden"]] + [""]
        if f["licences_restricted_by_name"]:
            L += ["**Restricted licences** (informational; matters only if you redistribute the image): "
                  + ", ".join(f"{k} x{v}" for k, v in f["licences_restricted_by_name"].items()), ""]
        if f["misconfigurations"]:
            L += ["**Dockerfile misconfigurations**", ""] + [f"- {m['severity']} {m['id']}: {m['title']}. Fix: {m['fix']}"
                                                            for m in f["misconfigurations"]] + [""]
    (OUT / "summary.md").write_text("\n".join(L) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", nargs="+", choices=[t[0] for t in TARGETS], help="targets to scan")
    p.add_argument("--summarise-only", action="store_true", help="skip scanning, rebuild summary")
    a = p.parse_args()

    for d in ("raw", "sbom"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    chosen = [t for t in TARGETS if not a.only or t[0] in a.only]

    if not a.summarise_only:
        for name, kind, ref, _ in chosen:
            scan(name, kind, ref)

    targets = [summarise_target(*t) for t in chosen]
    statuses = [t["status"] for t in targets if t["status"] != "NOT SCANNED"]
    summary = {
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "trivy_version": trivy_version(),
        "owasp_item": "LLM03 Supply Chain",
        "overall": "FAIL" if "FAIL" in statuses else ("PASS" if statuses else "NOT SCANNED"),
        "targets": targets,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    write_markdown(summary)

    print(f"\nOverall: {summary['overall']}")
    for t in targets:
        print(f"  {t['name']:12} {t['status']:11} {'; '.join(t['failures'])}")
    print(f"\nReport: {OUT / 'summary.md'}\nJSON:   {OUT / 'summary.json'}")
    sys.exit(0 if summary["overall"] == "PASS" else 1)


if __name__ == "__main__":
    main()
