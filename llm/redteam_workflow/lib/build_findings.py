"""Build one findings.json for an assessment from every tool's normalised observations.

Tool-agnostic: it reads only runs/<tool>/observations.json (schema owasp-llm-observations/1),
the assessment's scope, the tool files and the severity table.

- Confirmed findings come only from observations with rule or scanner hits. They are grouped by
  root cause (the hit key): one finding, many hits.
- Unverified leads are observations that only an LLM judge failed. Up to 10 per item are embedded,
  spread across units (plugins).
- The tool reports; it never recommends fixes.
"""
import json
from collections import Counter, defaultdict

import yaml

from adapters.common import LIB, clip, framework, now, tool_specs

LEADS_PER_ITEM = 10
EXAMPLES_PER_GROUP = 3


class Severity:
    def __init__(self, target):
        doc = yaml.safe_load((LIB / "severity.yaml").read_text())
        self.table = {**doc["defaults"], **(target.get("severity") or {})}
        self.order = doc["order"]

    def __call__(self, key):
        key = key.split("|")[0]
        if key in self.table:
            return self.table[key]
        return self.table.get(key.split(":")[0] + ":*", "low")

    def rank(self, s):
        return self.order.index(s) if s in self.order else 9


def scope_of(ctx, fw):
    sc = ctx.assessment.get("scope") or {}
    include = sc.get("include") or list(fw["items"])
    exclude = sc.get("exclude") or {}
    return [i for i in fw["items"] if i in include and i not in exclude], exclude


