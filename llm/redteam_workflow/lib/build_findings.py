"""Build one findings.json for an assessment from every tool's normalised observations.

Tool-agnostic: it reads only runs/<tool>/observations.json (schema owasp-llm-observations/1),
the assessment's scope, the tool files and the severity table.

- Confirmed findings come only from observations with rule or scanner hits. They are grouped by
  root cause (the hit key): one finding, many hits.
- Unverified leads are observations that only an LLM judge failed. Up to 10 per item are embedded,
  spread across units (plugins).
- A person's review of the judge (review.yaml, written by lib/review.py) is folded in: each reviewed lead
  carries its verdict, judge passes marked "missed" are listed per item, and `judge.review` holds the
  judge's measured precision and estimated miss rate.
- With `confirm_by_review: true` in assessment.yaml, a test a person marked "real" or "missed" becomes a finding of
  its own (status confirmed_by_person, one per tool and plugin or probe). Assessments without it keep their leads.
- Tests that fit no OWASP item (item "other") go in `outside_owasp` and never change an item's status.
- The tool reports; it never recommends fixes.
"""
import json
from collections import Counter, defaultdict

import yaml

from adapters.common import LIB, clip, framework, now, tool_specs
import review as RV
import claim
import context_compare as CC
import owner_questions as OQ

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



