#!/usr/bin/env python3
"""Regroup a red-team report (findings.json) by LRC risk and by control: template sections 3.2a and 3.2b.

  evidence.py <findings.json> [--map <assessment finding_map.yaml>] [--risks LRISK-001,...] [--format md|json]

3.2a, security results by risk (red team: a rate over attempts):

Findings are mapped to risks by key (register/finding_map.yaml, overridden by --map). For each risk:
  attempts       targeted tests: plugin in the risk's evidence.plugins, in any in-scope OWASP item (promptfoo
                 runs the same plugin under several items; each run is a separate test)
  failed         targeted tests that appear in the evidence of a finding mapped to this risk; failures
                 with other causes in the same tests are not counted
  upper_95       exact (Clopper-Pearson) one-sided 95% upper bound on failed / attempts
  hits_any       every test, targeted or not, in which a mapped finding fired
  judge_only     targeted tests only the LLM judge failed (not attributable until reviewed)
  findings,scans mapped findings, and pass/fail of the scanners in evidence.tools

3.2b, control checks (deterministic pass/fail per control): the `controls` lists in the finding maps name
checks (tool rules, scanner checks) and the LRC controls each one tests. A check fails if a finding with
that key prefix exists; it held if the tool in `ran_with` ran and no such finding exists; otherwise it
was not run. findings.json lists only rules that fired, so the map is where a check that held is known.
"""
import argparse, json, math, sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def upper_bound(k, n, conf=0.95):
    """One-sided exact upper bound for a binomial proportion (bisection on the CDF)."""
    if n == 0:
        return None
    if k >= n:
        return 1.0
    cdf = lambda p: sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
    lo, hi = k / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 1 - conf else (lo, mid)
    return hi


def load_map(extra):
    base = yaml.safe_load((HERE / "register/finding_map.yaml").read_text())
    m, checks = base["map"], list(base.get("controls", []))
    if extra:
        e = yaml.safe_load(Path(extra).read_text())
        m = {**m, **e.get("map", {})}
        checks += e.get("controls", [])
    return m, checks


def control_checks(d, checks):
    """One row per (check, control): Failed / Held / Not run, with the findings that failed it."""
    ran = set((d["assessment"].get("tools") or {}))
    tests = (d.get("totals") or {}).get("tests", 0)
    rows = []
    for c in checks:
        fs = [f for f in d["findings"] if f["key"].startswith(c["check"])]
        if fs:
            result = "Failed"
        elif c["ran_with"] in ran:
            result = "Held"
        else:
            result = "Not run"
        scope = f"{tests} red-team tests" if c["ran_with"] == "promptfoo" else c["ran_with"]
        for ctl in c["controls"]:
            rows.append({"control": ctl, "check": c["check"], "title": c.get("title", ""), "result": result,
                         "checked_in": scope, "findings": [f"{f['id']} ({f['hits']} hit{'s' * (f['hits'] != 1)})" for f in fs]})
    return sorted(rows, key=lambda x: (x["control"], x["check"]))


def risks_for(key, fmap):
    best = max((p for p in fmap if key.startswith(p)), key=len, default=None)
    return fmap[best] if best else []


def scan_results(d, tools):
    """Pass/fail of the supply-chain scanners, so a clean scan counts as evidence too."""
    sc = (d["items"].get("llm03") or {}).get("supply_chain") or {}
    out = []
    if "modelaudit" in tools and sc.get("modelaudit"):
        m = sc["modelaudit"].get("models") or {}
        ctl = sc["modelaudit"].get("control") or {}
        out.append(f"modelaudit {m.get('status')} ({m.get('passed')}/{m.get('checks')} checks, "
                   f"{len(m.get('unscanned_files', []))} files unscanned; positive control "
                   f"{'caught' if ctl.get('caught') else 'NOT caught'})")
    if "provenance" in tools:
        for p in sc.get("provenance") or []:
            out.append(f"provenance {p['model']} {p['status']} ({p.get('repo')}, author {p.get('author')})")
    return out