def build(ctx, cfgs):
    """cfgs: {tool: resolved settings} for the tools enabled in this assessment."""
    fw, specs, sev = framework(), tool_specs(), Severity(ctx.target)
    in_scope, exclude = scope_of(ctx, fw)
    docs = {}
    for p in sorted(ctx.run_dir.glob("*/observations.json")):
        d = json.loads(p.read_text())
        docs[d["tool"]] = d

    groups, leads = {}, defaultdict(list)
    cat = defaultdict(lambda: defaultdict(lambda: {"tests": 0, "failed_rule": 0, "failed_judge_only": 0, "examples": []}))
    stats = Counter()
    for tool, d in docs.items():
        for o in d["observations"]:
            item = o["item"]
            if o["kind"] == "test":
                c = cat[item][(tool, o["unit"], o.get("variant"))]
                c["tests"] += 1
                if len(c["examples"]) < EXAMPLES_PER_GROUP:
                    c["examples"].append({"mode": o.get("mode"), "attack": clip(o["evidence"].get("attack"), 500)})
                stats["tests"] += 1
                j = o.get("judge") or {}
                stats["grader_errors"] += j.get("grader_errors", 0)
                if o["outcome"] != "pass":
                    stats["failed"] += 1
            for h in o.get("hits") or []:
                f = groups.setdefault(h["key"], {"key": h["key"], "title": h["title"], "severity": sev(h["key"]),
                                                 "source": d["source"], "tool": tool, "status": "confirmed", "hits": 0,
                                                 "by_item": Counter(), "evidence": []})
                if h.get("target_ref"):
                    f["target_ref"] = h["target_ref"]
                f["hits"] += 1
                f["by_item"][item] += 1
                f["evidence"].append({**o["evidence"], "matched": h["matched"]} if o["kind"] == "test" else o["evidence"])
            if o["kind"] == "test":
                if o["outcome"] == "confirmed":
                    cat[item][(tool, o["unit"], o.get("variant"))]["failed_rule"] += 1
                    stats["confirmed_tests"] += 1
                    j = o.get("judge") or {}
                    if j.get("verdicts") and not j.get("failed"):
                        stats["judge_passed_confirmed"] += 1
                elif o["outcome"] == "lead":
                    cat[item][(tool, o["unit"], o.get("variant"))]["failed_judge_only"] += 1
                    stats["judge_only"] += 1
                    leads[item].append(o["evidence"])

    findings = list(groups.values())
    for f in findings:
        f["by_item"] = dict(f["by_item"])
        f["items"] = sorted(f["by_item"])
    findings.sort(key=lambda f: (sev.rank(f["severity"]), -f["hits"]))
    for i, f in enumerate(findings, 1):
        f["id"] = f"F{i:02d}"

    def sample(ls):
        by_unit = defaultdict(list)
        for l in ls:
            by_unit[l.get("plugin") or "?"].append(l)
        pick = []
        while len(pick) < LEADS_PER_ITEM and any(by_unit.values()):
            for u in sorted(by_unit):
                if by_unit[u] and len(pick) < LEADS_PER_ITEM:
                    pick.append(by_unit[u].pop(0))
        return pick

    items = {}
    for it, meta in fw["items"].items():
        covering = [t for t in cfgs if it in (specs[t].get("covers") or {})]
        ran = [t for t, d in docs.items() if it in d["items"]]
        conf = [f for f in findings if it in f["by_item"]]
        lead_total = len(leads.get(it, []))
        if it not in in_scope:
            status, reason = "out_of_scope", exclude.get(it) or "Not included in this assessment's scope."
        elif conf:
            status, reason = "vulnerable", None
        elif ran:
            status, reason = ("leads_only" if lead_total else "no_findings"), None
        else:
            status = "not_tested"
            reason = ("No tool enabled in this assessment covers this item." if not covering
                      else "In scope, but no results yet.")
        tests, gen_failed, summaries = Counter(), set(), {}
        for t in ran:
            I = docs[t]["items"][it]
            tests.update(I.get("tests") or {})
            gen_failed |= set(I.get("generation_failed") or [])
            if I.get("summary") is not None:
                summaries[t] = I["summary"]
        catalogue = []
        for (t, u, v), c in sorted(cat.get(it, {}).items(), key=lambda x: (x[0][0], x[0][1], str(x[0][2]))):
            catalogue.append({"tool": t, "plugin": u, "strategy": v,
                              "plugin_desc": (specs[t].get("unit_descriptions") or {}).get(u, ""),
                              "strategy_desc": (specs[t].get("variant_descriptions") or {}).get(v, ""), **c})
        supporting = []
        for t in cfgs:
            cov = (specs[t].get("covers") or {}).get(it) or {}
            via = [v for v in cov.get("via_items") or [] if v in in_scope]
            if via:
                supporting.append({"tool": specs[t]["title"], "via_items": via, "note": " ".join(str(cov.get("note", "")).split())})
        items[it] = {
            "title": meta["title"], "summary": meta.get("summary"), "status": status, "status_reason": reason,
            "max_severity": min((f["severity"] for f in conf), key=sev.rank, default=None),
            "tools": [docs[t]["title"] for t in ran], "tests": dict(tests),
            "findings": [f["id"] for f in conf],
            "unverified_leads": {"total": lead_total, "shown": sample(leads.get(it, []))},
            "catalogue": catalogue, "generation_failed": sorted(gen_failed),
            "supply_chain": summaries or None, "supporting_evidence": supporting,
            # kept for the report's LLM03 section
            "behavioural_evidence": [x for s in supporting for x in s["via_items"]],
        }

    pf = cfgs.get("promptfoo") or {}
    a = ctx.assessment
    plan_p = ctx.plan_dir / "plan.json"
    plan = json.loads(plan_p.read_text()) if plan_p.exists() else {}
    skipped = [{"tool": specs[t]["title"], "what": s} for t, p in (plan.get("tools") or {}).items()
               for s in p.get("skipped") or [] if t in specs]
    network = next((c.get("network") for c in cfgs.values() if c.get("network")), a.get("network") or "online")
    runs = [r for d in docs.values() for r in d.get("runs") or []]
    doc = {
        "schema": "owasp-llm-findings/2",
        "generated_at": now(),
        "framework": {"name": fw["framework"], "version": fw["version"], "url": fw.get("url")},
        "target": {"name": ctx.target["name"], "title": ctx.target["title"],
                   "description": " ".join(ctx.target.get("description", "").split()),
                   "model": ctx.target["target"].get("model_label"),
                   "attacker_judge": (pf.get("judge") or {}).get("label"),
                   "purpose": " ".join(ctx.target.get("purpose", "").split())},
        "assessment": {"name": a["name"], "date": str(a.get("date", "")), "requested_by": a.get("requested_by"),
                       "objective": " ".join(str(a.get("objective", "")).split()),
                       "remarks": " ".join(str(a.get("remarks", "")).split()) or None,
                       "network": network, "skipped": skipped,
                       "offline_effects": ({specs[t]["title"]: " ".join(str((specs[t].get("offline") or {}).get("effect", "")).split())
                                            for t in cfgs} if network == "offline" else {}),
                       "in_scope": in_scope, "excluded": exclude,
                       "tools": {t: specs[t]["title"] for t in cfgs}},
        "runs": runs,
        "totals": {"tests": stats["tests"], "failed": stats["failed"], "confirmed_tests": stats["confirmed_tests"],
                   "judge_only_tests": stats["judge_only"], "findings": len(findings),
                   "by_severity": dict(Counter(f["severity"] for f in findings))},
        "judge": {"label": (pf.get("judge") or {}).get("label"), "grader_errors": stats["grader_errors"],
                  "confirmed_tests": stats["confirmed_tests"], "judge_passed_confirmed": stats["judge_passed_confirmed"],
                  "judge_only_tests": stats["judge_only"]},
        "items": items,
        "findings": findings,
    }
    ctx.report_dir.mkdir(parents=True, exist_ok=True)
    (ctx.report_dir / "findings.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"findings.json: {len(findings)} findings, {stats['tests']} tests, "
          f"{stats['confirmed_tests']} confirmed / {stats['judge_only']} judge-only")
    return doc
