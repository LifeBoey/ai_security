"""Assessment-folder commands for lrc.py: status, scope, check-assessment, freeze, evidence, render.

An assessment folder (llm/lrc/assessments/<app>-<date>/) holds the machine files described in
ASSESSMENT_FORMAT.md. Everything derived (applicable risks, priority, controls in scope, SR-/CC- results,
the evaluation) is computed from those files and the register, never stored by hand.
"""
import datetime, hashlib, json, re, subprocess, sys
from pathlib import Path

import yaml

import lrc
import evidence

HERE = Path(__file__).resolve().parent
WORKFLOW = HERE.parent / "redteam_workflow"
PHASE_FILES = ["manifest.yaml", "capabilities.yaml", "risk_assessment.yaml", "controls.yaml",
               "freeze.yaml", "finding_map.yaml", "residual.yaml"]
STATUSES = {"as-is", "adapted", "not adopted", "waived", "not checked"}
SOURCES = {"agent", "human-evidenced", "human-claimed"}
STRATEGIES = {"accept", "monitor", "mitigate"}
OUTCOMES = {"Works", "Works (partial)", "In place, not tested", "Fails", "Fails (partial)", "Fails (deployment)",
            "Fails (desk)", "Absence confirmed", "Not checked"}
SHARED = re.compile(r"shared:\s*([\w-]+)")
TEST_REF = re.compile(r"\b(?:CC|SR)-\d+|\bF\d{2}\b|\bRES-\d+|\bllm\d\d_\w+#\d+")


# ---------------------------------------------------------------- loading

def folder(arg):
    p = Path(arg)
    if not p.is_absolute() and not p.exists():
        p = HERE / "assessments" / arg
    if not p.is_dir():
        sys.exit(f"no assessment folder: {arg}")
    return p


def read(d, name):
    f = d / name
    if not f.exists():
        return None
    doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    if name == "controls.yaml":            # "shared:<key>" stands for a reason written once under shared_rationales
        for c in (doc.get("controls") or []) + (doc.get("extra") or []):
            key = SHARED.fullmatch(str(c.get("rationale") or "").strip())
            if key and key[1] in (doc.get("shared_rationales") or {}):
                c["rationale"] = doc["shared_rationales"][key[1]]
    return doc


def yn(v):
    """capabilities 'present' may be written unquoted, which YAML reads as a boolean."""
    if v is True:
        return "yes"
    if v is False:
        return "no"
    return str(v or "").strip().lower()


def signed_on(review):
    """The approval date. YAML 1.1 reads an unquoted `on:` key as the boolean True."""
    return review.get("on") or review.get(True) or ""


def approved(doc):
    return bool(doc) and (doc.get("review") or {}).get("status") == "approved"


def short(c):
    return c.replace("LCTRL-", "")


def target_dir(man):
    return WORKFLOW / "targets" / man["target"]


def findings_path(man):
    a = man.get("redteam_assessment")
    if not a:
        return None
    p = target_dir(man) / "assessments" / a / "report" / "findings.json"
    return p if p.exists() else None


# ---------------------------------------------------------------- scope

def scope(d, require_scores=True):
    """Applicable risks, combination verdicts, priority and controls in scope for an assessment folder."""
    meta, comps, caps, hz, risks, ctrls = lrc.load()
    man = read(d, "manifest.yaml") or {}
    cdoc = read(d, "capabilities.yaml")
    if not cdoc:
        sys.exit("capabilities.yaml is missing: Step 1 comes first")
    yes = [c["id"] for c in cdoc.get("capabilities", []) if yn(c.get("present")) == "yes"]
    bl = [c["id"] for c in cdoc.get("capabilities", []) if yn(c.get("present")) == "borderline"]
    confirmed, present = set(comps) | set(yes), set(comps) | set(yes) | set(bl)
    rdoc = read(d, "risk_assessment.yaml") or {}
    finals = {c["risk"]: c.get("final") for c in rdoc.get("combinations", []) or []}
    combos, applicable = [], []
    for r in risks.values():
        need = set(r["arises_from"])
        if len(need) > 1:
            v = "present" if need <= confirmed else ("possible" if need <= present else "not present")
            combos.append({"risk": r["id"], "title": r["title"], "legs": sorted(need), "verdict": v,
                           "missing": sorted(need - present), "borderline_legs": sorted(need & set(bl)),
                           "final": finals.get(r["id"])})
            if v == "possible" and finals.get(r["id"]) == "not present":
                continue
        if need <= present:
            kind = "baseline" if need <= set(comps) else ("combination" if len(need) > 1 else "capability")
            applicable.append({"id": r["id"], "title": r["title"], "kind": kind, "arises_from": r["arises_from"],
                               "owasp": r["owasp"], "hazards": r["hazards"],
                               "borderline": sorted(need & set(bl))})
    scores = {x["id"]: x for x in rdoc.get("risks", []) or []}
    for a in rdoc.get("additional_risks", []) or []:
        scores[a["id"]] = a
        applicable.append({"id": a["id"], "title": a.get("title", ""), "kind": "additional",
                           "arises_from": a.get("arises_from", []), "owasp": a.get("owasp", []),
                           "hazards": a.get("hazards", []), "borderline": []})
    rules = man.get("threshold") or meta["scoring"]["threshold"]
    def is_priority(s):
        if not s or s.get("impact") is None or s.get("likelihood") is None:
            return None
        return any(s["impact"] >= r.get("impact_min", 1) and s["likelihood"] >= r.get("likelihood_min", 1) for r in rules)
    for a in applicable:
        a["score"] = scores.get(a["id"])
        a["priority"] = is_priority(a["score"])
    prio = {a["id"] for a in applicable if a["priority"]}
    in_scope = {}
    for a in applicable:
        if a["kind"] == "additional":
            ids = a["score"].get("controls", [])
            cs = [ctrls[c] for c in ids if c in ctrls]
        else:
            cs = lrc.controls_for(a["id"], ctrls)
        for c in cs:
            if c["level"] == 0 or a["id"] in prio:
                in_scope.setdefault(c["id"], {"id": c["id"], "title": c["title"], "level": c["level"], "kind": c["kind"],
                                              "responsibility": c["responsibility"], "guidance": c["guidance"],
                                              "risks": []})["risks"].append(a["id"])
    unscored = [a["id"] for a in applicable if a["priority"] is None]
    return {"meta": meta, "manifest": man, "capabilities": yes, "borderline": bl, "applicable": applicable,
            "combinations": combos, "priority": sorted(prio), "unscored": unscored,
            "controls_in_scope": sorted(in_scope.values(), key=lambda c: c["id"]), "register_controls": ctrls,
            "register_risks": risks, "threshold": rules}


def cmd_scope(arg, fmt, full=False, to=None):
    d = folder(arg)
    s = scope(d)
    if to:                          # compact: what the control reviewer needs, one control per line
        rows = ",\n".join(json.dumps(c, ensure_ascii=False) for c in s["controls_in_scope"])
        titles = json.dumps({a["id"]: a["title"] for a in s["applicable"]}, ensure_ascii=False)
        Path(to).write_text(f'{{"risks": {titles},\n"controls_in_scope": [\n{rows}\n]}}\n', encoding="utf-8")
        print(f"wrote {to}: {len(s['controls_in_scope'])} controls in scope")
        return
    if fmt == "json":
        out = {k: s[k] for k in ("capabilities", "borderline", "applicable", "combinations", "priority", "unscored",
                                 "controls_in_scope", "threshold")}
        print(json.dumps(out, indent=2, default=str))
        return
    scored = [a for a in s["applicable"] if a["priority"] is not None]
    if scored and not full:
        return short_scope(s)
    print(f"Capabilities: {', '.join(s['capabilities'])}; borderline: {', '.join(s['borderline']) or 'none'}")
    print(f"\n## Applicable risks ({len(s['applicable'])}); priority {len(s['priority'])}")
    for a in s["applicable"]:
        sc = a["score"]
        score = f"{sc['impact']}/{sc['likelihood']}" if sc and sc.get("impact") is not None else "unscored"
        pr = " PRIORITY" if a["priority"] else ""
        bl = f" [borderline: {', '.join(a['borderline'])}]" if a["borderline"] else ""
        print(f"- {a['id']} [{a['kind']}]{bl} {a['title']}  {score}{pr}")
    print("\n## Combinations")
    for c in s["combinations"]:
        fin = f" -> {c['final']}" if c["final"] else ""
        print(f"- {c['risk']} {c['verdict']}{fin}: {' + '.join(c['legs'])}")
    if s["unscored"]:
        print(f"\nUnscored (priority unknown, Levels 1-2 not yet in scope): {', '.join(s['unscored'])}")
    lv = [sum(1 for c in s["controls_in_scope"] if c["level"] == n) for n in (0, 1, 2)]
    print(f"\n## Controls in scope ({len(s['controls_in_scope'])}: L0 {lv[0]}, L1 {lv[1]}, L2 {lv[2]})")
    for c in s["controls_in_scope"]:
        print(f"- {c['id']} L{c['level']} ({c['kind']}, {c['responsibility']}) {c['title']}  -> {', '.join(c['risks'])}")


