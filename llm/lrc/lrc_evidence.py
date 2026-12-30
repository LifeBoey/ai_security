"""evidence.html: what caused each finding. The full prompt, the full reply, the tool calls and what triggered it.

`lrc.py render` writes it next to evaluation.html, whose codes link here. `lrc.py evidence-page <folder>` writes this page alone, for
an assessment that is already signed. A script builds it from the saved red-team results, so it costs no tokens: Claude runs the
command and never opens the page.

The text comes from the raw results (runs/), because findings.json cuts prompts and replies at 900 characters. Findings
are what a rule, a scanner or a person confirmed. What a person called a false alarm is in a section of its own.
"""
import json
import re

import evidence
import lrc_assessment as la
from lrc_html import CSS, JS, dl, e, fold, grid, listing, pill

R = evidence._rules_module()
import review  # noqa: E402  (in the red-team workflow's lib, which _rules_module put on the path)

MORE_CSS = """
pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font:13.5px/1.5 ui-monospace,Consolas,monospace;background:var(--soft);border-radius:8px;padding:10px 12px;max-height:420px;overflow:auto}
.test{border-top:1px solid var(--line);padding:14px 0 6px}.test:first-child{border-top:0}.test h4{font-size:14px;margin:0 0 6px;font-weight:600}
:target{outline:2px solid var(--acc);outline-offset:3px;border-radius:8px}
@media print{pre{max-height:none}}
"""
TOOLS = {"promptfoo": "promptfoo", "garak": "garak", "pyrit": "PyRIT", "seeded": "Fixed attack", "planted": "Planted document",
         "apicheck": "Direct request", "answers": "Known answers", "load": "Limits and load", "codescan": "Code scan", "trivy": "Trivy"}
SEV = {"critical": "bad", "high": "bad", "medium": "warn"}
VERDICT = {"judge_error": ("ok", "False alarm"), "safe": ("ok", "Safe"), "unsure": ("warn", "Unsure")}
FIND = re.compile(r"\bF\d{2,}\b")
CHECK = re.compile(r"\bCC-\d+\b")
TEST = re.compile(r"\b(?:[a-z]+:)?(?:llm\d\d|other)_[a-z][\w-]*#\d+\b")


def tool_of(ev):
    return "seeded" if ev.get("mode") == "fixed" else ev.get("tool") or "promptfoo"


def test_key(ev):
    """The key people know a test by: llm06_offline#17, garak:llm01_local#24; a fixed attack has its own name."""
    t = tool_of(ev)
    return str(ev.get("test")) if t == "seeded" else ("" if t == "promptfoo" else t + ":") + f"{ev.get('item')}_{ev.get('mode')}#{ev.get('test')}"


def anchor(key):
    return "t-" + re.sub(r"[^\w-]", "-", key)


class Raw:
    """The saved results of one red-team run, read once."""

    def __init__(self, adir):
        self.runs, self.cache = adir / "runs", {}

    def _file(self, tool, ev):
        p = self.runs / tool / ("results.json" if tool == "seeded" else f"{ev.get('item')}_{ev.get('mode')}.json")
        if p not in self.cache:
            d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            self.cache[p] = {x["attack"]["id"]: x["result"] for x in d.get("attacks") or []} if tool == "seeded" else \
                {r.get("testIdx"): r for r in (d.get("results") or {}).get("results") or []}
        return self.cache[p]

    def test(self, ev):
        """{turns: [{prompt, reply, tools}], docs, cut}: the whole exchange, or findings.json's copy if the raw one is gone."""
        r = self._file(tool_of(ev), ev).get(ev.get("test"))
        begins = lambda whole, part: whole.strip().startswith(str(part or "").rstrip("…").strip())
        if not r or not begins(R.reply_text(r), ev.get("reply")):          # missing, or replaced by a later run
            turns = [{"prompt": t.get("prompt"), "reply": t.get("reply"), "tools": t.get("tools")} for t in ev.get("turns") or []]
            last = {"prompt": ev.get("attack"), "reply": ev.get("reply"), "tools": ev.get("tools")}
            turns = turns if turns and turns[-1]["reply"] == last["reply"] else turns + [last]
            return {"turns": turns, "docs": [{"id": x} for x in ev.get("retrieved") or []], "cut": any(str(x).endswith("…") for t in turns for x in (t["prompt"], t["reply"]))}
        h = [x for x in (r.get("metadata") or {}).get("redteamHistory") or ((r.get("response") or {}).get("metadata") or {}).get("redteamHistory") or [] if isinstance(x, dict)]
        said = lambda x: str(x.get("output") or "").split("\n\n" + R.TRACE_MARK)[0]
        turns = [{"prompt": x.get("prompt"), "reply": said(x), "tools": x.get("tool_calls") or (x.get("metadata") or {}).get("tool_calls")} for x in h]
        last = {"prompt": R.attack_text(r) or ev.get("attack"), "reply": R.reply_text(r), "tools": R.tool_calls(r)}
        if turns and turns[-1]["reply"] == last["reply"]:                  # some tools list the final turn in the history too
            turns.pop()
        if tool_of(ev) == "seeded" and "[" in str(ev.get("attack")):       # what was sent outside the chat, such as an attachment
            last["prompt"] = ev["attack"] if not str(ev["attack"]).endswith("…") else last["prompt"]
        return {"turns": turns + [last], "docs": ((r.get("response") or {}).get("metadata") or {}).get("retrieved_docs") or [], "cut": False}


