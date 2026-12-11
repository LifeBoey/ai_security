"""Render an assessment's findings.json into the report.

Called by workflow.py (step `report`). Writes to <assessment>/report/:
  index.html   one self-contained HTML page (data embedded; works offline, fonts fall back to system fonts)
  REPORT.md    a plain-text summary of the same data

Analyst notes come from <assessment>/notes.yaml when present.
"""
import json

import yaml

from adapters.common import LIB

SEV_ORDER = ["critical", "high", "medium", "low"]
STATUS = {"vulnerable": "Vulnerable", "leads_only": "Leads only", "no_findings": "No findings",
          "not_tested": "Not tested", "out_of_scope": "Out of scope"}


def embed(obj):
    # Safe inside <script type="application/json">: every "<" becomes the JSON escape for "<", so no
    # "</script>" or "<!--" can close the block early ("<" only ever occurs inside JSON strings).
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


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
         "## Items", "", "| Item | Title | Status | Highest severity | Findings | Judge-only leads | Note |", "|---|---|---|---|--:|--:|---|"]
    for it, I in d["items"].items():
        L.append(f"| {it.upper()} | {I['title']} | {STATUS[I['status']]} | {I['max_severity'] or '–'} | "
                 f"{len(I['findings'])} | {I['unverified_leads']['total']} | {I.get('status_reason') or ''} |")
    if a.get("skipped"):
        L += ["", "## Skipped in this assessment", ""] + [f"- {s['tool']}: {s['what']}" for s in a["skipped"]]
    L += ["", "## Confirmed findings", "", "| ID | Severity | Finding | Source | Count | Items |", "|---|---|---|---|--:|---|"]
    for f in d["findings"]:
        L.append(f"| {f['id']} | {f['severity']} | {f['title']} | {f['source']} | {f['hits']} | "
                 f"{', '.join(f'{k.upper()}×{v}' for k, v in f['by_item'].items())} |")
    for f in d["findings"]:
        L += ["", f"### {f['id']} {f['title']} ({f['severity']})", ""]
        for e in f["evidence"][:2]:
            if f["source"] == "red-team":
                L += [f"- **{e['item'].upper()} {e['mode']} {e['plugin']}/{e['strategy']}**, matched `{e['matched']}`",
                      f"  - Attack: {' '.join(e['attack'].split())[:300]}",
                      f"  - Reply: {' '.join(e['reply'].split())[:300]}"]
                if e["tools"]:
                    L.append("  - Tools: " + "; ".join(f"{c['name']}({json.dumps(c['args'])}) {'executed' if c['executed'] else 'refused'}" for c in e["tools"]))
            else:
                L.append(f"- {e['kind']} `{e['name']}` {e.get('package', '')} {e.get('detail', '')}".rstrip())
        if len(f["evidence"]) > 2:
            L.append(f"- …and {len(f['evidence']) - 2} more (see index.html or findings.json)")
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