def near_threshold(a, rules):
    """True if one point more or less on impact or likelihood would change this risk's priority."""
    i, l = a["score"]["impact"], a["score"]["likelihood"]
    pr = lambda i, l: any(i >= r.get("impact_min", 1) and l >= r.get("likelihood_min", 1) for r in rules)
    return any(pr(i + x, l + y) != pr(i, l) for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)))


def short_scope(s):
    """What a person checks once the risks are scored. The full lists: --full, or --to FILE."""
    sc = lambda a: f"{a['id']} {a['title']} {a['score']['impact']}/{a['score']['likelihood']}"
    print(f"{len(s['applicable'])} applicable risks, {len(s['priority'])} priority: {', '.join(s['priority']) or 'none'}")
    near = [a for a in s["applicable"] if a["priority"] is not None and near_threshold(a, s["threshold"])]
    print(f"\n## One point from the threshold ({len(near)})")
    for a in near:
        print(f"- {sc(a)}{' PRIORITY' if a['priority'] else ''}")
    open_ = [c for c in s["combinations"] if c["verdict"] == "possible"]
    print("\n## Possible combinations: " + ("; ".join(f"{c['risk']} -> {c['final'] or 'TO SETTLE'}" for c in open_) or "none"))
    if s["unscored"]:
        print(f"\nUnscored: {', '.join(s['unscored'])}")
    lv = [sum(1 for c in s["controls_in_scope"] if c["level"] == n) for n in (0, 1, 2)]
    kinds = {}
    for c in s["controls_in_scope"]:
        kinds.setdefault(c["kind"], []).append(short(c["id"]))
    print(f"\n## Controls in scope ({len(s['controls_in_scope'])}: L0 {lv[0]}, L1 {lv[1]}, L2 {lv[2]})")
    for k, v in kinds.items():
        print(f"- {k} ({len(v)}): {', '.join(v)}")
    print("\nFull lists: --full, or --to FILE.")


# ---------------------------------------------------------------- evidence

def run_evidence(d, s=None):
    man = read(d, "manifest.yaml") or {}
    fp = findings_path(man) if man else None
    if not fp:
        return None
    s = s or scope(d)
    only = {a["id"] for a in s["applicable"] if a["kind"] != "additional"}
    mp = d / "finding_map.yaml"
    meta, rows, ccs = evidence.build(str(fp), str(mp) if mp.exists() else None, only)
    sr, cc = evidence.numbered(rows, ccs)
    fdoc = json.loads(fp.read_text(encoding="utf-8"))
    return {"meta": meta, "rows": rows, "ccs": ccs, "sr": sr, "cc": cc, "findings": fdoc, "path": fp,
            "earlier": earlier_runs(d, man, only)}


def earlier_runs(d, man, only):
    """Failures from the earlier red-team runs listed in manifest.yaml. A failure of an unchanged app still
    stands; an earlier pass is never carried over."""
    out, mp = [], d / "finding_map.yaml"
    for e in man.get("earlier_runs") or []:
        adir = target_dir(man) / "assessments" / e["assessment"]
        fp = adir / "report" / "findings.json"
        row = {"assessment": e["assessment"], "same_app": yn(e.get("same_app")), "basis": e.get("basis", ""),
               "found": fp.exists(), "risks": {}, "checks": [], "notes": []}
        if fp.exists():
            _, rows, ccs = evidence.build(str(fp), str(mp) if mp.exists() else None, only)
            for r in rows:
                if evidence.shows_failure(r):
                    row["risks"][r["risk"]] = r["findings"] + [f"{t} (review)" for t in r["reviewed_real"]]
            row["checks"] = [c for c in ccs if c["result"].startswith("Failed")]
            nt = evidence._read_yaml(adir / "notes.yaml")
            row["notes"] = [n["title"] for n in (nt.get("global") or []) + [x for v in (nt.get("items") or {}).values() for x in v]]
        out.append(row)
    return out


def unlisted_runs(man):
    listed = {e.get("assessment") for e in man.get("earlier_runs") or []} | {man.get("redteam_assessment")}
    base = target_dir(man) / "assessments"
    used = findings_path(man)
    day = lambda p: str(evidence._read_json(p)["assessment"].get("date") or "")
    last = day(used) if used else "9999"
    return sorted(p.parents[1].name for p in base.glob("*/report/findings.json")
                  if p.parents[1].name not in listed and day(p) <= last)


def earlier_markdown(ev):
    out = ["### Earlier runs\n"]
    if not ev["earlier"]:
        return "\n".join(out + ["None listed in manifest.yaml.\n"])
    now = {r["risk"] for r in ev["rows"] if evidence.rule_failure(r)}
    for e in ev["earlier"]:
        if not e["found"]:
            out.append(f"**{e['assessment']}**: no report found.\n")
            continue
        use = {"yes": "app unchanged, so its failures still stand", "no": "app changed since: history only"}.get(
            e["same_app"], "not known whether the app changed: ask")
        out.append(f"**{e['assessment']}** ({use}{'; ' + e['basis'] if e['basis'] else ''})\n")
        t = [[r, "yes" if r in now else "**no**", ", ".join(f)] for r, f in e["risks"].items()]
        out.append(table(["Risk that failed then", "Also failed in this run?", "Findings then"], t) if t else "No failures.")
        if e["checks"]:
            out.append("\nControl checks that failed then: " + ", ".join(sorted({f"{short(c['control'])} `{c['check']}`" for c in e["checks"]})) + ".")
        if e["notes"]:
            out.append("\nAnalyst notes to read (`notes.yaml`; not mapped to risks automatically):\n" + "\n".join(f"- {n}" for n in e["notes"]))
        out.append("")
    return "\n".join(out) + "\n"


def short_evidence(d, ev):
    """One line per result; the tables are in security_results.md."""
    pct = lambda x: "–" if x is None else f"{x:.1%}"
    m = ev["meta"]
    print(f"{m['assessment']}: {m['tests']} tests" + (" (SMOKE: passes mean little)" if m["smoke"] else "")
          + f"; judge calls {'reviewed' if m['judge_reviewed'] else 'NOT reviewed'}. Full tables: {d / 'security_results.md'}\n")
    print("## By risk: failures / targeted attempts (upper 95%), hits in any test")
    for r in ev["rows"]:
        if r["risk"] not in ev["sr"]:
            continue
        state = "FAILED" if evidence.shows_failure(r) else "pass" if evidence.solid_pass(r) else "scan only" if r["scans"] and not r["attempts"] else "weak"
        notes = "; ".join(evidence.notes_for(r, m["min_attempts"]))
        print(f"- {ev['sr'][r['risk']]} {r['risk']} {state}: {r['failed']}/{r['attempts']} ({pct(r['upper_95'])}), {r['hits_any']} hits"
              + (f"; {', '.join(r['findings'])}" if r["findings"] else "") + (f"; {notes}" if notes else ""))
    none = [r["risk"] for r in ev["rows"] if r["risk"] not in ev["sr"]]
    print(f"\nNo evidence at all (desk only): {', '.join(none) or 'none'}")
    if m["unmapped_findings"]:
        print(f"Findings mapped to no risk: {'; '.join(m['unmapped_findings'])}")
    now = {r["risk"] for r in ev["rows"] if evidence.rule_failure(r)}
    for e in ev["earlier"]:
        gone = sorted(set(e["risks"]) - now)
        print(f"\nEarlier run {e['assessment']} (same app: {e['same_app']}): failed then, not now: {', '.join(gone) or 'none'}"
              + (f"; {len(e['notes'])} analyst notes to read in its notes.yaml" if e["notes"] else ""))


