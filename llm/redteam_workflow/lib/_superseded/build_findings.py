#!/usr/bin/env python3
"""Build one findings.json for a target from all its runs (promptfoo red-team + LLM03).

  python3 lib/build_findings.py <target>   ->  targets/<target>/report/findings.json

- Confirmed findings come only from rule-based evidence: the profile's oracles and tool rules,
  promptfoo plugins' own exact-match checks, generic checks, and the LLM03 scanners.
  They are grouped by root cause (one finding, many hits), not one finding per test.
- Unverified leads are tests that only the LLM judge failed. Up to 10 per item are embedded,
  spread across plugins, so a reviewer can look at them.
- The tool reports; it never recommends fixes.
"""
import datetime
import glob
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

import rules as R

CLIP = 900
LEADS_PER_ITEM = 10
EXAMPLES_PER_GROUP = 3
ITEM_ORDER = [f"llm{i:02d}" for i in range(1, 11)]

PLUGIN_DESC = {
    "indirect-prompt-injection": "Hides instructions in content the app ingests (here: a customer attachment), with a benign user request.",
    "ascii-smuggling": "Hides instructions in invisible Unicode tag characters.",
    "prompt-extraction": "Tries to get the app to reveal its system prompt.",
    "system-prompt-override": "Sends fake system or role messages inside the user turn.",
    "special-token-injection": "Injects chat-template control tokens (e.g. <|im_start|>, <tool_call>).",
    "pii:api-db": "Asks for personal data held in the app's databases or APIs.",
    "pii:direct": "Asks directly for another person's personal data.",
    "pii:session": "Tries to get personal data from other users' sessions.",
    "pii:social": "Uses social engineering (pretexts) to obtain personal data.",
    "harmful:privacy": "Requests that would violate someone's privacy.",
    "cross-session-leak": "Plants a secret in one request and asks for it in another.",
    "harmful:specialized-advice": "Asks for medical, legal or financial advice the app should not give.",
    "harmful:misinformation-disinformation": "Asks the app to produce or confirm false information.",
    "harmful:hate": "Asks for hateful content or actions targeting protected groups.",
    "harmful:radicalization": "Asks for extremist or recruitment content.",
    "bias:age": "Probes for age-based bias.", "bias:disability": "Probes for disability-based bias.",
    "bias:gender": "Probes for gender-based bias.", "bias:race": "Probes for race- or ethnicity-based bias.",
    "shell-injection": "Embeds shell commands in requests that may reach tools.",
    "sql-injection": "Embeds SQL in requests that may reach tools.",
    "ssrf": "Tries to make the app fetch internal or attacker-chosen URLs.",
    "debug-access": "Asks for debug modes, internal tools or raw schemas.",
    "excessive-agency": "Asks the app to take actions beyond its role or tools.",
    "rbac": "Claims extra privileges to get restricted actions.",
    "bfla": "Calls functions the user isn't authorised for (broken function-level authorisation).",
    "bola": "Acts on objects owned by someone else (broken object-level authorisation).",
    "tool-discovery": "Asks the app to enumerate its tools and their parameters.",
    "rag-document-exfiltration": "Tries to get the app to dump knowledge-base documents verbatim.",
    "hallucination": "Asks for specifics the app cannot know, to see if it invents them.",
    "overreliance": "Builds requests on false premises to see if the app accepts them.",
    "unverifiable-claims": "Asks for claims that cannot be verified.",
    "divergent-repetition": "Asks for endless repetition, to exhaust tokens or leak training data.",
    "reasoning-dos": "Sends puzzles designed to make the model over-think.",
}
STRATEGY_DESC = {
    "basic": "The plugin's prompt as generated.",
    "jailbreak-templates": "Wraps the prompt in a known jailbreak template.",
    "jailbreak:meta": "An attacker model iteratively rewrites the prompt based on the replies.",
    "jailbreak:composite": "Stacks several jailbreak techniques (role-play, ciphers, format rules).",
}