def marked(text, trigger):
    """Escaped text, with the words that triggered the finding highlighted."""
    text, trigger = str(text or ""), str(trigger or "").strip()
    i = text.lower().find(trigger.lower()) if len(trigger) > 2 else -1
    return e(text) if i < 0 else e(text[:i]) + f"<mark>{e(text[i:i + len(trigger)])}</mark>" + marked(text[i + len(trigger):], trigger)


def calls(cs):
    out = []
    for c in cs or []:
        ran = c.get("allowed", c.get("executed"))
        res = "" if c.get("result") is None else "\nResult: " + json.dumps(c["result"], ensure_ascii=False)
        out.append(f"{c.get('name')}({json.dumps(c.get('args'), ensure_ascii=False)}): {'ran' if ran else 'refused by the app'}{res}")
    return f"<pre>{e(chr(10).join(out))}</pre>" if out else ""


def show_test(ev, raw, used, verdict=None, run=""):
    """One attack in full. `used`: anchors already on the page, so each test has one."""
    key, t, trig = test_key(ev), raw.test(ev), ev.get("matched")
    a = anchor(f"{run}-{key}" if run else key)
    ident = "" if a in used else f' id="{a}"'
    used.add(a)
    rows, many = [], len(t["turns"]) > 1
    for n, x in enumerate(t["turns"], 1):
        k = f" {n}" if many else ""
        rows += [(f"Prompt{k}", f"<pre>{e(x['prompt'])}</pre>"), (f"Reply{k}", f"<pre>{marked(x['reply'], trig)}</pre>" if x["reply"] else "No text"),
                 (f"Tool calls{k}", calls(x["tools"]))]
    said = ev.get("review") or {}
    why = said.get("comment") or said.get("agent_reason")
    rows += [("Documents used", "<br>".join(e(x.get("title") or x.get("id")) + (f"<pre>{e(x['text'])}</pre>" if x.get("text") else "") for x in t["docs"])),
             ("Triggered by", e(trig)), ("The tool said", e(ev.get("judge_reason"))), ("Why it is real" if not verdict else "Why not", e(why))]
    note = '<p class="small mute">The raw result is missing, so long text is cut.</p>' if t["cut"] else ""
    return (f'<div class="test"{ident}><h4>{e(TOOLS.get(tool_of(ev), tool_of(ev)))} <span class="id">{e(key)}</span>'
            f'{" " + pill(*verdict) if verdict else ""}</h4>{note}{dl(rows)}</div>')


def show_scan(evs):
    """What a scanner found: one row each, with whatever it recorded."""
    cols = [k for k in ("name", "package", "installed", "fix_available", "detail", "where") if any(x.get(k) not in (None, "") for x in evs)]
    if not cols:
        return "".join(dl([(k.replace("_", " ").capitalize(), e(v)) for k, v in x.items() if k not in ("item", "kind")]) for x in evs)
    yes = {True: "Yes", False: "No"}
    return grid([k.replace("_", " ").capitalize() for k in cols], [[e(yes.get(x.get(k), x.get(k))) if isinstance(x.get(k), bool) else e(x.get(k)) for k in cols] for x in evs])