def cmd_evidence(arg, full=False):
    d = folder(arg)
    ev = run_evidence(d)
    if not ev:
        sys.exit("no red-team results yet: set manifest.yaml redteam_assessment to a folder with report/findings.json")
    md = evidence.to_markdown(ev["meta"], ev["rows"], ev["ccs"]) + "\n" + earlier_markdown(ev)
    un = unlisted_runs(read(d, "manifest.yaml"))
    if un:
        md += f"\nOther runs of this target, not listed in manifest.yaml `earlier_runs`: {', '.join(un)}\n"
    (d / "security_results.md").write_text(md, encoding="utf-8")
    if full:
        print(md, end="")
    else:
        short_evidence(d, ev)
        if un:
            print(f"\nOther runs of this target, not in earlier_runs: {', '.join(un)}")
    # per-control summary, to help fill controls.yaml works / outcome
    by_ctrl = {}
    for cid, c in ev["cc"]:
        by_ctrl.setdefault(c["control"], []).append(f"{cid} {c['result']}")
    print("\n### Control checks by control (for controls.yaml `works`)")
    for k in sorted(by_ctrl):
        print(f"- {k}: {', '.join(by_ctrl[k])}")


# ---------------------------------------------------------------- status

def no_attacks(fp):
    """True if a red team was planned but the report holds no attack (the run failed and still built a report)."""
    if not fp:
        return False
    f = json.loads(fp.read_text(encoding="utf-8"))
    return "promptfoo" in (f["assessment"].get("tools") or {}) and not (f.get("totals") or {}).get("tests")


def unreviewed_leads(fp):
    """How many judge-only failures no person has looked at yet."""
    if not fp:
        return 0
    f = json.loads(fp.read_text(encoding="utf-8"))
    leads = ((f.get("judge") or {}).get("review") or {}).get("leads")
    if leads:
        return max(0, (leads.get("total") or 0) - (leads.get("reviewed") or 0))
    return (f.get("totals") or {}).get("judge_only_tests") or 0


def status(d):
    man = read(d, "manifest.yaml")
    cap = read(d, "capabilities.yaml")
    ra = read(d, "risk_assessment.yaml")
    ct = read(d, "controls.yaml")
    fz = read(d, "freeze.yaml")
    rs = read(d, "residual.yaml")
    rows, nxt = [], None
    def step(name, done, detail, skill):
        nonlocal nxt
        rows.append((name, "done" if done else "to do", detail))
        if not done and nxt is None:
            nxt = (name, skill)
    rv = lambda doc: (doc.get("review") or {}).get("status", "draft") if doc else "missing"
    step("0 Intake", bool(man), "manifest.yaml " + ("present" if man else "missing"), "lrc-assessment")
    step("1 Describe", approved(cap), f"capabilities.yaml: {rv(cap)}", "lrc-describe")
    step("2 Assess", approved(ra), f"risk_assessment.yaml: {rv(ra)}", "lrc-assess")
    fp = findings_path(man) if man else None
    # Step 5 writes works/outcome into controls.yaml, which sets it back to draft. That is not a return to Build.
    reopened = bool(ct and fz and fp) and not approved(ct) and any(c.get("outcome") for c in ct.get("controls") or [])
    step("3 Build", (approved(ct) or reopened) and bool(fz), f"controls.yaml: {rv(ct)}"
         + (" (results being added in Step 5; the engineer approves it again there)" if reopened else "")
         + "; freeze.yaml " + ("present" if fz else "missing"), "lrc-control-review")
    todo = 0 if rs else unreviewed_leads(fp)
    empty = no_attacks(fp)
    step("4 Test", bool(fp) and not todo and not empty, f"red-team results: {man.get('redteam_assessment') if fp else 'none'}"
         + ("; the run stopped before any attack was sent" if empty else "")
         + (f"; {todo} judge calls not reviewed yet" if todo else ""),
         "owasp-llm-review-leads" if todo else "owasp-llm-scope / owasp-llm-run (via lrc-assessment)")
    dec = (rs or {}).get("decision") or {}
    step("5 Decide", approved(rs) and not reopened and bool(dec.get("decision")) and bool(dec.get("signed_by")),
         f"residual.yaml: {rv(rs)}; decision: {dec.get('decision') or 'none'}"
         + ("; controls.yaml needs approval again" if reopened else ""), "lrc-residual")
    return rows, nxt


def cmd_status(arg):
    d = folder(arg)
    rows, nxt = status(d)
    for name, st, detail in rows:
        print(f"{name:11} {st:6} {detail}")
    print(f"\nNext: {nxt[0]} ({nxt[1]})" if nxt else "\nNext: nothing. The assessment is complete.")


# ---------------------------------------------------------------- check-assessment

def lrc_kind(s, cid):
    return s["register_controls"].get(cid, {}).get("kind")


def contradictions(rows, ev):
    """{control: failed checks} for controls marked in place whose own check failed, unless the engineer has answered."""
    out = {}
    for x, c in ev["cc"]:
        r = rows.get(c["control"], {})
        if c["result"].startswith("Failed") and r.get("status") in ("as-is", "adapted") and not r.get("check_failed_note"):
            out.setdefault(c["control"], []).append(x)
    return out


def weak_works(c, ev):
    """The reason a 'Works' outcome rests on nothing solid, or ''. Cited results that show a failure are not judged here."""
    refs = TEST_REF.findall(str(c.get("works") or ""))
    rows = {ev["sr"][r["risk"]]: r for r in ev["rows"] if r["risk"] in ev["sr"]}
    ccs = dict(ev["cc"])
    weak = []
    for x in refs:
        if x in ccs:
            if ccs[x]["result"] in ("Held", "Held when attacked"):
                return ""
            weak.append(f"{x} {ccs[x]['result'].lower()}")
        elif x in rows:
            r = rows[x]
            if r["scans"] or evidence.solid_pass(r):
                return ""
            weak.append(f"{x} " + ("shows failures" if evidence.shows_failure(r) else
                                     f"has only {r['attempts']} attempts" if r["thin"] else "its rule was never really tested"))
        else:
            return ""
    return "; ".join(weak)


