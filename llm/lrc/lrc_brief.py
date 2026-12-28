"""lrc.py brief: where an assessment stands, on one screen.

A new session (after /clear) reads this instead of every file. Everything in it is computed from the
folder, so it holds nothing that a file doesn't.
"""
import collections
import json

import lrc_assessment as la

# What the next step really needs to open. Paths are relative to the workflow folder, {d} is the assessment folder.
READ_NEXT = {
    "1 Describe": ["targets/{t}/target.yaml", "the app's source (app_dir), if given"],
    "2 Assess": ["{d}/capabilities.yaml", "targets/{t}/target.yaml"],
    "3 Build": ["targets/{t}/target.yaml (oracles and tool rules)", "`lrc.py scope {d} --to <file>` for the subagent"],
    "4 Test": ["targets/{t}/target.yaml"],
    "5 Decide": ["`lrc.py evidence {d}`, then the rows you need in {d}/security_results.md", "{d}/controls.yaml",
                 "the priority risks in {d}/risk_assessment.yaml", "{a}/notes.yaml"],
}


def redteam_state(man):
    """(one line on the red-team assessment, what to do next in it)."""
    a = man.get("redteam_assessment")
    if not a:
        return "none chosen yet", "owasp-llm-scope"
    adir = la.target_dir(man) / "assessments" / a
    if not (adir / "assessment.yaml").exists():
        return f"{a}: not set up", "owasp-llm-scope"
    fp = adir / "report" / "findings.json"
    if not fp.exists():
        begun = any((adir / "runs" / "promptfoo").glob("*.log")) if (adir / "runs").exists() else False
        return f"{a}: " + ("started, no report yet (still running, or it stopped)" if begun else "set up, not run"), "owasp-llm-run"
    d = json.loads(fp.read_text(encoding="utf-8"))
    j, tot = d.get("judge") or {}, d.get("totals") or {}
    if la.no_attacks(fp):
        return f"{a}: the run stopped before any attack was sent (see runs/run.log)", "owasp-llm-run"
    leads = ((j.get("review") or {}).get("leads") or {})
    total = leads.get("total", tot.get("judge_only_tests", 0)) or 0
    done = leads.get("reviewed", 0) or 0
    line = f"{a}: {tot.get('tests')} tests, {len(d.get('findings') or [])} confirmed findings, judge calls reviewed {done} of {total}"
    return line, ("owasp-llm-review-leads" if done < total else "")


def brief(d):
    man = la.read(d, "manifest.yaml") or {}
    rows, nxt = la.status(d)
    t = man.get("target", "")
    L = [f"# {man.get('assessment', d.name)}  (target: {t}, code: {man.get('code')}, user is the app's {man.get('user_role', '?')})", ""]
    for name, st, detail in rows:
        L.append(f"- {name}: {st}. {detail}")
    for f in ("capabilities.yaml", "risk_assessment.yaml", "controls.yaml", "residual.yaml"):
        rv = (la.read(d, f) or {}).get("review") or {}
        if rv.get("status") == "approved":
            L.append(f"  - {f} approved by {rv.get('by')} on {la.signed_on(rv)}")

    if la.read(d, "capabilities.yaml"):
        s = la.scope(d)
        ct = la.read(d, "controls.yaml") or {}
        cs = ct.get("controls") or []
        L += ["", "## Counts", f"- Capabilities: {', '.join(s['capabilities']) or 'none'}; borderline: {', '.join(s['borderline']) or 'none'}",
              f"- Risks: {len(s['applicable'])} applicable, {len(s['priority'])} priority"
              + (f", {len(s['unscored'])} not scored" if s["unscored"] else ""),
              f"- Priority: {', '.join(s['priority']) or 'none'}"]
        if cs:
            by = collections.Counter(c.get("status") for c in cs)
            L.append(f"- Controls: {len(cs)} of {len(s['controls_in_scope'])} in scope recorded ("
                     + ", ".join(f"{v} {k}" for k, v in by.most_common()) + ")")
        q = []
        low = [c["id"] for c in cs if c.get("confidence") == "low"]
        nc = [c["id"] for c in cs if c.get("status") == "not checked"]
        unk = [e.get("assessment") for e in man.get("earlier_runs") or [] if la.yn(e.get("same_app")) == "unknown"]
        if low and not la.approved(ct): q.append(f"Low-confidence controls to settle: {', '.join(low)}")
        if nc: q.append(f"Controls not checked: {', '.join(nc)}")
        if unk: q.append(f"Has the app changed since: {', '.join(unk)}? (`lrc.py same-app`)")
        if q:
            L += ["", "## Open"] + [f"- {x}" for x in q]

    line, rt_next = redteam_state(man) if man else ("none", "")
    L += ["", f"Red team: {line}"]
    errs, warns = la.check(d)
    L.append(f"check-assessment: {len(errs)} errors, {len(warns)} warnings" + ("" if not errs else ". First: " + errs[0]))
    if nxt:
        skill = rt_next or nxt[1] if nxt[0].startswith("4") else nxt[1]
        a = f"targets/{t}/assessments/{man.get('redteam_assessment')}"
        L += ["", f"## Next: {nxt[0]} -> {skill}", "Read only: " + "; ".join(
            x.format(d=d, t=t, a=a) for x in READ_NEXT.get(nxt[0], ["nothing yet"]))]
    else:
        L += ["", "## Next: nothing. The assessment is complete; its report is evaluation.html (open it in a browser)."]
    return "\n".join(L)


def cmd_brief(arg):
    print(brief(la.folder(arg)))
