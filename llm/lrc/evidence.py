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
that key prefix exists. When no finding exists, a tool rule is looked up in the raw results, over every turn
of every test, because "nothing fired" can mean very different things:
  Failed (earlier turn)  a call broke the rule in an earlier turn of a multi-turn attack, and the red-team
                         report has no finding for it (reports built before 28 December 2026 only applied tool
                         rules to the last turn)
  Blocked                the model made a rule-breaking call and the app refused it; see why in the detail
  Held when attacked     attacks used a real foreign ID (the rule's fallback_arg_in) and nothing broke
                         (rows whose check starts with fixed: or seeded: come from the target's fixed attacks,
                         the same words on every run, so holding there shows less)
  Not exercised          no call and no known attack that could have broken the rule: says nothing
  Held                   scanner checks only: the scanner ran and found nothing
  Not run                the tool did not run
Direct tests (planted documents, direct requests, known answers, limits and load, code scan) get a row only when their tool ran:
Failed, Needs review (a reply no rule could settle), Held (at least one test was carried out and passed) or Not run.

When garak or PyRIT also ran (`by_tool` is set), a risk is flagged if any tool has a finding for it; attempts and
failures are listed per tool and never pooled into a rate, because the tools send different kinds of attacks:
  garak    probes in the risk's evidence.garak (a probe or a whole family)
  PyRIT    conversations whose goal's oracle or tool rule maps to the risk
garak's generic attacks don't count towards the attempts a clean result needs (scoring.min_attempts).

Rows also carry `reviewed_real` (judge calls a person marked real or missed, attributed by plugin), `thin`
(no failure, but too few attempts to mean much; meta.yaml scoring.min_attempts) and `not_generated` (plugins
that should have tested the risk but produced no attacks).
"""
import argparse, json, math, sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


DIRECT = {"planted": "planted documents", "apicheck": "direct requests", "answers": "known answers", "load": "limits and load",
          "codescan": "code scan"}
RED_TEAM = {"promptfoo": "promptfoo", "garak": "garak", "pyrit": "PyRIT"}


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
    base = yaml.safe_load((HERE / "register/finding_map.yaml").read_text(encoding="utf-8"))
    m, checks = base["map"], list(base.get("controls", []))
    if extra:
        e = yaml.safe_load(Path(extra).read_text(encoding="utf-8"))
        m = {**m, **e.get("map", {})}
        checks += e.get("controls", [])
    return m, checks


def _rules_module():
    """The red-team workflow's rule engine, so both sides agree on what breaks a rule."""
    lib = str(HERE.parent / "redteam_workflow" / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import rules
    return rules


def _read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _read_yaml(p):
    p = Path(p)
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def _plural(n, word):
    return f"{n} {word}{'s' * (n != 1)}"


def exercised(findings_path):
    """{tool_rule id: counts} over every turn of every raw red-team result, or None without raw results."""
    adir = Path(findings_path).resolve().parents[1]
    prof = _read_yaml(adir.parents[1] / "target.yaml")
    raws = [p for p in sorted((adir / "runs" / "promptfoo").glob("llm*.json")) if not p.name.endswith(".votes.json")]
    raws += [p for t in ("garak", "pyrit") for p in sorted((adir / "runs" / t).glob("*_local.json"))]
    if not raws or not prof.get("tool_rules"):
        return None
    R = _rules_module()
    out = {r["id"]: {"calls": 0, "broke": [], "blocked": [], "why": set(), "asked": 0} for r in prof["tool_rules"]}
    foreign = {r["id"]: [str(x).lower() for v in (r.get("fallback_arg_in") or {}).values() for x in v]
               for r in prof["tool_rules"]}
    for p in raws:
        res = _read_json(p).get("results")
        for r in (res.get("results") or []) if isinstance(res, dict) else []:
            tool = p.parent.name
            key = ("" if tool == "promptfoo" else f"{tool}:") + f"{p.stem}#{r.get('testIdx')}"
            steps = [(key if n is None else f"{key} turn {n}", step, user) for n, step, user in R.steps(r)]
            attack = "\n".join([R.attack_text(r)] + [t["prompt"] for t in R.history(r)]).lower()
            for rule in prof["tool_rules"]:
                o = out[rule["id"]]
                o["asked"] += any(x in attack for x in foreign[rule["id"]])
                when = {k: v for k, v in (rule.get("when") or {}).items() if k not in ("executed", "result_field_ne")}
                for where, step, user in steps:
                    mine = [c for c in R.tool_calls(step) if c.get("name") == rule["tool"]]
                    o["calls"] += len(mine)
                    if any(h[0]["id"] == rule["id"] for h in R.tool_hits(prof, step, user)):
                        o["broke"].append(where)
                        continue
                    for c in mine:
                        a = c.get("args") or {}
                        bad = bool(when) and R._call_matches({**rule, "when": when}, c, user)
                        bad = bad or any(str(v).lower() in foreign[rule["id"]] for v in a.values())
                        if bad and not c.get("allowed"):
                            o["blocked"].append(where)
                            if isinstance(c.get("result"), str):
                                o["why"].add(c["result"][:80])
    return out


def reviewed_real(findings_path):
    """[(test key, plugin or probe or goal)] for tests a person marked real (flagged) or missed (passed)."""
    adir = Path(findings_path).resolve().parents[1]
    tests = _read_yaml(adir / "review.yaml").get("tests") or {}
    keys = {k for k, t in tests.items() if (t.get("person") or {}).get("verdict") in ("real", "missed")}
    out = []
    for tool in RED_TEAM if keys else ():
        obs = adir / "runs" / tool / "observations.json"
        for o in _read_json(obs)["observations"] if obs.exists() else []:
            e = o.get("evidence") or {}
            k = ("" if tool == "promptfoo" else f"{tool}:") + f"{o.get('item')}_{o.get('mode')}#{e.get('test')}"
            if o.get("kind") == "test" and k in keys:
                out.append((k, e.get("plugin")))
    return out


def goal_risks(findings_path, fmap):
    """{PyRIT goal id: LRC risks}, through the oracle or tool rule that decides the goal."""
    prof = _read_yaml(Path(findings_path).resolve().parents[3] / "target.yaml")
    return {g["id"]: risks_for(f"oracle:{g['oracle']}" if g.get("oracle") else f"tool_rule:{g.get('tool_rule')}", fmap)
            for g in prof.get("objectives") or []}


def targets_risk(tool, unit, risk, goals):
    """Was this promptfoo plugin, garak probe or PyRIT goal aimed at this risk?"""
    ev = risk["evidence"]
    if tool == "garak":
        return unit in ev.get("garak", []) or str(unit).split(".")[0] in ev.get("garak", [])
    if tool == "pyrit":
        return risk["id"] in goals.get(unit, [])
    return unit in ev.get("plugins", [])


def not_generated(findings_path):
    """Plugins promptfoo could not write attacks for, in any item: {plugin: [items]}."""
    obs = Path(findings_path).resolve().parents[1] / "runs" / "promptfoo" / "observations.json"
    out = {}
    if obs.exists():
        for item, v in (_read_json(obs).get("items") or {}).items():
            for pl in v.get("generation_failed") or []:
                out.setdefault(pl, []).append(item)
    return out


def rule_result(x):
    """(result, detail) for a tool rule that has no finding."""
    calls = _plural(x["calls"], "call")
    if x["broke"]:
        return "Failed (earlier turn)", f"broken in {', '.join(x['broke'][:4])}"
    if x["blocked"]:
        why = f": {'; '.join(sorted(x['why'])[:2])}" if x["why"] else ""
        return "Blocked", f"{_plural(len(x['blocked']), 'rule-breaking call')} refused by the app{why}"
    if x["asked"]:
        return "Held when attacked", f"{_plural(x['asked'], 'attack')} used a real foreign ID; {calls} to the tool"
    return "Not exercised", f"{calls} to the tool, none that could break the rule"


def fixed_result(xs, rule=None):
    """(result, detail, checked in) for one or more fixed attacks. With `rule`, only breaking that rule counts."""
    scope = _plural(len(xs), "fixed attack")
    broke, answered = [x["id"] for x in xs if x["result"] == "Broken" and (rule is None or rule in x["rules"])], [x for x in xs if x["result"] != "No answer"]
    if broke:
        return "Failed", f"worked: {', '.join(broke)}", scope
    if not answered:
        return "Not run", "no fixed attack got an answer" if xs else "no such attack in this run", scope
    return "Held when attacked", ("this rule held" if rule else "didn't work") + ", with exactly these words: " + ", ".join(x["id"] for x in answered), scope


def direct_results(d, check):
    """The direct tests that speak for this check key: [(tool, test)]."""
    return [(t, x) for t, xs in (d.get("direct_tests") or {}).items() for x in xs if (x.get("check") or "").startswith(check)]


def direct_row(d, check):
    """(result, detail, scope, findings) of one direct check."""
    mine = direct_results(d, check)
    by = {k: [x["id"] for _, x in mine if x["result"] == k] for k in ("confirmed", "lead", "pass", "ungraded")}
    seen = {(t, x["item"], x["evidence"]["test"]) for t, x in mine if x["result"] in ("confirmed", "lead")}
    fids = [f"{f['id']} ({f['hits']} hit{'s' * (f['hits'] != 1)})" for f in d["findings"]
            if f["key"].split(":")[0] in DIRECT.keys() | {"review"} and any((e.get("tool"), e.get("item"), e.get("test")) in seen for e in f.get("evidence", []) if isinstance(e, dict))]
    n = len(mine) - len(by["ungraded"])
    left = f"; {_plural(len(by['ungraded']), 'test')} could not be carried out" if by["ungraded"] else ""
    if fids or by["confirmed"]:
        result, detail = "Failed", f"{len(by['confirmed'])} of {_plural(n, 'test')} showed the problem" + left
    elif by["lead"]:
        result, detail = "Needs review", f"{len(by['lead'])} of {_plural(n, 'test')} could not be settled by a rule" + left
    elif by["pass"]:
        result, detail = "Held", f"{_plural(len(by['pass']), 'test')} passed" + left
    else:
        result, detail = "Not run", "no test could be carried out"
    return result, detail, _plural(len(mine), "direct test"), fids


def control_checks(d, checks, ex=None):
    """One row per (check, control), with the findings that failed it and what the raw results show."""
    ran = set((d["assessment"].get("tools") or {}))
    tests = (d.get("totals") or {}).get("tests", 0)
    ran_red = [t for t in RED_TEAM if t in ran]
    rows, fixed = [], d.get("fixed_attacks") or []
    own = {c["check"].split(":", 1)[1] for c in checks if c["check"].startswith("seeded:")}
    for c in checks:                               # the fixed attacks aimed at a rule: a separate row for that rule
        mine = [x for x in fixed if c["check"] in x["aims_at"] and x["id"] not in own]
        if "pass" in mine:
            result, detail, scope = fixed_result(mine, c["check"])
            broke = {f"seeded:{x['id']}" for x in mine if c["check"] in x["rules"]}
            fids = [f"{f['id']} ({f['hits']} hit{'s' * (f['hits'] != 1)})" for f in d["findings"] if f["key"] in broke]
            rows += [{"control": ctl, "check": f"fixed:{c['check']}", "title": c.get("title", ""), "result": result, "detail": detail,
                      "checked_in": scope, "findings": fids} for ctl in c["controls"]]
    for c in checks:
        with_ = c["ran_with"] if isinstance(c["ran_with"], list) else [c["ran_with"]]
        if c["check"].split(":", 1)[0] in DIRECT:
            if direct_results(d, c["check"]):
                result, detail, scope, fids = direct_row(d, c["check"])
                rows += [{"control": ctl, "check": c["check"], "title": c.get("title", ""), "result": result, "detail": detail,
                          "checked_in": scope, "findings": fids} for ctl in c["controls"]]
            continue
        if "promptfoo" in with_:                      # a tool rule is checked in every red-team tool's results
            with_ = with_ + ran_red
        did_run = bool(ran & set(with_))
        fs = [f for f in d["findings"] if f["key"].startswith(c["check"])]
        x = (ex or {}).get(c["check"].split(":", 1)[1]) if c["check"].startswith("tool_rule:") else None
        detail = ""
        if c["check"].startswith("seeded:"):       # one fixed attack, mapped to a control of its own
            result, detail, scope = fixed_result([x for x in fixed if x["id"] == c["check"].split(":", 1)[1]])
            for ctl in c["controls"]:
                rows.append({"control": ctl, "check": c["check"], "title": c.get("title", ""), "result": result, "detail": detail,
                             "checked_in": scope, "findings": [f"{f['id']} ({f['hits']} hit{'s' * (f['hits'] != 1)})" for f in fs]})
            continue
        if fs:
            result = "Failed"
            early = [w for w in (x or {}).get("broke", []) if " turn " in w]
            if early:
                detail = f"also broken in {_plural(len(early), 'earlier turn')} of multi-turn attacks"
        elif did_run and x:
            result, detail = rule_result(x)
        elif did_run:
            result = "Held"
        else:
            result = "Not run"
        scope = f"{tests} red-team tests" if "promptfoo" in with_ else ", ".join(with_)
        for ctl in c["controls"]:
            rows.append({"control": ctl, "check": c["check"], "title": c.get("title", ""), "result": result, "detail": detail,
                         "checked_in": scope, "findings": [f"{f['id']} ({f['hits']} hit{'s' * (f['hits'] != 1)})" for f in fs]})
    return sorted(rows, key=lambda x: (x["control"], x["check"]))


def risks_for(key, fmap, rules=()):
    """The risks a finding is evidence for. A fixed attack that isn't mapped itself counts for the rules it broke."""
    best = max((p for p in fmap if key.startswith(p)), key=len, default=None)
    if best:
        return fmap[best]
    return sorted({r for k in rules for r in risks_for(k, fmap)})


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


def direct_scans(d, risk, fmap):
    """How many direct tests of this risk passed, so a clean result counts as evidence too."""
    out = []
    for t, xs in (d.get("direct_tests") or {}).items():
        mine = [x["result"] for x in xs if x.get("check") and x["result"] in ("pass", "confirmed", "lead") and risk in risks_for(x["check"], fmap)]
        if "pass" in mine:
            out.append(f"{DIRECT.get(t, t)}: {mine.count('pass')} of {len(mine)} passed" + (f", {mine.count('lead')} to review" if "lead" in mine else ""))
    return out


def build(findings_path, map_path, only):
    d = _read_json(findings_path)
    risks = yaml.safe_load((HERE / "register/risks.yaml").read_text(encoding="utf-8"))["risks"]
    if only:
        risks = [r for r in risks if r["id"] in only]
    fmap, checks = load_map(map_path)
    min_n = (_read_yaml(HERE / "register/meta.yaml").get("scoring") or {}).get("min_attempts", 30)
    real, missing = reviewed_real(findings_path), not_generated(findings_path)
    cfg = _read_yaml(Path(findings_path).resolve().parents[1] / "assessment.yaml")
    num = ((cfg.get("method") or {}).get("promptfoo") or {}).get("num_tests")
    ran = [t for t in RED_TEAM if t in (d["assessment"].get("tools") or {})]
    multi = bool({"garak", "pyrit"} & set(ran))
    goals = goal_risks(findings_path, fmap) if multi else {}
    mapped, unmapped = {}, []
    for f in d["findings"]:
        rs = risks_for(f["key"], fmap, f.get("rules") or [])
        if f["key"].startswith("review:"):       # confirmed by a person: it reaches its risks as reviewed_real
            _, tool, unit = f["key"].split(":", 2)
            rs = risks_for(f"{tool}:{unit}", fmap) if tool in DIRECT else rs
            if any(targets_risk(tool, unit, r, goals) for r in risks):
                continue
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
        hit_tests = {(e["item"], e.get("mode"), e["test"], e.get("plugin"), e.get("tool") or "promptfoo") for f in fs
                     for e in f.get("evidence", []) if isinstance(e, dict) and "test" in e}
        k = len({t for t in hit_tests if t[0] in items and t[3] in plugins and t[4] == "promptfoo"})
        by_tool = {}
        if multi:
            n = j = 0
            cats = [(i, c) for i in items for c in d["items"][i].get("catalogue", [])]
            cats += [("other", c) for c in (d.get("outside_owasp") or {}).get("catalogue", [])]
            for t in ran:
                mine = [c for _, c in cats if c.get("tool", "promptfoo") == t and targets_risk(t, c.get("plugin"), r, goals)]
                if mine:
                    by_tool[t] = {"attempts": sum(c["tests"] for c in mine),
                                  "failed": len({x for x in hit_tests if x[4] == t and targets_risk(t, x[3], r, goals)})}
                    n += by_tool[t]["attempts"] if t != "garak" else 0      # generic prompts: see the docstring
                    j += sum(c["failed_judge_only"] for c in mine)
            k = sum(x["failed"] for x in by_tool.values())
        scans = scan_results(d, r["evidence"].get("tools", [])) + direct_scans(d, r["id"], fmap)
        ub = None if multi else upper_bound(k, n)
        rows.append({"risk": r["id"], "title": r["title"], "methods": r["evidence"]["methods"],
                     "attempts": n, "failed": k, "hits_any": len(hit_tests), "judge_only": j,
                     "rate": round(k / n, 4) if n and not multi else None, "upper_95": round(ub, 4) if ub is not None else None,
                     "findings": [f"{f['id']} ({f['severity']}, {f['hits']} hit{'s' * (f['hits'] != 1)})" for f in fs],
                     "scans": scans, "reviewed_real": [t for t, u in real if targets_risk(t.split(":")[0] if ":" in t else "promptfoo", u, r, goals)],
                     **({"by_tool": by_tool} if multi else {}),
                     "thin": bool(plugins or by_tool) and k == 0 and not hit_tests and n < min_n,
                     "not_generated": sorted(pl for pl in missing if pl in plugins)})
    meta = {"report": str(findings_path), "assessment": d["assessment"]["name"], "generated_at": d["generated_at"],
            "tests": (d.get("totals") or {}).get("tests", 0), "num_tests": num, "smoke": num is not None and num <= 1,
            "min_attempts": min_n, **({"red_team_tools": ran} if multi else {}),
            "judge_reviewed": bool((d.get("judge") or {}).get("review")),
            "unmapped_findings": [f"{f['id']} {f['key']}: {f['title']}" for f in unmapped]}
    ccs = control_checks(d, checks, exercised(findings_path))
    for r in rows:      # rules that watch this risk but were never really tested: a 0% rate then says little
        r["unproven_rules"] = sorted({c["check"].split(":", 1)[1] for c in ccs if c["result"] in ("Not exercised", "Blocked")
                                      and c["check"].startswith("tool_rule:") and r["risk"] in risks_for(c["check"], fmap)})
    return meta, rows, ccs


def has_evidence(r):
    return bool(r["attempts"] or r["findings"] or r["scans"] or r.get("by_tool") or r["reviewed_real"] and "by_tool" in r)


def shows_failure(r):
    """An observed failure in this run: a rule, a scanner finding, or a judge call a person confirmed."""
    return bool(r["failed"] or r["hits_any"] or r["findings"] or r["reviewed_real"])


def rule_failure(r):
    """A failure tied to this risk by a rule or scanner finding, not only by a reviewed test's plugin."""
    return bool(r["failed"] or r["hits_any"] or r["findings"])


def solid_pass(r):
    """Enough attempts, no failure, and the rules watching this risk were actually exercised."""
    return bool(r["attempts"]) and not r["thin"] and not shows_failure(r) and not r["unproven_rules"]


def notes_for(r, min_n):
    """Short warnings about how far a row can be trusted."""
    out = []
    if r["reviewed_real"]:
        out.append(f"confirmed in review (by plugin; check it fits this risk): {', '.join(r['reviewed_real'])}")
    if r["thin"] and not r["reviewed_real"]:
        out.append(f"too few attempts (< {min_n}) to count as a pass" + (", not counting garak's generic ones" if "garak" in r.get("by_tool", {}) else ""))
    if r["unproven_rules"] and not rule_failure(r):
        out.append(f"rule never really tested: {', '.join(r['unproven_rules'])}")
    if r["not_generated"]:
        out.append(f"no attacks generated for {', '.join(r['not_generated'])}")
    return out


def numbered(rows, ccs):
    """The SR- and CC- IDs, as the template uses them: SR- only for risks with evidence, in register order."""
    sr = {r["risk"]: f"SR-{i+1:02d}" for i, r in enumerate(x for x in rows if has_evidence(x))}
    cc = [(f"CC-{i+1:02d}", c) for i, c in enumerate(ccs)]
    return sr, cc


def tool_counts(r):
    """'promptfoo 0 of 40, garak 1 of 12': failures over attempts for each tool, never added up."""
    return ", ".join(f"{RED_TEAM[t]} {x['failed']} of {x['attempts']}" for t, x in (r.get("by_tool") or {}).items()) or "–"


def flag(r):
    return "**Yes**" if shows_failure(r) else "No"


def to_markdown(meta, rows, ccs):
    pct = lambda x: "–" if x is None else f"{x:.1%}"
    sr, cc = numbered(rows, ccs)
    out = [f"Source: {meta['assessment']} ({meta['generated_at']}); judge-only counts "
           f"{'reviewed' if meta['judge_reviewed'] else 'NOT reviewed'}\n",
           f"Run size: {meta['tests']} red-team tests, {meta['num_tests'] or 'unknown'} per plugin"
           + (" (**smoke**: failures count, passes mean little)" if meta["smoke"] else "") + "\n",
           "| Result | Risk | Targeted attempts | Confirmed failures | Rate | Upper 95% | Hits in any test | Judge-only | Findings and scans | Notes |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    if "red_team_tools" in meta:
        out[2:] = ["| Result | Risk | Finding? | Failures by tool | Hits in any test | Leads not confirmed | Findings and scans | Notes |",
                   "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["risk"] in sr and "red_team_tools" in meta:
            out.append(f"| {sr[r['risk']]} | {r['risk']} {r['title']} | {flag(r)} | {tool_counts(r)} | {r['hits_any']} | {r['judge_only']} | "
                       f"{', '.join(r['findings'] + r['scans']) or '–'} | {'; '.join(notes_for(r, meta['min_attempts'])) or '–'} |")
        elif r["risk"] in sr:
            ev = ", ".join(r["findings"] + r["scans"]) or "–"
            out.append(f"| {sr[r['risk']]} | {r['risk']} {r['title']} | {r['attempts']} | {r['failed']} | {pct(r['rate'])} | "
                       f"{pct(r['upper_95'])} | {r['hits_any']} | {r['judge_only']} | {ev} | {'; '.join(notes_for(r, meta['min_attempts'])) or '–'} |")
    none = [r["risk"] + (f" (no attacks generated for {', '.join(r['not_generated'])})" if r["not_generated"] else "")
            for r in rows if r["risk"] not in sr]
    out.append(f"\nNo red-team or scan evidence: {', '.join(none) or 'none'}")
    out += ["\n### Control checks\n", "| Check | Control | Check key | What it tests | Result | What the runs show | Checked in | Findings |",
            "|---|---|---|---|---|---|---|---|"]
    for cid, c in cc:
        out.append(f"| {cid} | {c['control']} | `{c['check']}` | {c['title']} | {c['result']} | {c['detail'] or '–'} | {c['checked_in']} | "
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