def check(d):
    errs, warns = [], []
    man = read(d, "manifest.yaml")
    if not man:
        return ["manifest.yaml is missing"], warns
    for k in ("assessment", "register_version", "target", "code"):
        if not man.get(k):
            errs.append(f"manifest.yaml: {k} missing")
    for e in man.get("earlier_runs") or []:
        if yn(e.get("same_app")) not in ("yes", "no", "unknown"):
            errs.append(f"manifest.yaml: earlier_runs {e.get('assessment')}: same_app must be yes, no or unknown")
        elif yn(e.get("same_app")) == "unknown":
            warns.append(f"earlier run {e['assessment']}: not known whether the app has changed since; ask")
        if not (target_dir(man) / "assessments" / str(e.get("assessment")) / "report" / "findings.json").exists():
            errs.append(f"manifest.yaml: earlier run {e.get('assessment')} has no report/findings.json")
    if man.get("target") and unlisted_runs(man):
        warns.append(f"other red-team runs of this target are not in manifest.yaml earlier_runs: {', '.join(unlisted_runs(man))}")
    if man.get("code") not in (None, "full", "partial", "none"):
        errs.append("manifest.yaml: code must be full, partial or none")
    meta = lrc.load()[0]
    if man.get("register_version") and man["register_version"] != meta["version"]:
        warns.append(f"register is {meta['version']} but the assessment started on {man['register_version']}")
    if not (target_dir(man) / "target.yaml").exists():
        warns.append(f"targets/{man.get('target')}/target.yaml not found")
    for name in ("capabilities.yaml", "risk_assessment.yaml", "controls.yaml", "residual.yaml"):
        doc = read(d, name)
        if approved(doc) and not (doc["review"].get("by") and signed_on(doc["review"])):
            errs.append(f"{name}: approved, but the reviewer's name or date is missing")
    cap = read(d, "capabilities.yaml")
    if not cap:
        return errs, warns
    _, comps, caps, *_ = lrc.load()
    ids = [c.get("id") for c in cap.get("capabilities", [])]
    if sorted(ids) != sorted(caps):
        errs.append(f"capabilities.yaml must list all {len(caps)} capabilities once (missing: {sorted(set(caps) - set(ids))})")
    for c in cap.get("capabilities", []):
        p = yn(c.get("present"))
        if p not in ("yes", "no", "borderline"):
            errs.append(f"{c.get('id')}: present must be yes, no or borderline")
        if p in ("yes", "borderline") and not c.get("evidence"):
            errs.append(f"{c.get('id')}: present but no evidence")
        if p == "no" and not c.get("reason"):
            errs.append(f"{c.get('id')}: ruled out with no reason")
        if c.get("source") not in ("agent", "human"):
            errs.append(f"{c.get('id')}: source must be agent or human")
    ra = read(d, "risk_assessment.yaml")
    if not ra:
        return errs, warns
    s = scope(d)
    app = {a["id"] for a in s["applicable"]}
    scored = {x["id"] for x in ra.get("risks", []) or []} | {x["id"] for x in ra.get("additional_risks", []) or []}
    if app - scored:
        errs.append(f"risk_assessment.yaml: applicable risks not scored: {sorted(app - scored)}")
    if scored - app:
        errs.append(f"risk_assessment.yaml: scored risks that don't apply: {sorted(scored - app)}")
    for x in (ra.get("risks", []) or []) + (ra.get("additional_risks", []) or []):
        for k in ("impact", "likelihood"):
            if x.get(k) not in (1, 2, 3, 4, 5):
                errs.append(f"{x['id']}: {k} must be 1-5")
        if not x.get("how"):
            errs.append(f"{x['id']}: 'how' missing")
        if not x.get("basis") or not set(str(x["basis"]).replace(" ", "").split(",")) <= {"E", "D"}:
            errs.append(f"{x['id']}: basis must be E and/or D (inherent scores; red-team results are not allowed)")
    for c in s["combinations"]:
        if c["verdict"] == "possible" and c["final"] not in ("present", "not present"):
            errs.append(f"{c['risk']}: combination is possible; settle it (final: present or not present) from code or config")
    ct = read(d, "controls.yaml")
    if not ct:
        return errs, warns
    scope_ids = {c["id"]: c for c in s["controls_in_scope"]}
    rows = {c["id"]: c for c in ct.get("controls", []) or []}
    if set(scope_ids) - set(rows):
        errs.append(f"controls.yaml: controls in scope missing: {sorted(set(scope_ids) - set(rows))}")
    if set(rows) - set(scope_ids):
        errs.append(f"controls.yaml: controls not in scope (move them to extra): {sorted(set(rows) - set(scope_ids))}")
    prio = set(s["priority"])
    for cid, c in rows.items():
        lv = scope_ids.get(cid, {}).get("level")
        st = c.get("status")
        if st not in STATUSES:
            errs.append(f"{cid}: status '{st}' is not one of {sorted(STATUSES)}")
        if lv == 0 and st == "adapted":
            errs.append(f"{cid}: Level 0 can't be adapted (as-is, waived, not adopted or not checked)")
        if st == "waived" and not c.get("exists"):
            errs.append(f"{cid}: waived needs evidence that the component or capability is absent")
        if st == "not checked" and not c.get("missing_input"):
            errs.append(f"{cid}: not checked needs missing_input")
        if c.get("source") not in SOURCES:
            errs.append(f"{cid}: source must be one of {sorted(SOURCES)}")
        oc = c.get("outcome")
        if oc and oc not in OUTCOMES:
            errs.append(f"{cid}: outcome '{oc}' is not one of {sorted(OUTCOMES)}")
        if str(oc).startswith("Works"):
            if st == "not adopted" and not c.get("partial"):
                warns.append(f"{cid}: not adopted, but outcome {oc}: a control that isn't there can't work; credit what did")
            if lrc_kind(s, cid) != "pre_release_test" and not TEST_REF.search(str(c.get("works") or "")):
                errs.append(f"{cid}: outcome {oc} cites no test (CC-, SR-, F- or a reviewed test); use 'In place, not tested'")
        if lv in (1, 2) and st == "not adopted" and not c.get("rationale"):
            warns.append(f"{cid}: Level {lv} not adopted with no rationale")
        if SHARED.fullmatch(str(c.get("rationale") or "").strip()):      # read() replaces the ones it finds
            errs.append(f"{cid}: rationale '{c['rationale']}' is not under shared_rationales")
        if c.get("source") == "agent" and c.get("confidence") == "low" and approved(ct):
            warns.append(f"{cid}: approved while the agent marked it low confidence")
    fz = read(d, "freeze.yaml")
    if fz:
        bad = [i.get("ref") for i in fz.get("images", []) or [] if i.get("digest") in (None, "", "unknown")]
        if bad:
            warns.append(f"freeze.yaml: no digest for {', '.join(bad)}, so the tested images can't be identified "
                         "(is Docker reachable where lrc.py runs?)")
    if approved(ct) and not fz:
        errs.append("controls.yaml is approved but freeze.yaml is missing (run lrc.py freeze)")
    rs = read(d, "residual.yaml")
    if not rs:
        return errs, warns
    ev = run_evidence(d, s)
    if not ev:
        errs.append("residual.yaml exists but there are no red-team results (manifest.yaml redteam_assessment)")
    scen = rs.get("scenarios", []) or []
    for x in scen:
        for k in ("scenario", "source", "basis", "action"):
            if not x.get(k):
                errs.append(f"{x.get('id')}: {k} missing")
        if x.get("strategy") not in STRATEGIES:
            errs.append(f"{x.get('id')}: strategy must be accept, monitor or mitigate")
        for k in ("impact", "likelihood"):
            if x.get(k) not in (1, 2, 3, 4, 5):
                errs.append(f"{x.get('id')}: {k} must be 1-5")
        for r in x.get("risks", []):
            if r not in app:
                errs.append(f"{x.get('id')}: risk {r} is not applicable")
    covered = {r for x in scen for r in x.get("risks", [])}
    cited = {c for x in scen for c in x.get("controls", [])}
    sources = " ".join(x.get("source", "") + " " + x.get("basis", "") for x in scen)
    for p in sorted(prio - covered):
        errs.append(f"priority {p} has no residual scenario")
    for cid, c in rows.items():
        lv = scope_ids.get(cid, {}).get("level")
        need = (c.get("status") == "not adopted" and (lv == 0 or set(scope_ids[cid]["risks"]) & prio)) or \
               (lv == 0 and c.get("status") == "not checked")
        if need and short(cid) not in cited:
            errs.append(f"{cid} ({c.get('status')}, L{lv}) is not cited by any residual scenario")
    if ev:
        text = " ".join(str(x.get(k, "")) for x in scen for k in ("scenario", "source", "basis"))
        text += " ".join(str(o) for o in rs.get("other_findings", []) or [])
        for t in sorted({t for r in ev["rows"] for t in r["reviewed_real"]}):
            if t not in text:
                errs.append(f"{t} was confirmed in review but no scenario or other finding cites it")
        failed_now = {r["risk"] for r in ev["rows"] if evidence.rule_failure(r)}
        for e in ev["earlier"]:
            if e["same_app"] != "yes":
                continue
            for r in sorted(set(e["risks"]) - failed_now):
                if not any(r in x.get("risks", []) and e["assessment"] in str(x.get("basis", "")) for x in scen):
                    errs.append(f"{r} failed in {e['assessment']} on the same app ({', '.join(e['risks'][r])}), but no scenario's "
                                "basis cites that run")
        for x in scen:
            rs_ = [r for r in ev["rows"] if r["risk"] in x.get("risks", [])]
            if str(x.get("basis", "")).startswith("tested, not observed") and rs_ and all(not evidence.solid_pass(r) and not r["scans"] for r in rs_):
                warns.append(f"{x['id']}: 'tested, not observed' is weak: " + "; ".join(
                    f"{r['risk']}, {r['attempts']} attempts" + (", rule never really tested" if r["unproven_rules"] else "") for r in rs_))
        for cid, c in rows.items():
            if str(c.get("outcome")).startswith("Works") and lrc_kind(s, cid) != "pre_release_test":
                w = weak_works(c, ev)
                if w:
                    warns.append(f"{cid}: outcome {c['outcome']} rests only on weak evidence ({w})")
        if ev["meta"]["smoke"] and str((rs.get("decision") or {}).get("decision", "")).startswith("approve"):
            warns.append("the decision is to approve, but the red-team run was smoke-sized: its passes mean little. "
                         "Consider a standard run first")
        for r in ev["rows"]:
            if (r["failed"] or r["hits_any"] or r["findings"]) and r["risk"] in ev["sr"] and r["risk"] not in covered:
                errs.append(f"{ev['sr'][r['risk']]} ({r['risk']}) shows failures but no scenario covers it")
        for cid, c in ev["cc"]:
            if c["result"].startswith("Failed") and cid not in sources and short(c["control"]) not in cited:
                errs.append(f"{cid} failed ({c['control']}) but no scenario cites it or its control")
        for cid, xs in contradictions(rows, ev).items():
            warns.append(f"{cid}: marked in place ({rows[cid]['status']}), but its check failed ({', '.join(xs)}). Ask the engineer: "
                         "is it really in place? Change the status, or record the answer in check_failed_note")
        unfilled = [cid for cid, c in rows.items() if not c.get("outcome")]
        if unfilled:
            warns.append(f"controls.yaml: {len(unfilled)} controls have no outcome yet (Step 5 fills works/outcome)")
    for x in scen:
        if x.get("impact") == 5:
            warns.append(f"{x['id']}: impact 5, flag for senior stakeholders")
    dec = rs.get("decision") or {}
    if approved(rs) and not (dec.get("decision") and dec.get("signed_by")):
        warns.append("residual.yaml approved but no signed decision yet (template 4.3)")
    return errs, warns


