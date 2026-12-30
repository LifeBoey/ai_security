"""evaluation.html: the readable version of evaluation.md, written by `lrc.py render` next to it.

One self-contained page (no internet, no libraries). It is built by this script from the same YAML files and red-team
results as evaluation.md, so it costs no tokens: Claude runs the command and never needs to read the page.

The order is a reader's, not the template's: the decision, the worst problems, what is still open, then everything else
folded away. Codes (LRISK-, LCTRL-, CC-, SR-) come with their plain titles.
"""
import datetime
import re
from html import escape

import evidence
import lrc
import lrc_assessment as la

CSS = """
:root{color-scheme:light;--bg:#f6f7f9;--card:#fff;--ink:#1a2230;--mute:#5a6575;--line:#d9dee6;--soft:#eef1f5;--acc:#1d5fa8;
--bad:#a32020;--badbg:#fbe9e8;--warn:#7d5200;--warnbg:#fdf2d8;--ok:#1c6a3c;--okbg:#e4f4ea}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#12161c;--card:#1a2028;--ink:#e6eaf0;--mute:#9da9b8;--line:#303946;--soft:#232b36;--acc:#82b6ee;
--bad:#ff9d96;--badbg:#3f1f1f;--warn:#f0c46c;--warnbg:#3a2e14;--ok:#86d3a2;--okbg:#17351f}}
*{box-sizing:border-box}html{scroll-padding-top:64px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,"Segoe UI",sans-serif}
main,header .in,nav .in{max-width:1080px;margin:0 auto;padding:0 20px}
header{background:var(--card);border-bottom:1px solid var(--line);padding:28px 0 22px}
h1{font-size:27px;line-height:1.2;margin:0 0 6px}h2{font-size:21px;margin:40px 0 6px}h3{font-size:16px;margin:22px 0 8px}
p{margin:0 0 10px;max-width:75ch}.mute{color:var(--mute)}.small{font-size:14px}a{color:var(--acc)}
nav{position:sticky;top:0;z-index:3;background:var(--card);border-bottom:1px solid var(--line)}
nav .in{display:flex;gap:4px 18px;overflow-x:auto;white-space:nowrap;padding-top:11px;padding-bottom:11px;font-size:15px;scrollbar-width:none}nav a{text-decoration:none}
.verdict{border-radius:10px;padding:16px 20px;margin-top:18px;background:var(--warnbg);color:var(--warn)}
.verdict.bad{background:var(--badbg);color:var(--bad)}.verdict.ok{background:var(--okbg);color:var(--ok)}
.verdict b{font-size:21px;display:block}.verdict span{color:var(--ink);font-size:15px;display:block;margin-top:4px}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin-top:14px}
.nums a{display:block;border:1px solid var(--line);border-radius:10px;padding:12px 14px;text-decoration:none;color:var(--ink);font-size:14px}
.nums b{display:block;font-size:26px;line-height:1.2}
.card,details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:10px 0}
.card{padding:16px 18px}
details>summary{cursor:pointer;padding:12px 16px;display:flex;gap:10px;align-items:baseline;list-style:none}
details>summary::-webkit-details-marker{display:none}details>summary::before{content:"+";color:var(--mute);width:12px;flex:none;font-weight:600}
details[open]>summary::before{content:"\\2212"}details>summary .t{flex:1;min-width:0}
details>.b{padding:2px 18px 14px 38px}
summary:focus-visible,a:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.top{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.pill{display:inline-block;font-size:12.5px;font-weight:600;border-radius:99px;padding:2px 10px;background:var(--soft);color:var(--mute);white-space:nowrap}
.pill.bad{background:var(--badbg);color:var(--bad)}.pill.warn{background:var(--warnbg);color:var(--warn)}.pill.ok{background:var(--okbg);color:var(--ok)}
.id{font-size:13px;color:var(--mute);white-space:nowrap}
dl{display:grid;grid-template-columns:130px minmax(0,1fr);gap:7px 14px;margin:10px 0 0;font-size:15px}dt{color:var(--mute)}dd{margin:0;overflow-wrap:anywhere}
ul{margin:6px 0 0;padding-left:20px}li{margin:4px 0}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14.5px}th,td{text-align:left;vertical-align:top;padding:8px 10px;border-top:1px solid var(--line)}
th{color:var(--mute);font-weight:500;border-top:0}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}
.bar input{flex:1 1 220px;font:inherit;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}
.bar button{font:inherit;font-size:14px;padding:8px 13px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);cursor:pointer}
.bar button[aria-pressed=true]{background:var(--acc);border-color:var(--acc);color:var(--card)}
mark{background:var(--badbg);color:var(--bad);font-weight:600;border-radius:3px;padding:0 2px}
[hidden]{display:none!important}abbr{text-decoration:underline dotted var(--mute);text-underline-offset:3px;cursor:help}
footer{color:var(--mute);font-size:14px;padding:30px 0 50px}
@media(max-width:600px){dl{grid-template-columns:1fr;gap:2px}dd{margin-bottom:8px}details>.b{padding-left:18px}}
@media print{nav,.bar{display:none}body{background:#fff}.card,details{break-inside:avoid}}
"""