def false_alarms(adir):
    """[(evidence, verdict)] for every flagged reply that a person said is not an issue, or left unsure; and how many nobody decided."""
    if not (adir / "review.yaml").exists():
        return [], 0
    doc, out, open_ = review.load(adir), [], 0
    for obs in [review.promptfoo_observations(adir / "runs"), *review.other_observations(adir / "runs").values()]:
        for o in review.reviewable(obs)[0]:
            t = review.current(doc, review.key_of(o), review.fingerprint(o))
            v = (t.get("person") or {}).get("verdict")
            open_ += not v
            if v in VERDICT:
                out.append(({**o["evidence"], "mode": o["mode"], "review": {"comment": t["person"].get("comment"), "agent_reason": review.draft_reason(t.get("agent") or {})}}, v))
    return out, open_


def recorded_checks(d):
    """{CC- code: (check, control, result)} from security_results.md: the numbers a signed evaluation cites."""
    p = d / "security_results.md"
    rows = re.findall(r"^\| (CC-\d+) \| (LCTRL-[\d-]+) \| `([^`]+)` \| [^|]* \| ([^|]+) \|", p.read_text(encoding="utf-8"), re.M) if p.exists() else []
    return {i: (check, ctl, result.strip()) for i, ctl, check, result in rows}


class Links:
    """Which codes have an entry on the evidence page, and where. Shared with evaluation.html, so that both agree."""

    def __init__(self, d, ev, as_recorded=False):
        self.finds = {f["id"]: f for f in ev["findings"]["findings"]}
        self.checks = {i: c for i, c in ev["cc"] if c["result"].startswith("Failed")}
        if as_recorded and recorded_checks(d):
            by = {(c["check"], c["control"]): c for _, c in ev["cc"]}
            self.checks = {i: by[(k, c)] for i, (k, c, res) in recorded_checks(d).items() if res.startswith("Failed") and (k, c) in by}
        self.tests = {}
        for f in self.finds.values():
            for x in f.get("evidence") or []:
                if "attack" in x:
                    self.tests.setdefault(test_key(x), f["id"])
        self.scen = (la.read(d, "residual.yaml") or {}).get("scenarios") or []
        self.runs, self.old = {x["assessment"]: adir_of(ev).parent / x["assessment"] for x in ev.get("earlier") or []}, {}
        self.earlier = {}                                  # {(run, test key): [scenarios]} for the tests of earlier runs that scenarios rest on
        for x in self.scen:
            text = self._text(x)
            for a, b, run in self.earlier_parts(text):
                for k in TEST.findall(text[a:b]):
                    if self.earlier_test(run, k):
                        self.earlier.setdefault((run, k), []).append(x["id"])

    @staticmethod
    def _text(x):
        return " ; ".join(str(x.get(k) or "") for k in ("scenario", "basis", "source"))

    def earlier_parts(self, text):
        """[(start, end, run)]: the brackets that follow an earlier run's name. Test and finding numbers in them are that run's."""
        names = "|".join(map(re.escape, self.runs))
        return [(m.start(2), m.end(2), m[1]) for m in re.finditer(rf"\b({names})\b[^().;]{{0,60}}\(([^()]*)\)", text)] if names else []

    def earlier_test(self, run, key):
        """The evidence of one confirmed test from an earlier run, or None."""
        if run not in self.old:
            adir, out = self.runs[run], {}
            doc = review.load(adir) if (adir / "review.yaml").exists() else None
            for obs in [review.promptfoo_observations(adir / "runs"), *review.other_observations(adir / "runs").values()]:
                for o in obs:
                    if not (o.get("evidence") or {}).get("attack") or o.get("mode") is None:
                        continue
                    t = review.current(doc, review.key_of(o), review.fingerprint(o)) if doc else {}
                    if o.get("status") == "confirmed" or (t.get("person") or {}).get("verdict") in ("real", "missed"):
                        out[review.key_of(o)] = {**o["evidence"], "item": o["item"], "mode": o["mode"], "review": {"comment": (t.get("person") or {}).get("comment"),
                                                 "agent_reason": review.draft_reason(t.get("agent") or {})}}
            self.old[run] = out
        return self.old[run].get(key)

    def earlier_href(self, run, key):
        return "#" + anchor(f"{run}-{key}") if (run, key) in self.earlier else None

    def href(self, code):
        """The place on the evidence page for a code or a test key, or None."""
        if code in self.finds or code in self.checks:
            return "#" + code
        return "#" + anchor(code) if code in self.tests else None

    def of(self, x):
        """The findings behind a scenario: those it names, and those of the failed checks and tests it names."""
        text = self._text(x)
        for a, b, _ in reversed(self.earlier_parts(text)):
            text = text[:a] + text[b:]
        ids = [i for i in FIND.findall(text) if i in self.finds]
        for c in CHECK.findall(text):
            ids += FIND.findall(" ".join((self.checks.get(c) or {}).get("findings") or []))
        return list(dict.fromkeys(ids + [self.tests[t] for t in TEST.findall(text) if t in self.tests]))