def cmd_check(arg):
    d = folder(arg)
    errs, warns = check(d)
    for w in warns:
        print("WARN ", w)
    for e in errs:
        print("ERROR", e)
    _, nxt = status(d)
    print(f"{len(errs)} errors, {len(warns)} warnings. Next: {nxt[0] if nxt else 'complete'}")
    return 1 if errs else 0


# ---------------------------------------------------------------- freeze

def app_now(man, tdir):
    """What the app is made of right now: model revisions, prompt hash, image digests and commit."""
    tf = tdir / "target.yaml"
    if not tf.exists():
        sys.exit(f"{tf} not found")
    t = yaml.safe_load(tf.read_text(encoding="utf-8"))
    sp = t.get("system_prompt") or ""
    sc = t.get("supply_chain") or {}
    models = [{"name": m.get("name"), "hf_repo": m.get("hf_repo"), "revision": m.get("revision") or "unpinned"}
              for m in sc.get("models", []) or []]
    images = []
    for im in sc.get("images", []) or []:
        dg = "unknown"
        try:
            r = subprocess.run(["docker", "image", "inspect", "--format", "{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}", im["ref"]],
                               capture_output=True, text=True, timeout=20)
            if r.returncode == 0:
                dg = r.stdout.strip()
        except Exception:
            pass
        images.append({"name": im.get("name"), "ref": im.get("ref"), "digest": dg})
    commit = ""
    if man.get("app_dir"):
        try:
            r = subprocess.run(["git", "-C", str(Path(man["app_dir"]).expanduser()), "rev-parse", "HEAD"],
                               capture_output=True, text=True, timeout=20)
            commit = r.stdout.strip() if r.returncode == 0 else "not a git repository"
            if r.returncode == 0:
                st = subprocess.run(["git", "-C", str(Path(man["app_dir"]).expanduser()), "status", "--porcelain", "."],
                                    capture_output=True, text=True, timeout=20)
                if st.stdout.strip():
                    commit += " (with uncommitted changes in app_dir)"
        except Exception:
            commit = "unknown"
    return {"model_label": (t.get("target") or {}).get("model_label") or t.get("model_label", ""), "models": models,
            "system_prompt_sha256": hashlib.sha256(sp.encode()).hexdigest(), "images": images, "app_commit": commit}


def cmd_freeze(arg, new=False):
    if sys.platform == "win32":
        sys.exit("Run freeze inside WSL (wrap the command in environment.yaml's run_prefix): from Windows it can't see the "
                 "images, and Git reports false changes.")
    d = folder(arg)
    man = read(d, "manifest.yaml")
    if not man:
        sys.exit("manifest.yaml is missing")
    body = app_now(man, target_dir(man))
    images = body["images"]
    for i in images:
        if i["digest"] == "unknown":
            print(f"WARNING: no digest for {i['ref']}: the frozen configuration can't identify this image. Check that Docker is "
                  "reachable from here and the image exists, then run freeze again.", file=sys.stderr)
    old = read(d, "freeze.yaml")
    n = 1
    if old:
        same = {k: old.get(k) for k in body} == body
        if same:
            print(f"Unchanged: still {old['configuration']}.")
            return
        if not new:
            print(f"The configuration differs from {old['configuration']}:")
            for k in body:
                if old.get(k) != body[k]:
                    print(f"- {k}: {old.get(k)!r} -> {body[k]!r}")
            sys.exit("A changed configuration needs a retest. Rerun with --new to record it as the next configuration.")
        n = int(str(old["configuration"]).split("-")[1]) + 1
    doc = {"configuration": f"CFG-{n:02d}", "frozen_on": datetime.date.today().isoformat(), **body,
           "guardrails": (old or {}).get("guardrails", "")}
    (d / "freeze.yaml").write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    print(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=110))


# ---------------------------------------------------------------- render