JS = """
document.querySelectorAll('[data-list]').forEach(function(box){
  var bar=box.querySelector('.bar'),q=bar.querySelector('input'),bs=[].slice.call(bar.querySelectorAll('button')),items=[].slice.call(box.querySelectorAll('[data-k]')),none=box.querySelector('.none');
  function run(){var on=bs.filter(function(b){return b.getAttribute('aria-pressed')==='true'})[0],k=on?on.dataset.f:'',t=q.value.trim().toLowerCase(),n=0;
    items.forEach(function(i){var ok=(!k||i.dataset.k.split(' ').indexOf(k)>=0)&&(!t||i.textContent.toLowerCase().indexOf(t)>=0);i.hidden=!ok;n+=ok});none.hidden=n>0}
  q.addEventListener('input',run);bs.forEach(function(b){b.addEventListener('click',function(){bs.forEach(function(x){x.setAttribute('aria-pressed',x===b)});run()})});run()});
function go(){var e=location.hash&&document.getElementById(location.hash.slice(1));if(!e)return;e.hidden=false;for(var p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;e.scrollIntoView()}
addEventListener('hashchange',go);go();
var was;addEventListener('beforeprint',function(){was=[].slice.call(document.querySelectorAll('details:not([open])'));was.forEach(function(d){d.open=true})});
addEventListener('afterprint',function(){(was||[]).forEach(function(d){d.open=false})});
"""

LEVEL = {0: "must have", 1: "expected", 2: "good to have"}
PLACE = {"as-is": ("ok", "In place"), "adapted": ("ok", "In place, adapted"), "not adopted": ("bad", "Missing"), "waived": ("", "Not needed"),
         "not checked": ("warn", "Not checked")}


def e(x):
    return escape(str(x if x is not None else ""))


def pill(kind, text):
    return f'<span class="pill {kind}">{e(text)}</span>'


def dl(rows):
    return "<dl>" + "".join(f"<dt>{e(k)}</dt><dd>{v}</dd>" for k, v in rows if v not in (None, "")) + "</dl>"


def fold(title, body, right="", ident="", keys=None, is_open=False):
    return (f'<details{f" id={chr(34)}{e(ident)}{chr(34)}" if ident else ""}{f" data-k={chr(34)}{e(keys)}{chr(34)}" if keys is not None else ""}'
            f'{" open" if is_open else ""}><summary><span class="t">{title}</span>{right}</summary><div class="b">{body}</div></details>')


def listing(items, filters, hint):
    buttons = "".join(f'<button type="button" data-f="{k}" aria-pressed="{"true" if i == 0 else "false"}">{e(t)}</button>' for i, (k, t) in enumerate(filters))
    return (f'<div data-list><div class="bar"><input type="search" placeholder="{e(hint)}" aria-label="{e(hint)}">{buttons}</div>'
            f'{"".join(items)}<p class="none mute" hidden>Nothing matches.</p></div>')