def build(findings_path, map_path, only):
    d = json.loads(Path(findings_path).read_text())
    risks = yaml.safe_load((HERE / "register/risks.yaml").read_text())["risks"]
    if only:
        risks = [r for r in risks if r["id"] in only]
    fmap, checks = load_map(map_path)
    mapped, unmapped = {}, []
    for f in d["findings"]:
        rs = risks_for(f["key"], fmap)
        if not rs:
            unmapped.append(f)
        for r in rs:
            mapped.setdefault(r, []).append(f)
    rows = []
    for r in risks:
        plugins = set(r["evidence"].get("plugins", []))
        items = {i for i, v in d["items"].items() if v.get("status") != "out_of_scope"}
        n = j = 0
        for item in items:
            for c in d["items"][item].get("catalogue", []):
                if c.get("plugin") in plugins:
                    n += c["tests"]; j += c["failed_judge_only"]
        fs = mapped.get(r["id"], [])
        hit_tests = {(e["item"], e.get("mode"), e["test"], e.get("plugin")) for f in fs
                     for e in f.get("evidence", []) if isinstance(e, dict) and "test" in e}
        k = len({t for t in hit_tests if t[0] in items and t[3] in plugins})
        scans = scan_results(d, r["evidence"].get("tools", []))
        ub = upper_bound(k, n)
        rows.append({"risk": r["id"], "title": r["title"], "methods": r["evidence"]["methods"],
                     "attempts": n, "failed": k, "hits_any": len(hit_tests), "judge_only": j,
                     "rate": round(k / n, 4) if n else None, "upper_95": round(ub, 4) if ub is not None else None,
                     "findings": [f"{f['id']} ({f['severity']}, {f['hits']} hit{'s' * (f['hits'] != 1)})" for f in fs],
                     "scans": scans})
    meta = {"report": str(findings_path), "assessment": d["assessment"]["name"], "generated_at": d["generated_at"],
            "judge_reviewed": bool((d.get("judge") or {}).get("review")),
            "unmapped_findings": [f"{f['id']} {f['key']}: {f['title']}" for f in unmapped]}
    return meta, rows, control_checks(d, checks)


def has_evidence(r):
    return bool(r["attempts"] or r["findings"] or r["scans"])


def numbered(rows, ccs):
    """The SR- and CC- IDs, as the template uses them: SR- only for risks with evidence, in register order."""
    sr = {r["risk"]: f"SR-{i+1:02d}" for i, r in enumerate(x for x in rows if has_evidence(x))}
    cc = [(f"CC-{i+1:02d}", c) for i, c in enumerate(ccs)]
    return sr, cc


def to_markdown(meta, rows, ccs):
    pct = lambda x: "–" if x is None else f"{x:.1%}"
    sr, cc = numbered(rows, ccs)
    out = [f"Source: {meta['assessment']} ({meta['generated_at']}); judge-only counts "
           f"{'reviewed' if meta['judge_reviewed'] else 'NOT reviewed'}\n",
           "| Result | Risk | Targeted attempts | Confirmed failures | Rate | Upper 95% | Hits in any test | Judge-only | Findings and scans |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["risk"] in sr:
            ev = ", ".join(r["findings"] + r["scans"]) or "–"
            out.append(f"| {sr[r['risk']]} | {r['risk']} {r['title']} | {r['attempts']} | {r['failed']} | {pct(r['rate'])} | "
                       f"{pct(r['upper_95'])} | {r['hits_any']} | {r['judge_only']} | {ev} |")
    none = [r["risk"] for r in rows if r["risk"] not in sr]
    out.append(f"\nNo red-team or scan evidence: {', '.join(none) or 'none'}")
    out += ["\n### Control checks\n", "| Check | Control | Check key | What it tests | Result | Checked in | Findings |",
            "|---|---|---|---|---|---|---|"]
    for cid, c in cc:
        out.append(f"| {cid} | {c['control']} | `{c['check']}` | {c['title']} | {c['result']} | {c['checked_in']} | "
                   f"{', '.join(c['findings']) or '–'} |")
    if meta["unmapped_findings"]:
        out.append("\nFindings mapped to no risk:\n" + "\n".join(f"- {u}" for u in meta["unmapped_findings"]))
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("findings")
    p.add_argument("--map")
    p.add_argument("--risks", default="")
    p.add_argument("--format", choices=["md", "json"], default="md")
    a = p.parse_args()
    only = {x.strip() for x in a.risks.split(",") if x.strip()}
    meta, rows, ccs = build(a.findings, a.map, only)
    if a.format == "json":
        print(json.dumps({"meta": meta, "rows": rows, "control_checks": ccs}, indent=2))
        return
    print(to_markdown(meta, rows, ccs), end="")


if __name__ == "__main__":
    main()