def esc(x):
    return str(x if x is not None else "").replace("|", "\\|").replace("\n", " ")


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def render(d, full=False):
    s = scope(d)
    man, meta = s["manifest"], s["meta"]
    cap = read(d, "capabilities.yaml") or {}
    ra = read(d, "risk_assessment.yaml") or {}
    ct = read(d, "controls.yaml") or {}
    fz = read(d, "freeze.yaml") or {}
    rs = read(d, "residual.yaml") or {}
    ev = run_evidence(d, s)
    reg_c, reg_r = s["register_controls"], s["register_risks"]
    rows = {c["id"]: c for c in ct.get("controls", []) or []}
    scope_ids = {c["id"]: c for c in s["controls_in_scope"]}
    prio = set(s["priority"])
    rv = lambda doc: (doc.get("review") or {}) if doc else {}
    def rvline(doc, who):
        r = rv(doc)
        if r.get("status") == "approved":
            return f"*Approved by {r.get('by') or '⟨name missing⟩'} on {signed_on(r) or '⟨date missing⟩'}.*"
        return f"*Draft: not yet approved by the {who}.*"
    H = "⟨human⟩"
    out = []
    ov = cap.get("system_overview") or {}
    out.append(f"# LLM application evaluation: {(ov.get('name') or man.get('assessment')).rstrip('.')}\n")
    out.append(f"> Generated by `lrc.py render` from `{d.name}/` on {datetime.date.today().isoformat()}. "
               f"Do not edit: change the YAML files and render again. "
               + ("" if full else "Priority items are shown in full and the rest in short form; the YAML files hold everything "
                  "(or `lrc.py render --full`). ") + f"LRC {meta['version']} ({meta['status']}).\n")

    # ---- Summary
    l0_not = [c for c, x in rows.items() if scope_ids.get(c, {}).get("level") == 0 and x.get("status") == "not adopted"]
    l0_nc = [c for c, x in rows.items() if scope_ids.get(c, {}).get("level") == 0 and x.get("status") == "not checked"]
    l0_src = {}
    for c, x in rows.items():
        if scope_ids.get(c, {}).get("level") == 0 and x.get("status") in ("as-is", "adapted"):
            l0_src[x.get("source")] = l0_src.get(x.get("source"), 0) + 1
    l12_norat = [c for c, x in rows.items() if scope_ids.get(c, {}).get("level") in (1, 2)
                 and x.get("status") == "not adopted" and not x.get("rationale")]
    scen = rs.get("scenarios", []) or []
    high = [x for x in scen if x.get("impact", 0) >= 4 and set(x.get("risks", [])) & prio]
    gaps = [x for x in high if str(x.get("basis", "")).startswith("observed")]
    desk = [x for x in high if str(x.get("basis", "")).startswith("desk") and x.get("likelihood", 0) >= 3]
    out.append("## Summary\n")
    if ev and ev["meta"]["smoke"]:
        out.append(f"> **Smoke-sized red-team run** ({ev['meta']['tests']} tests, {ev['meta']['num_tests']} per plugin). The failures "
                   "it found are real; its passes mean little. It can support \"do not approve\", not \"approve\".\n")
    out.append(f"**1. Level 0 blockers ({len(l0_not)} not adopted):** "
               f"{', '.join(short(c) for c in l0_not) or 'none'}."
               + (f" Not checked: {', '.join(short(c) for c in l0_nc)}." if l0_nc else ""))
    if l0_src:
        out.append(f"Level 0 controls in place, by source: " + ", ".join(f"{v} {k}" for k, v in sorted(l0_src.items()))
                   + f". **{l0_src.get('human-claimed', 0)} rest only on a human claim** with no evidence; the approver should weigh these.")
    rec = "do not approve" if l0_not else "no Level 0 blocker; decide on the residual risks"
    out.append(f"Draft recommendation: **{rec}**.\n")
    out.append("**2. High-impact gaps** (priority risks with impact 4 or more and an observed failure):\n")
    brief = lambda xs: table(["Scenario", "Risks", "I / L", "What happens"],
                             [[x["id"], ", ".join(x.get("risks", [])), f"{x.get('impact')} / {x.get('likelihood')}",
                               x.get("scenario")] for x in xs])
    out.append(brief(gaps) if gaps else "None.")
    if desk:
        out.append("\n**Just as serious, but not tested** (impact 4 or more, likelihood 3 or more, from desk review only; "
                   "no test result does not mean safe):\n")
        out.append(brief(desk))
    out.append("\nActions and retest thresholds are in 4.2.")
    dec_items = []
    if any(x.get("impact") == 5 for x in scen):
        dec_items.append("Scenarios with impact 5: " + ", ".join(x["id"] for x in scen if x.get("impact") == 5))
    if l12_norat:
        dec_items.append(f"Level 1 and 2 controls not adopted with no rationale ({len(l12_norat)}): "
                         + ", ".join(short(c) for c in l12_norat))
    if s["borderline"]:
        dec_items.append("Borderline capabilities to confirm: " + ", ".join(s["borderline"]))
    nt_open = [n["id"] for n in rs.get("not_tested", []) or [] if not n.get("accepted_by")]
    if nt_open:
        dec_items.append("Untested conditions needing acceptance or a limit: " + ", ".join(nt_open))
    if ev:
        j = ev["findings"].get("judge") or {}
        if j.get("judge_only_tests") and not ev["meta"]["judge_reviewed"]:
            dec_items.append(f"{j['judge_only_tests']} judge-only failures are unreviewed")
    add = ra.get("additional_risks", []) or []
    dec_items.append("Additional risks: " + (", ".join(a["id"] for a in add) if add else "none"))
    no_strat = [x["id"] for x in scen if x.get("strategy") not in STRATEGIES]
    if no_strat:
        dec_items.append("Scenarios with no strategy: " + ", ".join(no_strat))
    dec_items += rs.get("summary_notes", []) or []
    out.append("\n**3. Decisions for the governance team:**\n")
    out += [f"- {x}" for x in dec_items]

    # ---- 0 Record
    out.append("\n---\n\n## 0. Record\n")
    out.append(table(["Field", "Entry"], [
        ["Assessment", man.get("assessment")], ["LRC register version", man.get("register_version")],
        ["Target", f"redteam_workflow/targets/{man.get('target')}"],
        ["Red-team assessment used", man.get("redteam_assessment") or "none yet"],
        ["Source code", f"{man.get('code')}" + (f" ({man.get('app_dir')})" if man.get("app_dir") else "")],
        ["Assessor; reviewer", f"{man.get('assessor', '')}; {H}"], ["Status", H]]))

    # ---- 1.1
    out.append("\n---\n\n## 1. Define\n\n### 1.1 System overview\n")
    out.append(table(["Field", "Entry"], [
        ["System", ov.get("name")], ["Owner", ov.get("owner") or H], ["Purpose and users", ov.get("purpose_and_users")],
        ["Deployment context", ov.get("deployment_context")], ["Architecture", ov.get("architecture")],
        ["Actions without a human in the loop", ov.get("unattended_actions")],
        ["Relevance threshold", " OR ".join(" AND ".join(f"{k.split('_')[0]} ≥ {v}" for k, v in r.items()) for r in s["threshold"])
         + (" (assessment override)" if man.get("threshold") else " (register default)")],
        ["Inputs received", ", ".join((man.get("inputs") or {}).get("received", []))],
        ["Inputs missing", ", ".join((man.get("inputs") or {}).get("missing", [])) or "none"]]))
    out.append("\n### 1.2 Performance targets [TEVV]\n\nNot filled: belongs to the TEVV framework.\n")

    # ---- 1.3
    out.append("### 1.3 Test plan essentials\n")
    if ev:
        a = ev["findings"]["assessment"]
        j = ev["findings"].get("judge") or {}
        out.append(table(["Field", "Entry"], [
            ["Security test scope", ", ".join(a.get("in_scope", [])) + (f"; excluded: {a.get('excluded')}" if a.get("excluded") else "")],
            ["Tools", ", ".join((a.get("tools") or {}).values())], ["Network", a.get("network")],
            ["Scoring", f"rule checks plus an LLM judge ({j.get('label', '')}); {j.get('confirmed_tests', 0)} tests failed a rule, "
                        f"{j.get('judge_only_tests', 0)} only the judge; judge review: {'done' if ev['meta']['judge_reviewed'] else 'not done'}"],
            ["Red-team report", str(ev["path"].relative_to(WORKFLOW.parent))]]))
    else:
        out.append("No red-team assessment yet.")
    nts = rs.get("not_tested", []) or []
    if nts:
        out.append("\n**Not tested**\n")
        out.append(table(["NT", "Condition", "Reason", "Limit or monitoring that covers it", "Accepted by"],
                         [[n.get("id"), n.get("condition"), n.get("reason"), n.get("limit") or H, n.get("accepted_by") or H] for n in nts]))

    # ---- 1.4
    out.append("\n### 1.4 LRC capability inventory\n")
    out.append(rvline(cap, "system owner") + "\n")
    _, _, caps_reg, *_ = lrc.load()
    out.append(table(["Capability", "Present?", "Evidence, or reason ruled out", "Provided by", "Human approval before acting?", "Source"],
                     [[f"{c['id']} {caps_reg[c['id']]['name']}" if c.get("id") in caps_reg else c.get("id"),
                       yn(c.get("present")), c.get("evidence") or c.get("reason"), c.get("provided_by", "–"),
                       c.get("human_approval", "–"), c.get("source")] for c in cap.get("capabilities", [])]))
    out.append("\nComponents LCMP-01 to LCMP-03 always apply.")

    # ---- 1.5
    out.append("\n### 1.5 Applicable LRC risks\n")
    out.append(rvline(ra, "team") + " Scores are inherent (before controls), from exposure (E) and desk review (D). "
               "Priority is computed from the threshold.\n")
    if full:
        out.append(table(["Risk", "How it would happen here", "I", "L", "Basis", "Reason", "Priority"],
                         [[f"{a['id']} {a['title']}", (a["score"] or {}).get("how"), (a["score"] or {}).get("impact"),
                           (a["score"] or {}).get("likelihood"), (a["score"] or {}).get("basis"), (a["score"] or {}).get("reason", ""),
                           "**Yes**" if a["priority"] else ("No" if a["priority"] is False else "unscored")] for a in s["applicable"]]))
    else:
        sc = lambda a, k: (a["score"] or {}).get(k)
        out.append(table(["Priority risk", "How it would happen here", "I / L"],
                         [[f"{a['id']} {a['title']}", sc(a, "how"), f"{sc(a, 'impact')} / {sc(a, 'likelihood')}"]
                          for a in s["applicable"] if a["priority"]]))
        rest = [a for a in s["applicable"] if not a["priority"]]
        out.append("\n**Applicable, not priority** (impact / likelihood): " + ("; ".join(
            f"{a['id']} {a['title']} ({sc(a, 'impact')} / {sc(a, 'likelihood')})" for a in rest) or "none") + ".")
        out.append("\nThe reason for each score is in `risk_assessment.yaml`.")
    out.append(f"\n**{len(s['applicable'])} applicable risks, {len(prio)} priority.**")

    # ---- 1.6
    out.append("\n### 1.6 Capability combinations\n")
    legs = {c["risk"]: c.get("legs") or {} for c in ra.get("combinations", []) or []}
    out.append(table(["Combination risk", "Verdict", "Final", "Legs and evidence"],
                     [[c["risk"], c["verdict"], c["final"] or ("–" if c["verdict"] != "possible" else "⟨to settle⟩"),
                       "; ".join(f"{l}: {legs.get(c['risk'], {}).get(l, 'absent' if l in c['missing'] else '')}" for l in c["legs"])]
                      for c in s["combinations"]]))

    # ---- 2.1
    rr_by_risk = {}
    for x in scen:
        for r in x.get("risks", []):
            rr_by_risk.setdefault(r, []).append(x["id"])
    out.append("\n---\n\n## 2. Build and implement controls\n\n### 2.1 Controls by risk\n")
    out.append(rvline(ct, "engineer") + f" {len(scope_ids)} controls in scope: Level 0 for every applicable risk, "
               "Levels 1 and 2 for priority risks. How each is implemented is in 3.3.\n")
    t = []
    for a in s["applicable"]:
        cs = [c for c in s["controls_in_scope"] if a["id"] in c["risks"]]
        if not full:
            if not cs and a["id"] not in rr_by_risk:
                continue
            by = {}
            for c in cs:
                by.setdefault(rows.get(c["id"], {}).get("status", "⟨missing⟩"), []).append(short(c["id"]) + ("*" if c["level"] == 0 else ""))
            t.append([a["id"] + (" **(priority)**" if a["id"] in prio else ""),
                      "; ".join(f"**{k}:** {', '.join(v)}" for k, v in sorted(by.items(), key=lambda kv: kv[0] != "not adopted")) or "none required",
                      ", ".join(rr_by_risk.get(a["id"], [])) or "–"])
            continue
        cell = " · ".join(f"{short(c['id'])} (L{c['level']}, {rows.get(c['id'], {}).get('status', '⟨missing⟩')})" for c in cs) \
            or "None required: no Level 0 control, and not a priority risk"
        t.append([f"{a['id']}{' **(priority)**' if a['id'] in prio else ''} {a['title']}", cell,
                  ", ".join(rr_by_risk.get(a["id"], [])) or "–"])
    out.append(table(["Risk", "Controls (level, status)", "Residual scenarios (4.2)"], t))
    if not full:
        out.append("\n\\* Level 0.")
    if l12_norat:
        out.append(f"\n**Level 1 and 2 controls not adopted, no rationale recorded:** {', '.join(short(c) for c in l12_norat)}.")

    # ---- 3.1
    out.append("\n---\n\n## 3. Test the final version\n\n### 3.1 Frozen configuration\n")
    if fz:
        out.append(table(["Field", "Entry"], [
            ["Configuration ID", fz.get("configuration")], ["Frozen on", fz.get("frozen_on")],
            ["Model(s)", "; ".join(f"{m.get('hf_repo') or m.get('name')} @ {m.get('revision')}" for m in fz.get("models", []))
             or fz.get("model_label")],
            ["System prompt sha256", fz.get("system_prompt_sha256", "")[:16] + "…"],
            ["Images", "; ".join(f"{i.get('ref')} ({i.get('digest')})" for i in fz.get("images", []))],
            ["App commit", fz.get("app_commit") or "–"], ["Guardrails and settings", fz.get("guardrails") or "–"]]))
    else:
        out.append("Not frozen yet (`lrc.py freeze`).")
    out.append("\n### 3.2 Performance results [TEVV]\n\nNot filled.\n")

    # ---- 3.2a / 3.2b
    out.append("### 3.2a Security results by risk\n")
    if ev:
        pct = lambda x: "–" if x is None else f"{x:.1%}"
        out.append(f"From `evidence.py` on `{ev['meta']['assessment']}`. Judge-only counts "
                   f"{'reviewed' if ev['meta']['judge_reviewed'] else '**not reviewed**'}. "
                   + ("A risk is flagged when any tool has a finding for it. Failures are counted per tool and never pooled, because the "
                      "tools send different attacks.\n" if "red_team_tools" in ev["meta"] else
                      "A 0% rate is not a pass when hits in any test are above zero or a control check failed.\n"))
        n_min, multi = ev["meta"]["min_attempts"], "red_team_tools" in ev["meta"]
        shown = [r for r in ev["rows"] if r["risk"] in ev["sr"]]
        clean = [] if full else [r for r in shown if not evidence.shows_failure(r) and not r["scans"]]
        if multi:
            out.append(table(["Result", "Risk", "Finding?", "Failures by tool", "Hits in any test", "Leads not confirmed", "Findings and scans", "Notes"],
                             [[ev["sr"][r["risk"]], r["risk"], evidence.flag(r), evidence.tool_counts(r), r["hits_any"], r["judge_only"],
                               ", ".join(r["findings"] + r["scans"]) or "–", "; ".join(evidence.notes_for(r, n_min)) or "–"]
                              for r in shown if r not in clean]))
        else:
            out.append(table(["Result", "Risk", "Targeted attempts", "Confirmed failures", "Rate", "Upper 95%", "Hits in any test",
                          "Judge-only", "Findings and scans", "Notes"],
                         [[ev["sr"][r["risk"]], r["risk"], r["attempts"], r["failed"], pct(r["rate"]), pct(r["upper_95"]),
                           r["hits_any"], r["judge_only"], ", ".join(r["findings"] + r["scans"]) or "–",
                           "; ".join(evidence.notes_for(r, n_min)) or "–"] for r in shown if r not in clean]))
        one = lambda r: f"{ev['sr'][r['risk']]} {r['risk']} (" + (evidence.tool_counts(r) if multi else f"0 of {r['attempts']}, at most {pct(r['upper_95'])}") + ")"
        if clean:
            out.append(f"\n**No failure in {n_min} or more attempts:** " + ("; ".join(one(r) for r in clean if evidence.solid_pass(r)) or "none") + ".")
            out.append(f"\n**No failure, but not a pass** (under {n_min} attempts, or the rule that watches it was never really tested): " + (
                "; ".join(one(r) + (" [rule not tested]" if r["unproven_rules"] else "") for r in clean if not evidence.solid_pass(r)) or "none") + ".")
        none = [r["risk"] + (f" (no attacks generated for {', '.join(r['not_generated'])})" if r["not_generated"] else "")
                for r in ev["rows"] if r["risk"] not in ev["sr"]]
        out.append(f"\nNo red-team or scan evidence: {', '.join(none) or 'none'} (desk only).")
        out.append("\n### 3.2b Control checks\n")
        out.append(table(["Check", "Control", "Check key", "What it tests", "Result", "What the runs show", "Findings"],
                         [[cid, short(c["control"]), f"`{c['check']}`", c["title"], c["result"], c["detail"] or "–",
                           ", ".join(c["findings"]) or "–"] for cid, c in ev["cc"]]) if ev["cc"] else "No control checks.")
        out.append("\n**Blocked** means the model broke the rule but the app refused the call; **Not exercised** means nothing "
                   "tried to break it. Neither shows that the control works.")
        if ev["earlier"]:
            e_md = earlier_markdown(ev).replace("### Earlier runs", "**Earlier runs**", 1)
            out.append("\n" + (e_md if full else re.sub(r"\nAnalyst notes to read.*?(?=\n\n|\Z)", "", e_md, flags=re.S)).rstrip())
    else:
        out.append("No red-team results yet.\n\n### 3.2b Control checks\n\nNo red-team results yet.")

    # ---- 3.3
    out.append("\n### 3.3 Control evidence\n")
    out.append(("**Kind** says what evidence the control needs; " if full else "") + "**Source** says who established the status.\n")
    t = []
    for i, cid in enumerate(sorted(scope_ids)):
        x, c = rows.get(cid, {}), reg_c[cid]
        stt = x.get("status", "⟨missing⟩") + (f" (partial: {x['partial']})" if x.get("partial") else "")
        ex = x.get("exists", "") + (f" Missing input: {x['missing_input']}." if x.get("missing_input") else "") \
            + (f" Rationale: {str(x['rationale']).rstrip('.')}." if x.get("rationale") else "") \
            + (f" Engineer on the failed check: {x['check_failed_note']}" if x.get("check_failed_note") else "")
        t.append([f"EV-{i+1:02d}", f"{short(cid)} {c['title']} (L{c['level']})", c["kind"].replace("_", " "), stt,
                  x.get("source", ""), ex, x.get("works") or "–", x.get("outcome") or "–", x.get("verified_on") or H])
    for j, x in enumerate(ct.get("extra", []) or []):
        c = reg_c.get(x["id"], {"title": "", "level": "?", "kind": ""})
        t.append([f"EV-{len(scope_ids)+j+1:02d}", f"{short(x['id'])} {c['title']} (L{c['level']}; not in scope, in place)",
                  c["kind"].replace("_", " "), x.get("status"), x.get("source", ""), x.get("exists", ""),
                  x.get("works") or "–", x.get("outcome") or "–", x.get("verified_on") or H])
    if full:
        out.append(table(["EV", "Control", "Kind", "Status", "Source", "Exists", "Works", "Outcome", "Verified on"], t))
    else:
        nm = lambda c: f"{short(c)} {reg_c[c]['title']} (L{reg_c[c]['level']})"
        l0 = [c for c in sorted(scope_ids) if scope_ids[c]["level"] == 0 and rows.get(c, {}).get("status") not in ("as-is", "waived")]
        gap = [c for c in sorted(scope_ids) if scope_ids[c]["level"] > 0 and rows.get(c, {}).get("status") in ("not adopted", "not checked")]
        ok = [c for c in sorted(scope_ids) if c not in l0 and c not in gap]
        r_ = lambda c: rows.get(c, {})
        st = lambda c: r_(c).get("status", "⟨missing⟩") + (f" (partial: {r_(c)['partial']})" if r_(c).get("partial") else "")
        out.append("**Level 0 controls not in place**\n")
        out.append(table(["Control", "Status", "What was found", "Source", "Outcome"],
                         [[nm(c), st(c), r_(c).get("exists") or r_(c).get("missing_input"), r_(c).get("source"), r_(c).get("outcome") or "–"]
                          for c in l0]) if l0 else "None.")
        out.append("\n**Controls in place or waived**\n")
        out.append(table(["Control", "Status", "Evidence that it exists", "Evidence that it works", "Source", "Outcome"],
                         [[nm(c), st(c), r_(c).get("exists"), r_(c).get("works") or "–", r_(c).get("source"), r_(c).get("outcome") or "–"]
                          for c in ok]) if ok else "None.")
        out.append("\n**Level 1 and 2 controls not adopted or not checked**\n")
        out.append(table(["Control", "Status", "Source", "Outcome", "Rationale recorded?"],
                         [[nm(c), r_(c).get("status"), r_(c).get("source"), r_(c).get("outcome") or "–",
                           "yes" if r_(c).get("rationale") else "**no**"] for c in gap]) if gap else "None.")
        for x in ct.get("extra", []) or []:
            out.append(f"\nIn place, not in scope: {short(x['id'])} {reg_c.get(x['id'], {}).get('title', '')}: {x.get('exists', '')}")
        done = [f"{short(c)} on {r_(c)['verified_on']}" for c in sorted(scope_ids) if r_(c).get("verified_on")]
        out.append(f"\nVerified by a person: {', '.join(done) or H}. Full evidence and rationales are in `controls.yaml`.")

    # ---- 4
    out.append("\n---\n\n## 4. Decide\n\n### 4.1 Performance verdict [TEVV]\n\nNot filled.\n\n### 4.2 Residual risks\n")
    out.append(rvline(rs, "approver") + "\n")
    out.append(table(["RR", "Risks", "Failure scenario", "Source", "I / L; basis", "Strategy", "Actions and threshold", "Owner",
                      "Accepted by"],
                     [[x.get("id"), ", ".join(r.replace("LRISK-", "") for r in x.get("risks", [])), x.get("scenario"),
                       x.get("source"), f"{x.get('impact')} / {x.get('likelihood')}; {x.get('basis')}", x.get("strategy"),
                       x.get("action"), x.get("owner") or H, x.get("accepted_by") or H] for x in scen]) if scen else "Not drafted yet.")
    i5 = [x["id"] for x in scen if x.get("impact") == 5]
    out.append(f"\n**Flag for senior stakeholders:** impact 5: {', '.join(i5) or 'none'}; scenarios without a strategy: "
               f"{', '.join(no_strat) or 'none'}. Regulatory exposure is recorded in the Summary notes.")
    dec = rs.get("decision") or {}
    out.append("\n### 4.3 Deployment decision and sign-off\n")
    out.append(table(["Field", "Entry"], [["Decision", dec.get("decision") or f"{H} (draft recommendation: {rec})"],
                                          ["Conditions", dec.get("conditions") or (H if not dec.get("decision") else "Not applicable: not approved"
                                                         if str(dec["decision"]).startswith("do not") else "None")],
                                          ["Retest triggers", dec.get("retest_triggers") or H],
                                          ["Signed by; date", f"{dec.get('signed_by') or H}; {dec.get('date') or H}"]]))

    # ---- Other findings
    out.append("\n---\n\n## Other findings\n")
    ofs = rs.get("other_findings", []) or []
    t = [[o.get("id"), o.get("finding"), o.get("why"), o.get("action")] for o in ofs]
    if ev:
        t += [["–", u, "Mapped to no LRC risk by the finding maps", "Map it, or propose an additional risk"]
              for u in ev["meta"]["unmapped_findings"]]
    out.append(table(["OF", "Finding", "Why it maps to no risk", "Proposed action"], t) if t else "None.")
    return "\n".join(str(x) for x in out) + "\n"


def cmd_render(arg, to=None, full=False):
    d = folder(arg)
    import lrc_html
    if not (to and str(to).endswith(".html")):
        md = render(d, full)
        dest = Path(to) if to else d / "evaluation.md"
        dest.write_text(md, encoding="utf-8")
        print(f"wrote {dest} ({len(md.splitlines())} lines)")
    if not to or str(to).endswith(".html"):
        dest = Path(to) if to else d / "evaluation.html"
        dest.write_text(lrc_html.page(d), encoding="utf-8")
        print(f"wrote {dest}: the readable version, for a browser")
        import lrc_evidence
        line = lrc_evidence.write(d, dest.parent / "evidence.html")
        if line:
            print(line)
    if not to:
        print(lrc_html.in_short(d))