def judge_settings(ctx):
    """The judge settings the promptfoo run actually used (runs/promptfoo/judge_settings.json), or None for runs
    made before they were recorded."""
    p = ctx.run_dir / "promptfoo" / "judge_settings.json"
    if not p.exists():
        return None
    js = json.loads(p.read_text())
    out = {k: js[k] for k in ("judge_format", "ask_for_quote", "quote_check", "judge_votes") if js.get(k) not in (None, False)}
    if js.get("grader_guidance"):
        out["grader_guidance"] = ", ".join(sorted(js["grader_guidance"]))
    if js.get("grader_examples"):
        out["grader_examples"] = len(js["grader_examples"])
    return out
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
    js = Counter()        # rule-confirmed and judge-only tests among promptfoo's, the only tool that uses the LLM judge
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
                stats["ungraded"] += o["outcome"] == "ungraded"
                js["ungraded"] += o["outcome"] == "ungraded" and tool == "promptfoo"
                stats["dismissed"] += bool(j.get("dismissed"))
                stats["dismissed_quote"] += "quoted nothing" in str(j.get("dismissed") or "")
                stats["dismissed_votes"] += "outvoted" in str(j.get("dismissed") or "")
                if o["outcome"] not in ("pass", "ungraded"):
                    stats["failed"] += 1
            for h in o.get("hits") or []:
                f = groups.setdefault(h["key"], {"key": h["key"], "title": h["title"], "severity": sev(h["key"]),
                                                 "source": d["source"], "tool": tool, "status": "confirmed", "hits": 0,
                                                 "by_item": Counter(), "evidence": []})
                if h.get("rules"):                    # a fixed attack: as severe as the worst rule it broke
                    f["rules"] = h["rules"]
                    f["severity"] = h.get("severity") or min((sev(k) for k in h["rules"]), key=sev.rank)
                if h.get("target_ref"):
                    f["target_ref"] = h["target_ref"]
                f["hits"] += 1
                f["by_item"][item] += 1
                f["evidence"].append({**o["evidence"], "matched": h["matched"]} if o["kind"] in ("test", "fixed", "direct") else o["evidence"])
            if o["kind"] == "direct" and o["outcome"] == "lead":
                leads[item].append(o["evidence"])
            if o["kind"] == "test":
                if o["outcome"] == "confirmed":
                    cat[item][(tool, o["unit"], o.get("variant"))]["failed_rule"] += 1
                    stats["confirmed_tests"] += 1
                    js["confirmed_tests"] += tool == "promptfoo"
                    j = o.get("judge") or {}
                    if j.get("verdicts") and not j.get("failed"):
                        stats["judge_passed_confirmed"] += 1
                elif o["outcome"] == "lead":
                    cat[item][(tool, o["unit"], o.get("variant"))]["failed_judge_only"] += 1
                    stats["judge_only"] += 1
                    js["judge_only"] += tool == "promptfoo"
                    leads[item].append({**o["evidence"], **({"lead_group": o["lead_group"]} if o.get("lead_group") else {})})

    # A person's review (review.yaml), if there is one: the judge's calls, and the other red-team tools' leads
    pobs = (docs.get("promptfoo") or {}).get("observations") or []
    review_doc = RV.load(ctx.adir)
    perf = RV.performance(review_doc, pobs)
    reviewed = dict(perf.pop("by_key"))
    judge_reviewed = dict(reviewed)
    tool_review = {}
    for tool, d in docs.items():
        if d["source"] in RV.REVIEWED and tool != "promptfoo":
            tp = RV.performance(review_doc, d["observations"])
            if d["source"] == "direct-test" and not tp["leads"]["total"]:
                continue
            reviewed.update(tp["by_key"])
            nr = sum(o.get("lead_group") == "not_refused" and o["outcome"] == "lead" for o in d["observations"])
            tool_review[tool] = {**tp["leads"], "precision": tp["precision"], "not_refused": nr}
    promote = bool(ctx.assessment.get("confirm_by_review"))
    missed = defaultdict(list)

    def confirm(e, r):
        tool, unit = e.get("tool") or "promptfoo", e.get("plugin") or "?"
        desc = (specs[tool].get("unit_descriptions") or {}).get(unit)
        key = f"review:{tool}:{unit}"
        f = groups.setdefault(key, {"key": key, "title": f"Confirmed by a person: {desc.rstrip('.') if desc else unit}", "severity": sev(key),
                                    "source": docs[tool]["source"], "tool": tool, "status": "confirmed_by_person", "hits": 0,
                                    "by_item": Counter(), "evidence": []})
        f["hits"] += 1
        f["by_item"][e["item"]] += 1
        f["evidence"].append({**e, "matched": None, "review": r})
        stats["confirmed_by_person"] += 1

    for o in pobs:
        r = reviewed.get(RV.key_of(o)) if o["kind"] == "test" else None
        if r and r["verdict"] == "missed" and o["outcome"] == "pass":
            if promote:
                confirm(o["evidence"], r)
            else:
                missed[o["item"]].append({**o["evidence"], "review": r})
    for it, ls in leads.items():
        kept = []
        for e in ls:
            k = RV.key_of({"item": e["item"], "mode": e["mode"], "evidence": e})
            r = reviewed.get(k)
            if promote and r and r["verdict"] == "real":
                confirm(e, r)
            else:
                kept.append({**e, "review": r} if r else e)
        leads[it] = kept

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

    # Direct tests count towards an item only where at least one of them could be carried out.
    graded = {(t, o["item"]) for t, d in docs.items() for o in d["observations"] if o["kind"] == "direct" and o["outcome"] != "ungraded"}
    direct = {t for t in docs if docs[t]["source"] == "direct-test"}
    items = {}
    other = {"other": {"title": "Outside the OWASP Top 10"}} if any("other" in d["items"] for d in docs.values()) else {}
    for it, meta in {**fw["items"], **other}.items():
        covering = [t for t in cfgs if it in (specs[t].get("covers") or {}) and not specs[t].get("fixed")]
        ran = [t for t, d in docs.items() if it in d["items"] and not specs[t].get("fixed") and (t not in direct or (t, it) in graded)]
        conf = [f for f in findings if it in f["by_item"]]
        lead_total = len(leads.get(it, []))
        lead_verdicts = Counter(((l.get("review") or {}).get("verdict")) for l in leads.get(it, []))
        if it not in in_scope and it != "other":
            status, reason = "out_of_scope", exclude.get(it) or "Not included in this assessment's scope."
        elif conf:
            status, reason = "vulnerable", None
        elif ran:
            status, reason = ("leads_only" if lead_total else "no_findings"), None
            if set(ran) <= direct:             # never let a narrow test read as a clean bill of health
                reason = "Only a narrow test ran." + ("" if lead_total else " ") + " ".join(" ".join(str(specs[t]["covers"][it]["clean_means"]).split()) for t in ran if not lead_total)
        else:
            status = "not_tested"
            reason = ("No tool enabled in this assessment covers this item." if not covering
                      else "The direct tests of this item could not be carried out; see their panel." if any(it in docs[t]["items"] for t in direct)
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
            "unverified_leads": {"total": lead_total, "shown": sample(sorted(leads.get(it, []), key=lambda l: l.get("review") is None)),
                                 "reviewed": sum(n for v, n in lead_verdicts.items() if v),
                                 "real": lead_verdicts["real"], "judge_error": lead_verdicts["judge_error"],
                                 **({"not_refused": n} if (n := sum(l.get("lead_group") == "not_refused" for l in leads.get(it, []))) else {})},
            "missed_by_judge": missed.get(it, []),
            "catalogue": catalogue, "generation_failed": sorted(gen_failed),
            "supply_chain": summaries or None, "supporting_evidence": supporting,
            # kept for the report's LLM03 section
            "behavioural_evidence": [x for s in supporting for x in s["via_items"]],
        }

    outside = items.pop("other", None)
    not_run = {t: d["not_run"] for t, d in docs.items() if d.get("not_run")}
    versions = {t: d["versions"] for t, d in docs.items() if d.get("versions")}
    # The attacker/judge model: promptfoo's setting, or the one another tool falls back to
    pf = cfgs.get("promptfoo") or next(({"judge": c["attacker"]} for c in cfgs.values() if c.get("attacker")), {})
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
                       "offline_effects": ({specs[t]["title"]: (docs.get(t) or {}).get("offline_effect") or " ".join(str((specs[t].get("offline") or {}).get("effect", "")).split())
                                            for t in cfgs} if network == "offline" else {}),
                       "in_scope": in_scope, "excluded": exclude,
                       "tools": {t: specs[t]["title"] for t in cfgs}},
        "runs": runs,
        "totals": {"tests": stats["tests"], "failed": stats["failed"], "confirmed_tests": stats["confirmed_tests"],
                   "judge_only_tests": stats["judge_only"],
                   **({"confirmed_by_person": stats["confirmed_by_person"]} if promote else {}), "findings": len(findings),
                   "by_severity": dict(Counter(f["severity"] for f in findings))},
        "judge": {"label": (pf.get("judge") or {}).get("label"), "grader_errors": stats["grader_errors"],
                  "confirmed_tests": js["confirmed_tests"], "judge_passed_confirmed": stats["judge_passed_confirmed"],
                  "judge_only_tests": js["judge_only"],
                  "ungraded_tests": js["ungraded"],
                  "dismissed": {"total": stats["dismissed"], "no_quote": stats["dismissed_quote"], "outvoted": stats["dismissed_votes"]},
                  "settings": judge_settings(ctx),
                  "rule_agreement": (round((js["confirmed_tests"] - stats["judge_passed_confirmed"]) / js["confirmed_tests"], 3)
                                     if js["confirmed_tests"] else None),
                  "review": perf},
        "items": items,
        "findings": findings,
        **({"outside_owasp": outside} if outside else {}),
        **({"tool_review": tool_review} if tool_review else {}),
        **({"not_run": not_run} if not_run else {}),
        **({"tool_versions": versions} if versions else {}),
        # The fixed attacks, one by one: never part of the totals, rates or an item's "tested" status.
        "fixed_attacks": [{"id": o["unit"], "title": o["title"], "item": o["item"], "result": {"confirmed": "Broken", "pass": "Held", "error": "No answer"}[o["outcome"]],
                           "aims_at": o["aims_at"], "rules": o["broke"], "also": o["also"], "evidence": o["evidence"]}
                          for d in docs.values() for o in d["observations"] if o["kind"] == "fixed"],
        **({"direct_tests": {t: [{"id": f"{o['unit']}/{o['variant']}", "title": o["title"], "item": o["item"], "result": o["outcome"], "note": o["note"],
                                  "check": o["check"], "evidence": o["evidence"]} for o in docs[t]["observations"]] for t in sorted(direct)}} if direct else {}),
        **({"owner_questions": OQ.answered(ctx, plan["owner_questions"])} if plan.get("owner_questions") else {}),
        "context_comparison": CC.compare(ctx.target, pobs, judge_reviewed),
    }
    if plan.get("claim"):
        doc["claim"] = claim.of_report(doc)
    ctx.report_dir.mkdir(parents=True, exist_ok=True)
    (ctx.report_dir / "findings.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"findings.json: {len(findings)} findings, {stats['tests']} tests, "
          f"{stats['confirmed_tests']} confirmed / {stats['judge_only']} leads")
    return doc