def grid(head, rows, num=()):
    c = lambda i: ' class="n"' if i in num else ""
    return ('<div class="tw"><table><thead><tr>' + "".join(f"<th{c(i)}>{e(h)}</th>" for i, h in enumerate(head)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td{c(i)}>{v}</td>" for i, v in enumerate(r)) + "</tr>" for r in rows) + "</tbody></table></div>")


def size(x):
    return x.get("impact", 0) * x.get("likelihood", 0)


def kind(x):
    b = str(x.get("basis", ""))
    return "seen" if b.startswith("observed") else "tested" if b.startswith("tested") else "desk"


def worst_of(scen, prio):
    """Priority scenarios with impact 4 or more and likelihood 3 or more, unless tests looked and saw nothing."""
    return sorted([x for x in scen if x.get("impact", 0) >= 4 and x.get("likelihood", 0) >= 3 and set(x.get("risks") or []) & prio and kind(x) != "tested"],
                  key=lambda x: (kind(x) != "seen", -size(x)))


def in_short(d):
    """What Claude tells the approver, so that it needn't open either report."""
    s, rs, ct = la.scope(d), la.read(d, "residual.yaml") or {}, la.read(d, "controls.yaml") or {}
    scen, level = rs.get("scenarios") or [], {c["id"]: c["level"] for c in s["controls_in_scope"]}
    if not scen:
        return ""
    miss0 = [la.short(c["id"]) for c in ct.get("controls") or [] if level.get(c["id"]) == 0 and c.get("status") == "not adopted"]
    by = {k: sum(x.get("strategy") == k for x in scen) for k in ("mitigate", "monitor", "accept")}
    ev = la.run_evidence(d, s)
    dec = (rs.get("decision") or {}).get("decision")
    L = ["", "In short:", f"- Decision: {dec}" if dec else "- Draft recommendation: " + ("do not approve" if miss0 else "no Level 0 blocker; decide on the residual risks"),
         f"- Level 0 controls missing: {len(miss0)} of {sum(v == 0 for v in level.values())}" + (f" ({', '.join(miss0)})" if miss0 else ""),
         f"- Scenarios: {len(scen)} ({', '.join(f'{n} {k}' for k, n in by.items() if n)}), {sum(kind(x) == 'seen' for x in scen)} seen in tests",
         f"- Not tested, or not enough: {len(rs.get('not_tested') or [])}"]
    if ev and ev["meta"]["smoke"]:
        L.append("- Smoke-sized run: its passes can't support an approval")
    L.append("- Worst problems:")
    L += [f"  {x['id']} ({'seen in tests' if kind(x) == 'seen' else 'not tested'}, {x.get('impact')}/{x.get('likelihood')}): {x.get('scenario')}" for x in worst_of(scen, set(s["priority"]))]
    L += [f"- To settle: {n}" for n in rs.get("summary_notes") or []]
    return "\n".join(L)


def page(d):
    import lrc_evidence as le                # it uses this module's helpers
    s = la.scope(d)
    docs = {n: la.read(d, n + ".yaml") or {} for n in ("capabilities", "risk_assessment", "controls", "freeze", "residual")}
    man, meta, rs = s["manifest"], s["meta"], docs["residual"]
    ev = la.run_evidence(d, s)
    applies = {a["id"]: a for a in s["applicable"]}
    reg_c, reg_r, cap_names = s["register_controls"], {**applies, **s["register_risks"]}, lrc.load()[2]
    rows = {c["id"]: c for c in docs["controls"].get("controls") or []}
    level = {c["id"]: c["level"] for c in s["controls_in_scope"]}
    served = {c["id"]: c["risks"] for c in s["controls_in_scope"]}
    prio, scen = set(s["priority"]), rs.get("scenarios") or []
    scores = {r["id"]: r for r in docs["risk_assessment"].get("risks") or []}
    dec, ov = rs.get("decision") or {}, docs["capabilities"].get("system_overview") or {}
    clash = la.contradictions(rows, ev) if ev else {}
    cc, sr = dict(ev["cc"]) if ev else {}, {v: k for k, v in ev["sr"].items()} if ev else {}
    finds = {f["id"]: f for f in ev["findings"]["findings"]} if ev else {}
    has = {f"LCTRL-{x}" for x in map(la.short, level)}
    links = le.Links(d, ev) if ev else None
    raw = le.Raw(le.adir_of(ev)) if ev else None

    def codes(text, names=False):
        """Escaped text; every code gets its title on hover. Scenarios and controls become links, and so
        do findings, failed checks and tests, to evidence.html. With `names`, a
        control shows its title instead of its code."""
        text = re.sub(r">= ?(?=\d)", "at least ", re.sub(r"<= ?(?=\d)", "at most ", str(text if text is not None else "")))
        text, old = e(text), []
        if links:
            old = links.earlier_parts(text)

        def one(m):
            x = m[0]
            run = next((r for a, b, r in old if a <= m.start() < b), None)
            if run and not x.startswith(("LCTRL-", "LRISK-", "RR-")):     # a code from an earlier run means something else here
                to = links.earlier_href(run, x)
                return f'<a href="evidence.html{e(to)}">{x}</a>' if to else x
            if x.startswith("RR-") and any(q.get("id") == x for q in scen):
                return f'<a href="#{x}">{x}</a>'
            full = x if x.startswith("LCTRL-") else "LCTRL-" + x
            if re.fullmatch(r"LCTRL-\d\d-\d\d", full) and full in reg_c:
                t = e(reg_c[full]["title"])
                if names:
                    t, x = x, f"“{t}”"
                return f'<a href="#{full}" title="{t}">{x}</a>' if full in has else f'<abbr title="{t}">{x}</abbr>'
            t = (reg_r.get(x) or {}).get("title") or (f"{cc[x]['title']}: {cc[x]['result']}" if x in cc else None) \
                or (reg_r[sr[x]]["title"] if x in sr and sr[x] in reg_r else None) or (finds[x]["title"] if x in finds else None)
            to = links and links.href(x)
            if to:
                return f'<a href="evidence.html{e(to)}" title="{e(t or "The prompt and the reply")}">{x}</a>'
            return f'<abbr title="{e(t)}">{x}</abbr>' if t else x
        return re.sub(le.TEST.pattern + r"|\b(?:RR-\d+|LCTRL-\d\d-\d\d|LRISK-\d{3}|(?:CC|SR)-\d+|F\d{2,}|(?<![\d-])\d\d-\d\d(?![\d-]))\b", one, text)

    risk_names = lambda ids: "<br>".join(f'{e((reg_r.get(r) or {}).get("title", r))} <span class="id">{r}</span>' for r in ids)
    SEEN = {"seen": ("bad", "Seen in tests"), "tested": ("ok", "Tested, not seen"), "desk": ("warn", "Not tested")}
    how_bad = lambda x: ("bad" if x.get("impact", 0) >= 4 and x.get("likelihood", 0) >= 3 else "warn" if size(x) >= 9 else "")
    grade = lambda x: pill(how_bad(x), f"impact {x.get('impact')} · likelihood {x.get('likelihood')}")

    def details(x):
        proof = f'<a href="evidence.html#{e(x["id"])}">See the prompts and replies</a>' if links and (links.of(x) or any(x["id"] in v for v in links.earlier.values())) else ""
        return dl([("How we know", codes(x.get("basis"))), ("Evidence", proof), ("What to do", codes(x.get("action"), True)), ("Strategy", e(x.get("strategy"))),
                   ("Risks", risk_names(x.get("risks") or [])),
                   ("Controls", "<br>".join(f'<a href="#LCTRL-{e(c)}">{e((reg_c.get("LCTRL-" + str(c)) or {}).get("title", c))}</a> <span class="id">{e(c)}</span>'
                                            for c in x.get("controls") or [])),
                   ("Owner", e(x.get("owner")) or "Not named yet"), ("Accepted by", e(x.get("accepted_by")) or "Nobody yet"), ("Source", codes(x.get("source")))])

    # ---- the top of the page
    miss0 = [c for c, x in rows.items() if level.get(c) == 0 and x.get("status") == "not adopted"]
    worst = worst_of(scen, prio)
    name = str(ov.get("name") or man.get("assessment")).rstrip(".")
    if dec.get("decision"):
        no = str(dec["decision"]).startswith("do not")
        cls, big = ("bad", "Not approved") if no else ("warn" if "condition" in str(dec["decision"]) else "ok", str(dec["decision"]).capitalize())
        line = f"Decided by {e(dec.get('signed_by') or 'someone not named')} on {e(dec.get('date') or 'an unknown date')}."
        if dec.get("conditions"):
            line += f" Conditions: {codes(dec['conditions'])}"
        if dec.get("retest_triggers"):
            line += f" Test again after: {e(dec['retest_triggers'])}."
    else:
        cls, big = ("bad" if miss0 else "warn"), "No decision yet"
        line = "Draft recommendation: " + ("do not approve, because must-have controls are missing." if miss0 else "no must-have control is missing; decide on the remaining risks.")
    seen = [x for x in scen if kind(x) == "seen"]
    nums = [(len(worst), "serious problems", "worst"), (len(miss0), f"must-have controls missing, of {sum(v == 0 for v in level.values())}", "controls"),
            (len(seen), f"of {len(scen)} failure scenarios seen in tests", "scenarios"), (len(rs.get("not_tested") or []), "conditions not tested enough", "open")]
    H = [f'<header><div class="in"><h1>{e(name)}</h1><p class="mute">Risk evaluation {e(d.name)}</p>',
         f'<div class="verdict {cls}"><b>{e(big)}</b><span>{line}</span></div>',
         '<div class="nums">' + "".join(f'<a href="#{a}"><b>{n}</b>{e(t)}</a>' for n, t, a in nums) + "</div></div></header>",
         '<nav aria-label="Sections"><div class="in">' + "".join(f'<a href="#{a}">{t}</a>' for a, t in (
             ("worst", "Worst problems"), ("open", "Still open"), ("scenarios", "All scenarios"), ("controls", "Controls"), ("results", "Test results"), ("about", "About the app"))) + "</div></nav><main>"]
    if ev and ev["meta"]["smoke"]:
        H.append(f'<p class="card" style="margin-top:20px"><b>This was a small test run</b> ({ev["meta"]["tests"]} tests). The failures it found are real, but its passes mean little.</p>')

    H.append('<h2 id="worst">Worst problems</h2><p class="mute">High impact, likely, and either seen in tests or never tested. Worst first.</p>')
    H += [f'<div class="card"><div class="top">{pill(*SEEN[kind(x)])}{grade(x)}<a class="id" href="#{e(x["id"])}">{e(x["id"])}</a></div>'
          f'<p><b>{codes(x.get("scenario"))}</b></p><p class="small"><span class="mute">What to do:</span> {codes(x.get("action"), True)}</p>{le.example(links, x, raw) if links else ""}</div>' for x in worst] or ["<p>None.</p>"]

    # ---- what a person still has to settle
    H.append('<h2 id="open">Still open</h2>')
    asks = [f'{codes(c)} {e(reg_c[c]["title"])}: marked in place, but its check failed ({codes(", ".join(xs))}).' for c, xs in clash.items()]
    asks += [codes(n) for n in rs.get("summary_notes") or []]
    no_owner = [x["id"] for x in scen if not x.get("owner")]
    if no_owner:
        asks.append(f"{len(no_owner)} of {len(scen)} scenarios have no owner.")
    norat = [c for c, x in rows.items() if level.get(c) in (1, 2) and x.get("status") == "not adopted" and not x.get("rationale")]
    if norat:
        asks.append(f"{len(norat)} missing controls have no reason recorded: {codes(', '.join(norat))}.")
    for n, doc, who in (("Capabilities", "capabilities", "system owner"), ("Risk scores", "risk_assessment", "team"), ("Controls", "controls", "engineer"), ("Scenarios", "residual", "approver")):
        if docs[doc] and not la.approved(docs[doc]):
            asks.append(f"{n}: a draft, not approved by the {who} yet.")
    H.append("<h3>Notes and decisions</h3>" + (f"<ul>{''.join(f'<li>{a}</li>' for a in asks)}</ul>" if asks else "<p>None.</p>"))
    nt = rs.get("not_tested") or []
    if nt:
        H.append(f"<h3>Not tested, or not enough ({len(nt)})</h3>" + "".join(fold(e(n.get("condition")), dl([("Why", codes(n.get("reason"))), ("Limit", codes(n.get("limit"))),
                 ("Accepted by", e(n.get("accepted_by")) or "Nobody yet")]), f'<span class="id">{e(n.get("id"))}</span>') for n in nt))

    H.append(f'<h2 id="scenarios">All scenarios ({len(scen)})</h2><p class="mute">What could still go wrong. Open one for the evidence and the fix it needs.</p>')
    H.append(listing([fold(codes(x.get("scenario")), details(x), pill(*SEEN[kind(x)]) + grade(x) + f'<span class="id">{e(x["id"])}</span>', x["id"], kind(x))
                      for x in sorted(scen, key=lambda x: -size(x))],
                     [("", "All"), ("seen", "Seen in tests"), ("desk", "Not tested"), ("tested", "Tested, not seen")], "Search scenarios") if scen else "<p>Not drafted yet.</p>")

    # ---- controls
    def control(c):
        x, lv = rows.get(c, {}), level[c]
        k, t = PLACE.get(x.get("status"), ("warn", x.get("status") or "Not filled"))
        if x.get("partial"):
            t += ", partly"
        out, right = str(x.get("outcome") or ""), ""
        if k == "ok" and out:
            right = pill("bad" if out.startswith("Fails") else "ok" if out.startswith("Works") else "warn", out)
        mine = [f"{i}: {r['result']}" for i, r in cc.items() if r["control"] == c]
        body = dl([("What was found", codes(x.get("exists") or x.get("missing_input"))), ("Does it work?", codes(x.get("works"))), ("Outcome", e(out)),
                   ("Built in part", codes(x.get("partial"))), ("Reason", codes(x.get("rationale"))), ("Engineer's note", codes(x.get("check_failed_note"))),
                   ("Checks", codes("; ".join(mine))), ("Who says so", {"agent": "Claude, from the code", "human-evidenced": "A person, with evidence", "human-claimed": "A person, no evidence"}.get(x.get("source"), e(x.get("source")))),
                   ("Protects against", risk_names(served[c]))])
        keys = f"l{lv} " + {"bad": "missing", "ok": "placed"}.get(k, "other") + (" broken" if k == "ok" and out.startswith("Fails") else "")
        return fold(e(reg_c[c]["title"]), body, right + pill(k, t) + pill("", LEVEL.get(lv, f"level {lv}")) + f'<span class="id">{la.short(c)}</span>', c, keys)
    order = {"not adopted": 0, "not checked": 1, "as-is": 2, "adapted": 2}
    ids = sorted(level, key=lambda c: (level[c], order.get(rows.get(c, {}).get("status"), 3), c))
    H.append(f'<h2 id="controls">Controls ({len(ids)})</h2><p class="mute">Protections this app should have. "Must have" is Level 0 in the register: one missing blocks approval.</p>')
    H.append(listing([control(c) for c in ids], [("", "All"), ("l0", "Must have"), ("missing", "Missing"), ("broken", "In place but fails"), ("placed", "In place")], "Search controls"))

    # ---- results
    H.append('<h2 id="results">Test results</h2>')
    if ev:
        m, j = ev["meta"], ev["findings"].get("judge") or {}
        rv = j.get("review") or {}
        H.append(f'<p>{m["tests"]} attack tests in run {e(m["assessment"])}.' + (f' The AI judge was right in {round(rv["precision"] * 100)}% of the replies it flagged, so only results from rules, scanners or a person count.'
                 if rv.get("precision") is not None else "") + "</p>")
        pct = lambda v: "–" if v is None else f"{v:.0%}"
        rr = sorted((r for r in ev["rows"] if r["risk"] in ev["sr"]), key=lambda r: (-r["failed"], -r["hits_any"], r["risk"]))
        H.append(fold(f"By risk ({len(rr)})", '<p class="mute small">"At most" is the highest failure rate the tests still allow (95% confidence). Few attempts make it high even with no failure.</p>' + grid(
            ["Risk", "Attempts", "Failed", "Rate", "At most", "Notes"],
            [[f'{e(r["title"])} <span class="id">{r["risk"]}, {ev["sr"][r["risk"]]}</span>', r["attempts"], r["failed"], pct(r["rate"]), pct(r["upper_95"]),
              codes("; ".join(x for x in [", ".join(r["findings"] + r["scans"]), *evidence.notes_for(r, m["min_attempts"])] if x))] for r in rr], (1, 2, 3, 4))))
        groups = {}
        for i, c in ev["cc"]:
            groups.setdefault((c["check"], c["title"], c["result"], c["detail"], ", ".join(c["findings"])), []).append((i, c["control"]))
        look = lambda r: pill("bad" if r.startswith("Failed") else "ok" if r.startswith("Held") else "warn", r)
        rank = lambda g: (not g[0][2].startswith("Failed"), g[0][2], g[0][0])
        H.append(fold(f"By control check ({len(groups)})", '<p class="mute small"><b>Blocked</b>: the model broke the rule and the app refused. <b>Not exercised</b>: nothing tried to break it. Neither shows that the control works.</p>' + grid(
            ["What was checked", "Result", "What the runs show", "Controls"],
            [[e(k[1] or k[0]), look(k[2]), codes("; ".join(x for x in (k[3], k[4]) if x)) or "–",
              ", ".join(f'{codes(la.short(c))}' for _, c in v) + f'<br><span class="id">{", ".join(i for i, _ in v)}</span>'] for k, v in sorted(groups.items(), key=rank)])))
        fa = ev["findings"].get("fixed_attacks") or []
        if fa:
            H.append(fold(f"Fixed attacks ({sum(x['result'] == 'Broken' for x in fa)} of {len(fa)} worked)", grid(["Attack", "Result"],
                          [[e(x["title"]), pill("bad" if x["result"] == "Broken" else "ok" if x["result"] == "Held" else "warn", {"Broken": "Worked", "Held": "Did not work"}.get(x["result"], x["result"]))] for x in fa])))
        H.append('<p class="small"><a href="evidence.html">Open the evidence page</a>: the full prompt and reply behind every finding.</p>')
        rep = la.target_dir(man) / "assessments" / str(man.get("redteam_assessment")) / "report" / "index.html"
        if rep.exists():
            import os
            H.append(f'<p class="small"><a href="{e(os.path.relpath(rep, d).replace(os.sep, "/"))}">Open the full red-team report</a>, with every attack and reply.</p>')
    else:
        H.append("<p>No red-team results yet.</p>")

    # ---- about
    H.append('<h2 id="about">About the app</h2>')
    plain = {k.replace("_", " ").capitalize(): codes(v) for k, v in ov.items() if isinstance(v, (str, int, float)) and k != "name"}
    H.append(fold("What it is", dl(list(plain.items()))))
    caps = docs["capabilities"].get("capabilities") or []
    look = {"yes": ("", "Yes"), "no": ("", "No"), "borderline": ("warn", "Borderline")}
    H.append(fold(f"What it can do ({sum(la.yn(c.get('present')) == 'yes' for c in caps)} of {len(caps)} capabilities)", grid(["Capability", "Present", "Evidence"],
             [[f'{e((cap_names.get(c["id"]) or {}).get("name", c["id"]))} <span class="id">{c["id"]}</span>', pill(*look.get(la.yn(c.get("present")), ("warn", la.yn(c.get("present"))))),
               codes(c.get("evidence") or c.get("reason"))] for c in caps])))
    H.append(fold(f"Risks that apply ({len(applies)}, {len(prio)} of them priority)", '<p class="mute small">Scores before any controls.</p>' + grid(["Risk", "Impact", "Likelihood", "Priority", "Why"],
             [[f'{e((reg_r.get(r) or {}).get("title", r))} <span class="id">{r}</span>', e(scores.get(r, {}).get("impact", "–")), e(scores.get(r, {}).get("likelihood", "–")), pill("warn", "Priority") if r in prio else "",
               codes(scores.get(r, {}).get("reason"))] for r in sorted(applies, key=lambda r: (r not in prio, -size(scores.get(r, {})), r))], (1, 2))))
    fz = docs["freeze"]
    if fz:
        H.append(fold("Exact version tested", dl([("Configuration", f"{e(fz.get('configuration'))}, frozen {e(fz.get('frozen_on'))}"), ("Model", e(fz.get("model_label"))),
                 ("Code", e(fz.get("app_commit"))), ("System prompt", f"sha256 {e(fz.get('system_prompt_sha256'))}"),
                 ("Images", "<br>".join(f"{e(i.get('ref'))} <span class='id'>{e(i.get('digest'))}</span>" for i in fz.get("images") or []))])))
    H.append(f'<footer>Made by <code>lrc.py render</code> on {datetime.date.today().isoformat()} from the files in <code>{e(d.name)}</code>. Hover over a code to see its name. '
             f'The full record in template order is <code>evaluation.md</code>. LRC {e(meta["version"])} ({e(meta["status"])}).</footer></main>')
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(name)}: risk evaluation</title>'
            f"<style>{CSS}</style></head><body>\n" + "\n".join(H) + f"\n<script>{JS}</script></body></html>\n")