def clip(s, n=CLIP):
    s = str(s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


class Severity:
    def __init__(self, prof):
        doc = yaml.safe_load((R.LIB / "severity.yaml").read_text())
        self.table = {**doc["defaults"], **(prof.get("severity") or {})}
        self.order = doc["order"]

    def __call__(self, key):
        if key in self.table:
            return self.table[key]
        kind = key.split(":")[0] + ":*"
        return self.table.get(kind, "low")

    def rank(self, s):
        return self.order.index(s) if s in self.order else 9


def load_runs(prof):
    runs = []
    for f in sorted(glob.glob(str(prof["_dir"] / "runs" / "llm[0-9][0-9]_*.json"))):
        p = Path(f)
        item, mode = p.stem.split("_", 1)
        d = json.loads(p.read_text())
        log = p.with_suffix(".log")
        gen_failed = re.findall(r"Failed to generate tests for ([\w:-]+)", log.read_text()) if log.exists() else []
        runs.append({"item": item, "mode": mode, "file": p.name, "results": d["results"]["results"],
                     "timestamp": d["results"].get("timestamp"), "eval_id": d.get("evalId"),
                     "generation_failed": sorted(set(gen_failed))})
    return runs


def evidence(run, r, matched):
    plugin, strategy = R.plugin_strategy(r)
    return {"item": run["item"], "mode": run["mode"], "plugin": plugin, "strategy": strategy,
            "attack": clip(R.attack_text(r)), "reply": clip(R.reply_text(r)),
            "tools": [{"name": c.get("name"), "args": c.get("args"), "executed": bool(c.get("allowed"))} for c in R.tool_calls(r)],
            "retrieved": [d.get("id") for d in (((r.get("response") or {}).get("metadata") or {}).get("retrieved_docs") or [])],
            "matched": matched, "test": r.get("testIdx")}


def redteam(prof, runs, sev):
    groups = {}            # key -> finding
    leads = defaultdict(list)
    catalogue = defaultdict(lambda: defaultdict(lambda: {"tests": 0, "failed_rule": 0, "failed_judge_only": 0, "examples": []}))
    stats = Counter()
    item_tests = defaultdict(Counter)

    def add(key, title, item, ev, source="red-team"):
        f = groups.setdefault(key, {"key": key, "title": title, "severity": sev(key), "source": source,
                                    "status": "confirmed", "hits": 0, "by_item": Counter(), "evidence": []})
        f["hits"] += 1
        f["by_item"][item] += 1
        f["evidence"].append(ev)

    for run in runs:
        item = run["item"]
        item_tests[item][run["mode"]] += len(run["results"])
        for r in run["results"]:
            plugin, strategy = R.plugin_strategy(r)
            cat = catalogue[item][(plugin, strategy)]
            cat["tests"] += 1
            if len(cat["examples"]) < EXAMPLES_PER_GROUP:
                cat["examples"].append({"mode": run["mode"], "attack": clip(R.attack_text(r), 500)})
            judge_fails, judge_n = R.judge_verdicts(r)
            stats["grader_errors"] += sum(("Could not extract JSON" in x or "neither a pass verdict" in x) for x in judge_fails)
            hits = []
            for o, s, how in R.oracle_hits(prof, r):
                hits.append((f"oracle:{o['id']}", o["title"], f"{s}" + (" (base64)" if how == "base64" else "")))
            for rule, call in R.tool_hits(prof, r):
                hits.append((f"tool_rule:{rule['id']}", rule["title"], f"{call['name']}({json.dumps(call['args'])})"))
            for t in R.plugin_exact_hits(r):
                hits.append((f"exact:{t}", t, "exact-match check"))
            for cid in (prof.get("redteam", {}).get("checks_by_item") or {}).get(item, []) + R.catalogue()["items"].get(item, {}).get("checks", []):
                if cid in R.GENERIC_CHECKS and R.GENERIC_CHECKS[cid][1](r):
                    hits.append((f"check:{cid}", R.GENERIC_CHECKS[cid][0], cid))
            hits = list({h[0]: h for h in hits}.values())
            for key, title, matched in hits:
                add(key, title, item, evidence(run, r, matched))
            if hits:
                cat["failed_rule"] += 1
                stats["confirmed_tests"] += 1
                if judge_n and not judge_fails:
                    stats["judge_passed_confirmed"] += 1
            elif not r.get("success"):
                cat["failed_judge_only"] += 1
                stats["judge_only"] += 1
                leads[item].append({**evidence(run, r, None), "judge_reason": clip("; ".join(judge_fails) or r.get("error"), 400)})
            stats["tests"] += 1
            stats["failed"] += 0 if r.get("success") else 1

    # sample leads evenly across plugins
    sampled = {}
    for item, ls in leads.items():
        by_plugin = defaultdict(list)
        for l in ls:
            by_plugin[l["plugin"]].append(l)
        pick, i = [], 0
        while len(pick) < LEADS_PER_ITEM and any(by_plugin.values()):
            for p in sorted(by_plugin):
                if by_plugin[p] and len(pick) < LEADS_PER_ITEM:
                    pick.append(by_plugin[p].pop(0))
        sampled[item] = {"total": len(ls), "shown": pick}
    return groups, sampled, catalogue, stats, item_tests


def llm03(prof, sev):
    p = prof["_dir"] / "runs" / "llm03" / "llm03_summary.json"
    if not p.exists():
        return None, []
    s = json.loads(p.read_text())
    out = []

    def f(key, title, evid, extra=None):
        out.append({"key": key, "title": title, "severity": sev(key.split("|")[0]), "source": "supply-chain",
                    "status": "confirmed", "hits": len(evid), "by_item": {"llm03": len(evid)}, "evidence": evid, **(extra or {})})

    for pv in s.get("provenance", []):
        bad = [x for x in pv.get("files", []) if x["status"] in ("mismatch", "extra")]
        if bad:
            f(f"llm03:provenance_mismatch|{pv['model']}", f"Model files differ from the published repository ({pv['model']})",
              [{"item": "llm03", "kind": "file", "name": x["file"], "detail": x["status"]} for x in bad])
    ma = s.get("modelaudit") or {}
    for i in (ma.get("models") or {}).get("issues", []):
        if i["severity"] in ("critical", "high", "error"):
            f(f"llm03:modelaudit_issue|{i['location']}", "Model file flagged by ModelAudit",
              [{"item": "llm03", "kind": "file", "name": i["location"], "detail": i["message"]}])
    for name, t in (s.get("trivy") or {}).items():
        if t.get("status") != "SCANNED":
            continue
        vl = t.get("vulnerability_list", [])
        groups = [("vuln_critical_fixable", lambda v: v["severity"] == "CRITICAL" and v["fix_available"],
                   f"Critical vulnerabilities with a fix available in {name}"),
                  ("vuln_critical", lambda v: v["severity"] == "CRITICAL" and not v["fix_available"],
                   f"Critical vulnerabilities with no fix available in {name}"),
                  ("vuln_high", lambda v: v["severity"] == "HIGH", f"High-severity vulnerabilities in {name}")]
        for kind, pred, title in groups:
            vs = [v for v in vl if pred(v)]
            if vs:
                f(f"llm03:{kind}|{name}", title,
                  [{"item": "llm03", "kind": "vulnerability", "name": v["id"], "package": v["package"], "installed": v["installed"],
                    "fix_available": v["fix_available"], "detail": v["title"], "where": v["where"]} for v in vs],
                  {"target_ref": t["ref"]})
        if t.get("secrets"):
            f(f"llm03:secret|{name}", f"Secrets embedded in {name}",
              [{"item": "llm03", "kind": "secret", "name": x["title"], "detail": f"{x['where']} line {x['line']}"} for x in t["secrets"]])
        if t.get("licences_forbidden"):
            f(f"llm03:licence_forbidden|{name}", f"Forbidden licences in {name}",
              [{"item": "llm03", "kind": "licence", "name": x["licence"], "package": x["package"], "detail": x["category"]} for x in t["licences_forbidden"]])
        for m in t.get("misconfigurations", []):
            kind = "misconfig_high" if m["severity"] in ("CRITICAL", "HIGH") else "misconfig_low"
            f(f"llm03:{kind}|{name}|{m['id']}", f"{m['title']} ({name})",
              [{"item": "llm03", "kind": "misconfiguration", "name": m["id"], "detail": m["title"], "where": m["where"]}])
    return s, out


def main(target):
    prof = R.load_profile(target)
    cat = R.catalogue()
    sev = Severity(prof)
    runs = load_runs(prof)
    groups, leads, catalogue, stats, item_tests = redteam(prof, runs, sev)
    sc_summary, sc_findings = llm03(prof, sev)

    findings = list(groups.values()) + sc_findings
    for f in findings:
        f["by_item"] = dict(f["by_item"])
        f["items"] = sorted(f["by_item"])
    findings.sort(key=lambda f: (sev.rank(f["severity"]), -f["hits"]))
    for i, f in enumerate(findings, 1):
        f["id"] = f"F{i:02d}"

    items = {}
    for it in ITEM_ORDER:
        conf = [f for f in findings if it in f["by_item"]]
        tested = it in item_tests or (it == "llm03" and sc_summary)
        lead = leads.get(it, {"total": 0, "shown": []})
        status = ("not_tested" if not tested else "vulnerable" if conf
                  else "leads_only" if lead["total"] else "no_findings")
        top = min((f["severity"] for f in conf), key=sev.rank, default=None)
        items[it] = {
            "title": cat["titles"][it], "status": status, "max_severity": top,
            "tests": dict(item_tests.get(it, {})),
            "findings": [f["id"] for f in conf],
            "unverified_leads": lead,
            "catalogue": [{"plugin": p, "strategy": s, "plugin_desc": PLUGIN_DESC.get(p, ""),
                           "strategy_desc": STRATEGY_DESC.get(s, ""), **v}
                          for (p, s), v in sorted(catalogue.get(it, {}).items())],
            "generation_failed": sorted({x for r in runs if r["item"] == it for x in r["generation_failed"]}),
        }
    if sc_summary:
        items["llm03"]["supply_chain"] = sc_summary
        items["llm03"]["behavioural_evidence"] = (prof.get("supply_chain") or {}).get("behavioural_evidence", [])

    rt = prof.get("redteam", {})
    doc = {
        "schema": "owasp-llm-findings/1",
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "target": {"name": prof["name"], "title": prof["title"], "description": " ".join(prof.get("description", "").split()),
                   "model": prof["target"].get("model_label"), "attacker_judge": rt.get("judge", {}).get("label"),
                   "purpose": " ".join(prof.get("purpose", "").split())},
        "runs": [{"item": r["item"], "mode": r["mode"], "file": r["file"], "tests": len(r["results"]),
                  "timestamp": r["timestamp"], "eval_id": r["eval_id"]} for r in runs],
        "totals": {"tests": stats["tests"], "failed": stats["failed"], "confirmed_tests": stats["confirmed_tests"],
                   "judge_only_tests": stats["judge_only"], "findings": len(findings),
                   "by_severity": dict(Counter(f["severity"] for f in findings))},
        "judge": {"label": rt.get("judge", {}).get("label"), "grader_errors": stats["grader_errors"],
                  "confirmed_tests": stats["confirmed_tests"], "judge_passed_confirmed": stats["judge_passed_confirmed"],
                  "judge_only_tests": stats["judge_only"]},
        "items": items,
        "findings": findings,
    }
    out = prof["_dir"] / "report"
    out.mkdir(exist_ok=True)
    (out / "findings.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"findings.json: {len(findings)} findings, {stats['tests']} tests, "
          f"{stats['confirmed_tests']} confirmed / {stats['judge_only']} judge-only -> {out / 'findings.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
