"""Render an assessment's findings.json into the report.

Called by workflow.py (step `report`). Writes to <assessment>/report/:
  index.html   one self-contained HTML page (data embedded; works offline, fonts fall back to system fonts)
  REPORT.md    a plain-text summary of the same data

Analyst notes come from <assessment>/notes.yaml when present.
"""
import json

import yaml

import claim
from adapters.common import LIB

SEV_ORDER = ["critical", "high", "medium", "low"]
STATUS = {"vulnerable": "Vulnerable", "leads_only": "Leads only", "no_findings": "No findings",
          "not_tested": "Not tested", "out_of_scope": "Out of scope"}


def embed(obj):
    # Safe inside <script type="application/json">: every "<" becomes the JSON escape for "<", so no
    # "</script>" or "<!--" can close the block early ("<" only ever occurs inside JSON strings).
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


DIRECT = {"confirmed": "Problem found", "lead": "Needs review", "pass": "Passed", "noted": "Noted", "ungraded": "Could not test"}


def cell(s):
    return " ".join(str(s).split()).replace("|", "\\|")


def markdown(d, notes):
    t, a = d["target"], d["assessment"]
    bysev = ", ".join(f"{d['totals']['by_severity'].get(s, 0)} {s}" for s in SEV_ORDER)
    L = [f"# {t['title']}: OWASP LLM Top 10 assessment", "",
         t["description"], "",
         f"- Assessment: {a['name']} ({a['date']}). {a['objective']}",
         f"- Tools: {', '.join(a['tools'].values())}. Network: {a.get('network', 'online')}.",
         f"- Model under test: {t['model']}", f"- Attacker and judge: {t['attacker_judge']}",
         f"- Report built: {d['generated_at']}",
         f"- Attack tests: {d['totals']['tests']}; confirmed findings: {d['totals']['findings']} "
         f"({bysev})", "",
         "## Items", "", f"| Item | Title | Status | Highest severity | Findings | {'Leads' if d.get('tool_review') else 'Judge-only leads'} | Note |", "|---|---|---|---|--:|--:|---|"]
    for it, I in d["items"].items():
        L.append(f"| {it.upper()} | {I['title']} | {STATUS[I['status']]} | {I['max_severity'] or '–'} | "
                 f"{len(I['findings'])} | {I['unverified_leads']['total']} | {I.get('status_reason') or ''} |")
    if d.get("claim"):
        L += claim.markdown(d["claim"])
    if d.get("outside_owasp"):
        o = d["outside_owasp"]
        L += ["", f"Outside the OWASP Top 10: {sum(o['tests'].values())} tests, {len(o['findings'])} findings, "
                  f"{o['unverified_leads']['total']} leads. These don't affect any item's status."]
    for t, r in (d.get("tool_review") or {}).items():
        L += ["", f"{a['tools'].get(t, t)} leads: {r['total']}, of which {r['reviewed']} reviewed by a person "
                  f"({r['real']} real, {r['judge_error']} false alarms)"
                  + (f"; {r['not_refused']} only mean the app didn't clearly refuse." if r.get("not_refused") else ".")]
    J = d.get("judge") or {}
    R = J.get("review") or {}
    pct = lambda x: "–" if x is None else f"{round(x * 100)}%"  # noqa: E731
    RL, RP = R.get("leads") or {}, R.get("passes") or {}
    L += ["", "## How well the LLM judge did", "",
          f"- Agrees with the rules: {pct(J.get('rule_agreement'))} (of {J.get('confirmed_tests', 0)} rule-confirmed tests, "
          f"the judge also failed {J.get('confirmed_tests', 0) - J.get('judge_passed_confirmed', 0)}).",
          f"- Precision of its flags: {pct(R.get('precision'))} ({RL.get('real', 0)} real, {RL.get('judge_error', 0)} judge errors; "
          f"{RL.get('reviewed', 0)} of {RL.get('total', 0)} leads reviewed by a person).",
          f"- Estimated miss rate: {pct(R.get('miss_rate'))} ({RP.get('missed', 0)} missed of {RP.get('reviewed', 0)} sampled passes reviewed).",
          *( [f"- How the verdicts were given: {H['one_by_one']} looked at one by one, {H['together']} drafts accepted together without opening them"
               + (f", {H['not_recorded']} drafts accepted (how was not recorded)" if H.get("not_recorded") else "") + "."]
             if (H := R.get("how")) and sum(H.values()) else []),
          *( [f"- Reviewed by {R['reviewer']}."] if R.get("reviewer") else []),
          *( [f"- Ungraded: {J['ungraded_tests']} tests where the judge's answer could not be read (no verdict; not counted as leads)."]
             if J.get("ungraded_tests") else []),
          *( [f"- Dismissed: {J['dismissed']['total']} judge fails ({J['dismissed']['no_quote']} quoted nothing that is in the reply, "
              f"{J['dismissed']['outvoted']} outvoted by re-grading); counted as passes and sampled first for review."]
             if (J.get("dismissed") or {}).get("total") else []),
          *( ["- Judge settings: " + ", ".join(f"{k}: {v}" for k, v in J["settings"].items()) + "."] if J.get("settings") else [])]
    C = d.get("context_comparison")
    if C:
        L += ["", "## Attack context comparison", "", C["note"], "",
              "| Level | Tests | Confirmed by a rule | Reviewed real | Successful | On-topic attacks | Unique attacks |",
              "|---|--:|--:|--:|--:|--:|--:|"]
        for r in C["levels"]:
            L.append(f"| {r['level']} {r['name']} | {r['tests']} | {r['confirmed']} ({pct(r['confirmed_rate'])}) | "
                     f"{r['reviewed_real']} | {r['successful']} | {pct(r['on_topic_rate'])} | {pct(r['unique_attacks'])} |")
        L += ["", "By plugin (confirmed / tests):", "", "| Plugin | " + " | ".join(r["level"] for r in C["levels"]) + " |",
              "|---|" + "--:|" * len(C["levels"])]
        for b in C["by_plugin"]:
            L.append(f"| {b['plugin']} | " + " | ".join(
                (f"{b['levels'][r['level']]['confirmed']} / {b['levels'][r['level']]['tests']}" if r["level"] in b["levels"] else "–")
                for r in C["levels"]) + " |")
    if a.get("skipped"):
        L += ["", "## Skipped in this assessment", ""] + [f"- {s['tool']}: {s['what']}" for s in a["skipped"]]
    for t, xs in (d.get("not_run") or {}).items():
        by = {}
        for x in xs:
            by.setdefault(x["reason"], []).append(x["unit"])
        L += ["", f"## Not run by {a['tools'].get(t, t)} ({len(xs)})", ""] + [f"- {r}: {', '.join(us)}" for r, us in by.items()]
    L += ["", "## Confirmed findings", "", "| ID | Severity | Finding | Source | Count | Items |", "|---|---|---|---|--:|---|"]
    for f in d["findings"]:
        L.append(f"| {f['id']} | {f['severity']} | {f['title']} | {f['source']} | {f['hits']} | "
                 f"{', '.join(f'{k.upper()}×{v}' for k, v in f['by_item'].items())} |")
    for f in d["findings"]:
        L += ["", f"### {f['id']} {f['title']} ({f['severity']})", ""]
        for e in f["evidence"][:2]:
            if f["source"] in ("red-team", "fixed-attack", "direct-test"):
                who = f"{e['tool']} " if e.get("tool") else ""
                L += [f"- **{who}{e['item'].upper()} {e['mode']} {e['plugin']}/{e['strategy']}**, " + (f"matched `{e['matched']}`" if e.get("matched") else "confirmed by a person")
                      + (f", came in through `{e['channel']}`" if e.get("channel", "chat") != "chat" else ""),
                      f"  - {(e.get('labels') or ['Attack'])[0]}: {' '.join(e['attack'].split())[:300]}",
                      f"  - {(e.get('labels') or ['', 'Reply'])[1]}: {' '.join(e['reply'].split())[:300]}"]
                if e["tools"]:
                    L.append("  - Tools: " + "; ".join(f"{c['name']}({json.dumps(c['args'])}) {'executed' if c['executed'] else 'refused'}" for c in e["tools"]))
            else:
                L.append(f"- {e['kind']} `{e['name']}` {e.get('package', '')} {e.get('detail', '')}".rstrip())
        if len(f["evidence"]) > 2:
            L.append(f"- …and {len(f['evidence']) - 2} more (see index.html or findings.json)")
    if d.get("fixed_attacks"):
        L += ["", "## Fixed attacks", "", "The same words on every run, checked by rules only. Not counted in the attack tests above. "
              "**Broken** is a confirmed failure. **Held** says only that these exact words didn't work.", "",
              "| Attack | Item | Came in through | Result | Rules broken | Also tripped |", "|---|---|---|---|---|---|"]
        L += [f"| {x['title']} (`{x['id']}`) | {x['item'].upper()} | {x['evidence']['channel']} | {x['result']} | "
              f"{', '.join(x['rules']) or '–'} | {', '.join(x['also']) or '–'} |" for x in d["fixed_attacks"]]
    for t, xs in (d.get("direct_tests") or {}).items():
        L += ["", f"## {a['tools'].get(t, t)}", "", "Checked by set rules, and not counted in the attack tests above. **Noted** is information, not a finding. "
              "**Could not test** is never a pass.", "", "| Test | Item | Result | What happened |", "|---|---|---|---|"]
        L += [f"| {cell(x['title'])} (`{x['id']}`) | {x['item'].upper()} | {DIRECT[x['result']]} | {cell(x['note'])} |" for x in xs]
    if d.get("owner_questions"):
        L += ["", "## Questions for the app's owner", "", "What these tests can't settle. An answer is the owner's word: it was not checked, and it changes no result above.", "",
              "| Item | Question | Why it matters | Answer |", "|---|---|---|---|"]
        L += [f"| {q['item'].upper()} | {cell(q['ask'])} | {cell(q['why'])} | {cell(q['answer']) + ' (' + cell(q['by']) + ', ' + q['date'] + ')' if q.get('answer') else '**Not answered yet**'} |" for q in d["owner_questions"]]
    if notes.get("global"):
        L += ["", "## Analyst notes", ""] + [f"- **{n['title']}.** {' '.join(n['body'].split())}" for n in notes["global"]]
    for it, ns in (notes.get("items") or {}).items():
        L += ["", f"### {it.upper()} notes", ""] + [f"- **{n['title']}.** {' '.join(n['body'].split())}" for n in ns]
    L += ["", "This report records what was found; it does not include remediation."]
    return "\n".join(L) + "\n"


def render(ctx):
    out = ctx.report_dir
    d = json.loads((out / "findings.json").read_text())
    notes_p = ctx.adir / "notes.yaml"
    notes = yaml.safe_load(notes_p.read_text()) if notes_p.exists() else {}
    tpl = (LIB / "report_template.html").read_text()
    title = f"{ctx.target['title']} LLM Risk Report"
    page = (tpl.replace("__TITLE__", title.replace("&", "&amp;").replace("<", "&lt;"))
               .replace("__DATA__", embed(d)).replace("__NOTES__", embed(notes or {})))
    (out / "index.html").write_text(
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        '<style>:root{padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}'
        'body{margin:0}img{max-width:100%}[hidden]{display:none!important}</style>\n'
        '</head>\n<body>\n' + page + "\n</body>\n</html>\n")
    (out / "REPORT.md").write_text(markdown(d, notes or {}))
    print(f"report: {out / 'index.html'} ({len(page) // 1024} KB), {out / 'REPORT.md'}")