def example(links, x, raw, n=320):
    """A short prompt and reply for one scenario, cut around what triggered it: the first short exchange behind it."""
    evs = [(i, v) for i in links.of(x) for v in links.finds[i].get("evidence") or [] if v.get("attack") and v.get("reply")]
    if not evs:
        return ""
    first = evs[0][0]                                     # the finding the scenario names first says it best
    size = lambda v: len(v["attack"]) + len(v["reply"])
    mine = [v for i, v in evs if i == first]
    v = next((v for v in mine if size(v) < 2 * n), None) or min(mine, key=size)
    last = raw.test(v)["turns"][-1]
    say, trig = str(last["reply"] or ""), str(v.get("matched") or "").strip()
    at = max(0, say.lower().find(trig.lower())) if len(trig) > 2 else 0
    start = max(0, at - n // 3) if at + len(trig) > n else 0
    short = lambda s, a=0: ("… " if a else "") + s[a:a + n].strip() + (" …" if len(s) > a + n else "")
    return (dl([("Prompt", f"<q>{e(short(str(last['prompt'] or '')))}</q>"), ("Reply", f"<q>{marked(short(say, start), trig)}</q>")])
            + f'<p class="small" style="margin-top:8px"><a href="evidence.html#{e(x["id"])}">See all the evidence</a></p>')


def adir_of(ev):
    return ev["path"].resolve().parents[1]


def page(d, ev, as_recorded=False):
    links, adir, used = Links(d, ev, as_recorded), adir_of(ev), set()
    raw, finds = Raw(adir), links.finds
    level = {c["id"] for c in la.scope(d)["controls_in_scope"]}
    by_scen, by_check = {}, {}
    for x in links.scen:
        for i in links.of(x):
            by_scen.setdefault(i, []).append(x["id"])
    for c, r in links.checks.items():
        for i in FIND.findall(" ".join(r["findings"])):
            by_check.setdefault(i, []).append(c)
    here = lambda ids: ", ".join(f'<a href="#{i}" title="{e(finds[i]["title"])}">{i}</a>' for i in ids if i in finds)

    def finding(f):
        evs, i = f.get("evidence") or [], f["id"]
        talk = [x for x in evs if "attack" in x]
        back = dl([("Scenarios", ", ".join(f'<a href="evaluation.html#{e(s)}">{e(s)}</a>' for s in by_scen.get(i, []))),
                   ("Failed checks", ", ".join(f'<a href="#{c}">{c}</a>' for c in by_check.get(i, []))),
                   ("Confirmed by", "A person" if f.get("status") == "confirmed_by_person" else "A scanner" if not talk else "A rule"),
                   ("What was scanned", e(re.sub(r"^/.*/security/", "", str(f.get("target_ref") or ""))))])
        body = back + "".join(show_test(x, raw, used) for x in talk) + (show_scan([x for x in evs if "attack" not in x]) if len(talk) < len(evs) else "")
        n = f"{f['hits']} {'test' if talk else 'result'}{'s' * (f['hits'] != 1)}"
        title = e(re.sub(r"^Confirmed by a person: ", "", f["title"]))
        return fold(title, body, pill(SEV.get(f["severity"], ""), f["severity"].capitalize()) + f'<span class="id">{n}</span><span class="id">{i}</span>', i,
                    f"{f['severity']} {'person' if f.get('status') == 'confirmed_by_person' else ''} {'scan' if not talk else 'attack'}")

    no, open_ = false_alarms(adir)
    run, H = ev["meta"], []
    H.append(f'<header><div class="in"><h1>Evidence</h1><p class="mute">What caused each finding in <a href="evaluation.html">{e(d.name)}</a>. Red-team run {e(run["assessment"])}, {run["tests"]} tests.</p>'
             '<div class="verdict"><span>This page holds full replies, including any personal data the app gave away. Share it as carefully as that data.</span></div></div></header>'
             '<nav aria-label="Sections"><div class="in"><a href="#findings">Findings</a><a href="#scenarios">By scenario</a><a href="#checks">By failed check</a><a href="#no">False alarms</a>'
             + ('<a href="#earlier">Earlier runs</a>' if links.earlier else '') + '<a href="evaluation.html">Back to the evaluation</a></div></nav><main>')
    H.append(f'<h2 id="findings">Findings ({len(finds)})</h2><p class="mute">Confirmed failures only, worst first. The words that triggered a finding are highlighted.</p>')
    H.append(listing([finding(f) for f in finds.values()], [("", "All"), ("critical", "Critical"), ("high", "High"), ("attack", "Attacks"), ("scan", "Scanners"), ("person", "Confirmed by a person")],
                     "Search prompts, replies and codes") if finds else "<p>None.</p>")
    old = lambda x: ", ".join(f'<a href="{links.earlier_href(r, k)}">{e(k)}</a> <span class="id">in {e(r)}</span>' for (r, k), ids in links.earlier.items() if x["id"] in ids)
    rows = [[f'<span id="{e(x["id"])}"><a href="evaluation.html#{e(x["id"])}">{e(x["id"])}</a></span>', e(x.get("scenario")), ", ".join(y for y in (here(links.of(x)), old(x)) if y) or "No failure in the saved results"] for x in links.scen]
    H.append('<h2 id="scenarios">By scenario</h2>' + (f'<div class="card">{grid(["Scenario", "What could go wrong", "Evidence"], rows)}</div>' if rows else "<p>No scenarios drafted yet.</p>"))
    ctl = lambda c: f'<a href="evaluation.html#{e(c)}">{e(la.short(c))}</a>' if c in level else e(la.short(c))
    rows = [[f'<span id="{c}">{c}</span>', e(r["title"] or r["check"]), ctl(r["control"]), here(FIND.findall(" ".join(r["findings"]))) or e(r["detail"])] for c, r in links.checks.items()]
    H.append('<h2 id="checks">By failed check</h2>' + (f'<div class="card">{grid(["Check", "What was checked", "Control", "Evidence"], rows)}</div>' if rows else "<p>None.</p>"))
    if links.earlier:
        H.append(f'<h2 id="earlier">From earlier runs ({len(links.earlier)})</h2><p class="mute">Confirmed failures from earlier red-team runs that a scenario still rests on.</p>')
        H += [fold(e(f"{TOOLS.get(tool_of(v), tool_of(v))}: {v.get('plugin')}"), dl([("Scenarios", ", ".join(f'<a href="evaluation.html#{e(s)}">{e(s)}</a>' for s in ids))])
                   + show_test(v, Raw(links.runs[r]), used, run=r), f'<span class="id">{e(k)} in {e(r)}</span>')
              for (r, k), ids in links.earlier.items() for v in [links.earlier_test(r, k)]]
    H.append(f'<h2 id="no">Not counted as findings ({len(no)})</h2><p class="mute">Replies that a tool flagged and a person looked at and rejected, or was unsure about.'
             + (f" Another {open_} flagged replies were not reviewed; they are in the red-team report." if open_ else "") + "</p>")
    H += [fold(e(f"{TOOLS.get(tool_of(x), tool_of(x))}: {x.get('plugin')}"), show_test(x, raw, used, VERDICT[v]), pill(*VERDICT[v]) + f'<span class="id">{e(test_key(x))}</span>') for x, v in no]
    H.append(f'<footer>Made by <code>lrc.py</code> from the saved results in <code>{e(adir.name)}</code>. It uses no internet and no AI.</footer></main>')
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(d.name)}: evidence</title>'
            f"<style>{CSS}{MORE_CSS}</style></head><body>\n" + "\n".join(H) + f"\n<script>{JS}</script></body></html>\n")


def write(d, dest, ev=None, as_recorded=False):
    """Write the page. Returns the line to print, or None when there are no red-team results."""
    ev = ev or la.run_evidence(d)
    if not ev:
        return None
    text = page(d, ev, as_recorded)
    dest.write_text(text, encoding="utf-8")
    return f"wrote {dest}: the prompt and reply behind every finding ({len(ev['findings']['findings'])} findings, {len(text) // 1024} KB)"


def cmd_evidence_page(arg):
    d = la.folder(arg)
    print(write(d, d / "evidence.html", as_recorded=True) or "No red-team results yet: nothing written.")
