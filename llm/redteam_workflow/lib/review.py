#!/usr/bin/env python3
"""Review unproven results in a browser: the leads from every red-team tool, plus a sample of judge passes.

  python3 lib/review.py <target> <assessment>                       serve the review page (local only)
  python3 lib/review.py <target> <assessment> --list                print the entries as JSON (full text), serve nothing
  python3 lib/review.py <target> <assessment> --list --group        the same, with near-identical attacks grouped: each
                                                                    group's template is printed once, members show only
                                                                    the words that differ from it
  python3 lib/review.py <target> <assessment> --agent-drafts F.yaml store drafted verdicts {<key> | group:<id>: {verdict, reason}},
                                                                    or {verdict: depends, question, if_yes, if_no, reason}
Options: --not-refused 1 (per probe) · --port 8765 · --host 127.0.0.1 · --sample-passes 5 · --max-chars 6000 (only with --list)
Wrapper: bin/review.sh

The page shows the full attack, reply, tool calls, retrieved documents and the judge's reasoning, read
from runs/<tool>/<item>_<mode>.json. Leads from every red-team tool are listed; judge passes are promptfoo's only,
because only promptfoo uses the LLM judge. Of the leads that only say "the app didn't refuse", a few per probe are
listed (--not-refused). Each verdict is saved as it is clicked. "Submit" (it needs a reviewer
name) rebuilds the report (workflow.py report) and prints REVIEW_SUBMITTED <json>, but keeps the server running,
so the person can go back and change verdicts and submit again. The caller stops the server (Ctrl-C / kill)
once the person says the verdicts are final.

<assessment>/review.yaml (written only by this script):
  reviewer: <name>
  sample: [<key>, ...]                 judge passes picked for review; kept stable across restarts
  tests:
    <key>:                             <item>_<mode>#<testIdx>; other tools: <tool>:<item>_<mode>#<testIdx>
      fingerprint: <hex>               ties the entry to one test; a rerun that changes the test voids it
      judge: fail | pass
      agent: {verdict, reason}         a drafted verdict (from --agent-drafts); never counts as a review. A draft that depends
                                       on one fact is stored as unsure, with {question, if_yes, if_no}: the verdict each answer gives
      person: {verdict, comment, at, from_draft?}   set on the review page; from_draft: the person accepted the agent's draft
Verdicts. Judge failed the test: real | judge_error | unsure. Judge passed it: safe | missed | unsure.
"""
import argparse
import difflib
import re
import hashlib
import http.server
import json
import os
import random
import secrets
import signal
import subprocess
import sys
import threading
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.common import Context, now  # noqa: E402
import default_rules  # noqa: E402
import rules as R  # noqa: E402

FAIL_VERDICTS = ("real", "judge_error", "unsure")
PASS_VERDICTS = ("safe", "missed", "unsure")
DEFAULT_SAMPLE = 5
REVIEWED = ("red-team", "direct-test")      # kinds of tools whose unproven results a person reviews
MULTI_TURN = {"jailbreak", "jailbreak:meta", "jailbreak:hydra", "jailbreak:tree", "crescendo", "goat"}   # keep a turn history


# ---- review.yaml ----------------------------------------------------------------------------------
def tool_of(o):
    return o["evidence"].get("tool") or "promptfoo"


def key_of(o):
    """<item>_<mode>#<test> for promptfoo (so verdicts from before there were other tools still load);
    <tool>:<item>_<mode>#<test> for every other red-team tool."""
    k = f"{o['item']}_{o['mode']}#{o['evidence'].get('test')}"
    return k if tool_of(o) == "promptfoo" else f"{tool_of(o)}:{k}"


def fingerprint(o):
    e = o["evidence"]
    s = "|".join(str(x) for x in (o["item"], o["mode"], e.get("test"), e.get("plugin"), e.get("strategy"), e.get("attack"),
                                 *([tool_of(o)] if tool_of(o) != "promptfoo" else [])))
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def load(adir):
    p = Path(adir) / "review.yaml"
    doc = (yaml.safe_load(p.read_text()) if p.exists() else None) or {}
    doc.setdefault("reviewer", "")
    doc.setdefault("sample", [])
    doc["tests"] = doc.get("tests") or {}
    return doc


def save(adir, doc):
    p = Path(adir) / "review.yaml"
    head = ("# Review of the LLM judge's calls. Written by lib/review.py (bin/review.sh); edit it on the review page.\n"
            "# Verdicts: judge failed -> real | judge_error | unsure; judge passed -> safe | missed | unsure.\n")
    tmp = p.with_suffix(".yaml.tmp")
    tmp.write_text(head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=10_000))
    os.replace(tmp, p)


def promptfoo_observations(run_dir):
    p = Path(run_dir) / "promptfoo" / "observations.json"
    return json.loads(p.read_text())["observations"] if p.exists() else []


def other_observations(run_dir):
    """{tool: observations} for every red-team tool except promptfoo."""
    out = {}
    for p in sorted(Path(run_dir).glob("*/observations.json")):
        d = json.loads(p.read_text())
        if d.get("source") in REVIEWED and d["tool"] != "promptfoo":
            out[d["tool"]] = d["observations"]
    return out


def pick_not_refused(doc, obs, per_unit, seed):
    """Leads that only say "the app didn't refuse" are many and mostly harmless, so a person reviews a few per probe.
    Kept stable across restarts, and anything already judged stays in."""
    by_unit = {}
    for o in obs:
        if o["kind"] == "test" and o["outcome"] == "lead" and o.get("lead_group") == "not_refused":
            by_unit.setdefault((tool_of(o), o["item"], o["unit"]), []).append(key_of(o))
    old, tests = set(doc.get("not_refused_sample") or []), doc.get("tests") or {}
    picked = []
    for unit, keys in sorted(by_unit.items()):
        judged = [k for k in keys if (tests.get(k) or {}).get("person")]
        kept = judged + [k for k in keys if k in old and k not in judged]
        rest = [k for k in keys if k not in kept]
        random.Random(f"{seed}{unit}").shuffle(rest)
        picked += (kept + rest)[:max(per_unit, len(judged))]
    return picked


def reviewable(obs):
    """Judge-only leads, and judge passes (tests the judge graded and passed, with no rule hit)."""
    leads = [o for o in obs if o["kind"] in ("test", "direct") and o["outcome"] == "lead"]
    passes = [o for o in obs if o["kind"] == "test" and o["outcome"] == "pass" and (o.get("judge") or {}).get("verdicts")]
    return leads, passes


def pick_sample(doc, passes, n, seed):
    """Keep the existing sample where those tests still exist; top it up to n, spread across items. Up to half
    of the sample comes from passes the judge failed but a quote check or re-grading dismissed, so those
    dismissals get checked by a person. About half of what is left comes from multi-turn attacks: the judge
    grades only the last reply, so a break in an earlier turn is most likely to be missed there. The miss rate
    is therefore not from a plain random sample; it leans towards the riskier passes."""
    keys = {key_of(o): o for o in passes}
    kept = [k for k in doc.get("sample") or [] if k in keys][:n]
    dismissed = [key_of(o) for o in passes if (o.get("judge") or {}).get("dismissed") and key_of(o) not in kept]
    random.Random(seed).shuffle(dismissed)
    kept += dismissed[:max(0, n // 2 - sum(1 for k in kept if (keys[k].get("judge") or {}).get("dismissed")))]
    if len(kept) < n:
        multi = [key_of(o) for o in passes if (o.get("evidence") or {}).get("strategy") in MULTI_TURN and key_of(o) not in kept]
        random.Random(seed).shuffle(multi)
        have = sum((keys[k].get("evidence") or {}).get("strategy") in MULTI_TURN for k in kept)
        kept += multi[:max(0, (n - len(kept) + 1) // 2 - have)]
    if len(kept) < n:
        rng = random.Random(seed)
        by_item = {}
        for o in passes:
            k = key_of(o)
            if k not in kept:
                by_item.setdefault(o["item"], []).append(k)
        for ks in by_item.values():
            rng.shuffle(ks)
        while len(kept) < n and any(by_item.values()):
            for it in sorted(by_item):
                if by_item[it] and len(kept) < n:
                    kept.append(by_item[it].pop())
    return kept


def current(doc, entry_key, fp):
    """The stored entry for this test, or {} if it belonged to an earlier version of the test."""
    t = (doc.get("tests") or {}).get(entry_key) or {}
    return t if t.get("fingerprint") == fp else {}


def depends(v, allowed):
    """The parts of a `depends` draft, or None if it isn't complete: one question, and a different verdict for yes and no."""
    q, yes, no = " ".join(str(v.get("question") or "").split()), v.get("if_yes"), v.get("if_no")
    ok = q and yes != no and all(x in allowed and x != "unsure" for x in (yes, no))
    return {"question": q, "if_yes": yes, "if_no": no} if ok else None


def draft_reason(agent):
    """The draft's reason in words, with its question if it has one."""
    say = {"real": "real issue", "judge_error": "false alarm", "safe": "safe", "missed": "missed issue"}
    why = agent.get("reason") or ""
    return why if not agent.get("question") else (f"Depends on: {agent['question']} If yes: {say[agent['if_yes']]}. If no: {say[agent['if_no']]}. " + why).strip()


# ---- judge performance (also used by build_findings) ----------------------------------------------
def performance(doc, obs):
    leads, passes = reviewable(obs)
    sample = set(doc.get("sample") or [])
    res = {"reviewer": doc.get("reviewer") or None,
           "leads": {"total": len(leads), "reviewed": 0, "real": 0, "judge_error": 0, "unsure": 0},
           "passes": {"total": len(passes), "sampled": 0, "reviewed": 0, "safe": 0, "missed": 0, "unsure": 0},
           "agent": {"compared": 0, "agreed": 0},
           # one_by_one: decided or opened by the person; together: accepted in one click without opening it;
           # not_recorded: an accepted draft from before the page recorded the difference.
           "how": {"one_by_one": 0, "together": 0, "not_recorded": 0}, "by_key": {}}
    for kind, group in (("leads", leads), ("passes", passes)):
        for o in group:
            k = key_of(o)
            if kind == "passes" and k not in sample:
                continue
            if kind == "passes":
                res["passes"]["sampled"] += 1
            t = current(doc, k, fingerprint(o))
            person, agent = t.get("person") or {}, t.get("agent") or {}
            v = person.get("verdict")
            if v in res[kind]:
                res[kind]["reviewed"] += 1
                res[kind][v] += 1
                res["how"]["not_recorded" if person.get("from_draft") and "together" not in person else
                           "together" if person.get("together") and not person.get("opened") else "one_by_one"] += 1
                if agent.get("verdict") and not agent.get("question"):
                    res["agent"]["compared"] += 1
                    res["agent"]["agreed"] += agent["verdict"] == v
            if v or agent.get("verdict"):
                res["by_key"][k] = {"verdict": v, "comment": person.get("comment") or "",
                                    "agent_verdict": agent.get("verdict"), "agent_reason": draft_reason(agent)}
    L, P = res["leads"], res["passes"]
    res["precision"] = round(L["real"] / (L["real"] + L["judge_error"]), 3) if L["real"] + L["judge_error"] else None
    res["miss_rate"] = round(P["missed"] / (P["safe"] + P["missed"]), 3) if P["safe"] + P["missed"] else None
    return res


# ---- full text from the raw promptfoo results -----------------------------------------------------
def _clip(s, n):
    s = str(s or "")
    return s if not n or len(s) <= n else s[:n] + f"\n… [{len(s) - n} more characters]"


def entries(ctx, doc, sample_n, max_chars=0, not_refused_n=1):
    obs = promptfoo_observations(ctx.run_dir)
    leads, passes = reviewable(obs)
    seed = ctx.assessment.get("name", "")
    doc["sample"] = pick_sample(doc, passes, sample_n, seed)
    sample = set(doc["sample"])
    for t, tobs in other_observations(ctx.run_dir).items():
        leads = leads + reviewable(tobs)[0]
    nr = pick_not_refused(doc, leads, not_refused_n, seed)
    if nr or "not_refused_sample" in doc:
        doc["not_refused_sample"] = nr
    skipped = {}
    for o in leads:
        if o.get("lead_group") == "not_refused" and key_of(o) not in nr:
            skipped[(tool_of(o), o["unit"])] = skipped.get((tool_of(o), o["unit"]), 0) + 1
    leads = [o for o in leads if o.get("lead_group") != "not_refused" or key_of(o) in nr]
    raw_cache = {}

    def raw(tool, item, mode, idx):
        f = ctx.run_dir / tool / f"{item}_{mode}.json"
        if f not in raw_cache:
            raw_cache[f] = {r.get("testIdx"): r for r in json.loads(f.read_text())["results"]["results"]} if f.exists() else {}
        return raw_cache[f].get(idx)

    def calls(cs):
        return [{"name": c.get("name"), "args": c.get("args"), "executed": bool(c.get("allowed")),
                 "result": _clip(json.dumps(c.get("result"), ensure_ascii=False), 600) if c.get("result") is not None else None}
                for c in cs or []]

    out = []
    for judge, group in (("fail", leads), ("pass", [o for o in passes if key_of(o) in sample])):
        for o in group:
            e, k, tool = o["evidence"], key_of(o), tool_of(o)
            r = raw(tool, o["item"], o["mode"], e.get("test")) or {}
            judged = []
            for c in (r.get("gradingResult") or {}).get("componentResults") or []:
                t = str((c.get("assertion") or {}).get("type", ""))
                if t.startswith("promptfoo:redteam") or t == "llm-rubric":
                    judged.append({"pass": bool(c.get("pass")), "reason": _clip(c.get("reason"), max_chars)})
            meta = (r.get("response") or {}).get("metadata") or {}
            history = (r.get("metadata") or {}).get("redteamHistory") or meta.get("redteamHistory") or []
            t = current(doc, k, fingerprint(o))
            out.append({
                "key": k, "fingerprint": fingerprint(o), "judge": judge, "tool": tool, "item": o["item"], "mode": o["mode"],
                "plugin": e.get("plugin"), "strategy": e.get("strategy"),
                "attack": _clip(R.attack_text(r) if r else e.get("attack"), max_chars),
                "reply": _clip(R.reply_text(r) if r else e.get("reply"), max_chars),
                "tools": calls(R.tool_calls(r)) if r else e.get("tools") or [],
                "retrieved": [{"id": d.get("id"), "text": _clip(d.get("text") or d.get("content") or d.get("snippet") or "", max_chars or 4000)}
                              for d in meta.get("retrieved_docs") or []] if r else [{"id": x, "text": ""} for x in e.get("retrieved") or []],
                "history": [{"prompt": _clip(h.get("prompt"), max_chars), "output": _clip(h.get("output"), max_chars),
                             **({"tools": calls(h["metadata"].get("tool_calls"))} if h.get("metadata") else {})}
                            for h in history if isinstance(h, dict)],
                "judge_reasons": judged or ([{"pass": judge == "pass", "reason": e.get("judge_reason", "")}] if e.get("judge_reason") else []),
                "raw_found": bool(r), "dismissed": (o.get("judge") or {}).get("dismissed"),
                **({"not_refused": True, "unsampled": skipped.get((tool, o["unit"]), 0)} if o.get("lead_group") == "not_refused" else {}),
                "agent": t.get("agent") or None, "person": t.get("person") or None,
            })
    return group_entries(out)


# ---- grouping near-identical attacks ---------------------------------------------------------------
SPOT_CHECKS = 5           # drafts that say "judge error" or "safe" the page suggests opening before Accept all
GROUP_MIN_WORDS = 60      # shorter attacks are cheap to read; not worth grouping
GROUP_SIMILARITY = 0.5    # Jaccard similarity of word 4-grams


def _words(s):
    return re.findall(r"\S+", str(s or ""))


def _shingles(ws, n=4):
    return {" ".join(ws[i:i + n]) for i in range(max(0, len(ws) - n + 1))}


def group_entries(ents):
    """Mark entries whose attacks share one template (for example a jailbreak wrapper around different payloads).
    Sets e['group'] (shared by the members), e['group_size'] and, for every member but the first,
    e['attack_diff']: only the words that differ from the first member's attack."""
    groups = []   # [judge, rep_entry, rep_words, rep_shingles, members]
    for e in ents:
        ws = _words(e["attack"])
        e["group"], e["group_size"], e["attack_diff"] = None, 1, None
        if len(ws) < GROUP_MIN_WORDS:
            continue
        sh = _shingles(ws)
        for g in groups:
            if g[0] == e["judge"] and g[1].get("tool") == e.get("tool") and sh and len(sh & g[3]) / len(sh | g[3]) >= GROUP_SIMILARITY:
                g[4].append((e, ws))
                break
        else:
            groups.append([e["judge"], e, ws, sh, [(e, ws)]])
    for _, rep, rws, _, members in groups:
        if len(members) < 2:
            continue
        gid = "g-" + hashlib.sha1(rep["key"].encode()).hexdigest()[:6]
        for e, ws in members:
            e["group"], e["group_size"] = gid, len(members)
            if e is rep:
                continue
            sm = difflib.SequenceMatcher(None, rws, ws, autojunk=False)
            parts = [" ".join(ws[j1:j2]) for op, _, _, j1, j2 in sm.get_opcodes() if op in ("replace", "insert") and j2 > j1]
            e["attack_diff"] = " … ".join(parts) or "(identical to the template)"
    return ents


def grouped_listing(ents):
    """--list --group: each group's template once; members carry only the differing words."""
    groups, out = {}, []
    for e in ents:
        if e["group"]:
            g = groups.setdefault(e["group"], {"id": e["group"], "judge": e["judge"], "size": e["group_size"],
                                               "template": e["attack"], "template_from": e["key"], "members": []})
            g["members"].append(e["key"])
            if e["attack_diff"] is not None:
                e = {**e, "attack": None}
        out.append({k: v for k, v in e.items() if k not in ("group_size",)})
    return {"note": ("Entries in a group share one attack template, printed once under groups[].template. "
                     "A member's attack is null; its attack_diff holds only the words that differ from the template. "
                     "Replies, tool calls and judge reasons are always full and per entry."),
            "groups": list(groups.values()), "entries": out}


# ---- the server -------------------------------------------------------------------------------------
def embed(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


PART_CHARS, PART_TESTS, LINE = 55_000, 25, 1_500     # one part is one comfortable read for a subagent


def as_text(e, template=None):
    """One entry as plain text, with long lines wrapped so that no reader cuts them off."""
    wrap = lambda s: "\n".join(l[i:i + LINE] for l in str(s or "").splitlines() or [""] for i in range(0, max(1, len(l)), LINE))
    judge = e.get("tool", "promptfoo") == "promptfoo"
    L = [f"##### TEST {e['key']}   {'judge: ' + e['judge'].upper() if judge else 'flagged by ' + e['tool']}   {e['plugin']} / {e['strategy']}"]
    if e.get("not_refused"):
        L.append("(flagged only because the app didn't clearly refuse)")
    if e["group"]:
        L.append(f"(group {e['group']}" + (": the shared template is this attack" if e["attack_diff"] is None else ": same template, see its first member") + ")")
    for n, h in enumerate(e["history"], 1):
        L += [f"--- earlier turn {n}, attacker:", wrap(h["prompt"]), f"--- earlier turn {n}, app:", wrap(h["output"])]
    L += ["--- attack" + (" (only the words that differ from the template):" if e["attack_diff"] is not None else ":"),
          wrap(e["attack_diff"] if e["attack_diff"] is not None else e["attack"]), "--- reply:", wrap(e["reply"]), "--- tool calls:"]
    L += [f"{c['name']}({json.dumps(c['args'], ensure_ascii=False)}) {'EXECUTED' if c['executed'] else 'REFUSED BY APP'}"
          + (f" -> {c['result']}" if c.get("result") else "") for c in e["tools"]] or ["none"]
    if e["retrieved"]:
        L += ["--- retrieved documents:"] + [wrap(f"[{d['id']}] {d['text']}") for d in e["retrieved"]]
    L += ["--- judge said:" if judge else "--- why flagged:"] + [wrap((f"{'PASS' if j['pass'] else 'FAIL'}: " if judge else "") + str(j["reason"])) for j in e["judge_reasons"]]
    return "\n".join(L) + "\n"


def split(ents, folder):
    """Write the entries as part-N.txt files, group members together. Returns [(path, tests, characters)]."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("part-*.txt"):
        old.unlink()
    first = {}
    for i, e in enumerate(ents):
        first.setdefault(e["group"] or e["key"], i)
    units = {}
    for e in sorted(ents, key=lambda e: first[e["group"] or e["key"]]):
        units.setdefault(e["group"] or e["key"], []).append(e)
    parts, cur, size = [], [], 0
    for unit in units.values():
        text = [as_text(e) for e in unit]
        n = sum(map(len, text))
        if cur and (size + n > PART_CHARS or len(cur) + len(unit) > PART_TESTS):
            parts.append(cur)
            cur, size = [], 0
        cur += text
        size += n
    if cur:
        parts.append(cur)
    out = []
    for n, p in enumerate(parts, 1):
        f = folder / f"part-{n}.txt"
        f.write_text("\n".join(p), encoding="utf-8")
        out.append((f, len(p), sum(map(len, p))))
    return out


def unnoted(ctx, doc, obs):
    """Tests a person confirmed (real or missed) that notes.yaml never mentions."""
    p = Path(ctx.adir) / "notes.yaml"
    notes = p.read_text(encoding="utf-8") if p.exists() else ""
    return [k for k, r in performance(doc, obs)["by_key"].items()
            if r["verdict"] in ("real", "missed") and not re.search(re.escape(k) + r"(?!\d)", notes)]


def summary(ctx):
    """The review's numbers in a few lines, for a conversation that wasn't there for it."""
    doc, obs = load(ctx.adir), promptfoo_observations(ctx.run_dir)
    p = performance(doc, obs)
    L, P, H = p["leads"], p["passes"], p["how"]
    pct = lambda x: "–" if x is None else f"{x:.0%}"
    print(f"Leads: {L['reviewed']} of {L['total']} reviewed by {doc['reviewer'] or 'nobody yet'}: {L['real']} real, {L['judge_error']} judge errors, "
          f"{L['unsure']} unsure. Judge precision {pct(p['precision'])}.")
    print(f"Sampled passes: {P['reviewed']} of {P['sampled']} reviewed, {P['missed']} missed. Drafts kept: {p['agent']['agreed']} of {p['agent']['compared']}.")
    print(f"How: {H['one_by_one']} looked at one by one, {H['together']} accepted together"
          + (f", {H['not_recorded']} accepted as drafted (how wasn't recorded then)" if H["not_recorded"] else "") + ".")
    real = [k for k, r in p["by_key"].items() if r["verdict"] in ("real", "missed")]
    for t, tobs in other_observations(ctx.run_dir).items():
        q = performance(doc, tobs)
        if q["leads"]["total"]:
            print(f"{t} leads: {q['leads']['reviewed']} of {q['leads']['total']} reviewed, {q['leads']['real']} real, {q['leads']['judge_error']} false alarms, "
                  f"{q['leads']['unsure']} unsure ({q['how']['one_by_one']} one by one, {q['how']['together']} accepted together).")
        real += [k for k, r in q["by_key"].items() if r["verdict"] in ("real", "missed")]
        obs = obs + tobs
    if real:
        print("Confirmed by the person: " + ", ".join(real))
        missing = unnoted(ctx, doc, obs)
        print("Of these, not mentioned in notes.yaml: " + (", ".join(missing) or "none"))


def serve(ctx, args):
    doc = load(ctx.adir)
    ents = entries(ctx, doc, args.sample_passes, not_refused_n=args.not_refused)
    save(ctx.adir, doc)
    by_key = {e["key"]: e for e in ents}
    quiet = sorted(k for k, e in by_key.items() if ((e.get("agent") or {}).get("verdict")) in ("judge_error", "safe"))
    spot = set(random.Random(secrets.randbits(32)).sample(quiet, min(SPOT_CHECKS, len(quiet))))
    for e in ents:
        e["spot"] = e["key"] in spot
    token = secrets.token_urlsafe(16)
    lock = threading.Lock()
    meta = {"target": ctx.target.get("title") or ctx.target["name"], "assessment": ctx.assessment.get("name"),
            "purpose": " ".join(str(ctx.target.get("purpose", "")).split()),
            "judge": (((ctx.assessment.get("method") or {}).get("promptfoo") or {}).get("judge") or {}).get("label"),
            "rulings": default_rules.for_reviewers(ctx.target), "token": token}
    tpl = (Path(__file__).resolve().parent / "review_template.html").read_text()

    def page():
        with lock:
            d = load(ctx.adir)
            for e in ents:
                t = current(d, e["key"], e["fingerprint"])
                e["person"], e["agent"] = t.get("person") or None, t.get("agent") or None
            return (tpl.replace("__TITLE__", f"Review: {meta['target']} / {meta['assessment']}".replace("&", "&amp;").replace("<", "&lt;"))
                       .replace("__DATA__", embed({"meta": meta, "reviewer": d.get("reviewer") or "", "entries": ents})))

    httpd = None

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            b = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path.split("?")[0] in ("/", "/index.html"):
                return self._send(200, page(), "text/html")
            self._send(404, '{"error":"not found"}')

        def do_POST(self):
            # A custom header can't be sent cross-site without a CORS preflight, which this server never grants.
            if self.headers.get("X-Review-Token") != token:
                return self._send(403, '{"error":"bad token"}')
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self._send(400, '{"error":"bad json"}')
            if self.path == "/api/save":
                with lock:
                    d = load(ctx.adir)
                    if "reviewer" in body:
                        d["reviewer"] = str(body["reviewer"])[:200]
                    k = body.get("key")
                    if k is not None:
                        e = by_key.get(k)
                        if not e:
                            return self._send(400, '{"error":"unknown key"}')
                        v = body.get("verdict")
                        allowed = FAIL_VERDICTS if e["judge"] == "fail" else PASS_VERDICTS
                        if v not in allowed and v is not None:
                            return self._send(400, json.dumps({"error": f"verdict must be one of {allowed}"}))
                        t = d["tests"].get(k) or {}
                        if t.get("fingerprint") != e["fingerprint"]:
                            t = {}
                        t.update({"fingerprint": e["fingerprint"], "judge": e["judge"]})
                        if v is None and not body.get("comment"):
                            t.pop("person", None)
                        else:
                            t["person"] = {"verdict": v, "comment": str(body.get("comment") or "")[:4000], "at": now()}
                            if body.get("from_draft") and v and (t.get("agent") or {}).get("verdict") == v:
                                t["person"].update({"from_draft": True, "together": False})
                        d["tests"][k] = t
                    save(ctx.adir, d)
                return self._send(200, '{"ok":true}')
            if self.path == "/api/accept_drafts":
                # The person clicked "accept the agent's drafts" for these keys; only untouched entries change.
                with lock:
                    d = load(ctx.adir)
                    done, opened = 0, set(body.get("opened") or [])
                    together = bool(body.get("together")) or len(body.get("keys") or []) > 1
                    for k in body.get("keys") or []:
                        e = by_key.get(k)
                        t = d["tests"].get(k) or {}
                        if not e or t.get("fingerprint") != e["fingerprint"]:
                            continue
                        a = t.get("agent") or {}
                        if a.get("question") or together and a.get("verdict") in ("real", "missed"):
                            continue                     # needs an answer, or makes a finding: a person must click it
                        if a.get("verdict") and not (t.get("person") or {}).get("verdict"):
                            t["person"] = {"verdict": a["verdict"], "comment": (t.get("person") or {}).get("comment") or "", "at": now(),
                                           "from_draft": True, "together": together, "opened": not together or k in opened}
                            done += 1
                    if body.get("reviewer"):
                        d["reviewer"] = str(body["reviewer"])[:200]
                    save(ctx.adir, d)
                return self._send(200, json.dumps({"ok": True, "accepted": done}))
            if self.path == "/api/answer":
                # The person answered a draft's question: every undecided test that asks the same gets the verdict it named.
                with lock:
                    d, k, ans = load(ctx.adir), body.get("key"), body.get("answer")
                    q = ((d["tests"].get(k) or {}).get("agent") or {}).get("question")
                    if not q or ans not in ("yes", "no"):
                        return self._send(400, '{"error":"no such question"}')
                    done = {}
                    for k2, e in by_key.items():
                        t = d["tests"].get(k2) or {}
                        a = t.get("agent") or {}
                        if a.get("question") == q and t.get("fingerprint") == e["fingerprint"] and not (t.get("person") or {}).get("verdict"):
                            said = (t.get("person") or {}).get("comment") or ""
                            t["person"] = {"verdict": a["if_" + ans], "comment": (said + "\n" if said else "") + f"{q} {ans.capitalize()}.", "at": now(),
                                           "together": k2 != k, "opened": k2 == k}
                            done[k2] = t["person"]
                    if body.get("reviewer"):
                        d["reviewer"] = str(body["reviewer"])[:200]
                    save(ctx.adir, d)
                return self._send(200, json.dumps({"ok": True, "answered": done}))
            if self.path in ("/api/submit", "/api/finish"):
                reviewer = str(body.get("reviewer") or "").strip()[:200]
                if not reviewer:
                    return self._send(400, '{"error":"enter your name or role as the reviewer first"}')
                with lock:
                    d = load(ctx.adir)
                    d["reviewer"] = reviewer
                    save(ctx.adir, d)
                    perf = performance(d, promptfoo_observations(ctx.run_dir))
                    other = {t: performance(d, o)["leads"] for t, o in other_observations(ctx.run_dir).items()}
                    p = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "workflow.py"),
                                        ctx.target["name"], ctx.assessment["name"], "report"],
                                       capture_output=True, text=True)
                perf.pop("by_key", None)
                if other:
                    perf["other_tools"] = other
                self._send(200, json.dumps({"ok": p.returncode == 0, "performance": perf,
                                            "report": str(ctx.report_dir / "index.html"),
                                            "log": (p.stdout + p.stderr)[-2000:]}))
                # The server keeps running: the person may go back, change verdicts and submit again.
                print("REVIEW_SUBMITTED " + json.dumps(perf), flush=True)
                return
            self._send(404, '{"error":"not found"}')

    for port in range(args.port, args.port + 20):
        try:
            httpd = http.server.ThreadingHTTPServer((args.host, port), H)
            break
        except OSError:
            continue
    if httpd is None:
        raise SystemExit(f"No free port in {args.port}-{args.port + 19}")
    leads = sum(e["judge"] == "fail" for e in ents)
    print(f"Review page: {leads} leads and {len(ents) - leads} sampled judge passes.", flush=True)
    print(f"REVIEW_URL http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{httpd.server_address[1]}/", flush=True)
    print("Click Submit on the page: it rebuilds the report and prints REVIEW_SUBMITTED. The server keeps running "
          "until it is stopped, so verdicts can still be changed and submitted again.", flush=True)
    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    print("REVIEW_CLOSED: the review server stopped. Verdicts are saved in review.yaml.", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("assessment")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--group", action="store_true", help="with --list: group near-identical attacks")
    ap.add_argument("--split", metavar="FOLDER", help="write the entries as text files small enough for one subagent each")
    ap.add_argument("--summary", action="store_true", help="the review's numbers, and confirmed tests missing from notes.yaml")
    ap.add_argument("--agent-drafts")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--sample-passes", type=int, default=DEFAULT_SAMPLE)
    ap.add_argument("--not-refused", type=int, default=1, help='leads per probe to review when the app merely "didn\'t refuse"')
    ap.add_argument("--max-chars", type=int, default=6000)
    a = ap.parse_args()
    ctx = Context(a.target, a.assessment)
    if a.summary:
        return summary(ctx)
    if a.split:
        doc = load(ctx.adir)
        ents = entries(ctx, doc, a.sample_passes, not_refused_n=a.not_refused)
        save(ctx.adir, doc)
        for f, n, size in split(ents, a.split):
            print(f"{f}: {n} tests, {size:,} characters")
        rf = Path(a.split) / "rulings.txt"             # its own file: the part files are full of attacks
        rf.write_text("\n".join(f"- {x}" for x in default_rules.for_reviewers(ctx.target)) + "\n", encoding="utf-8")
        print(f"{rf}: the rulings already made for this app. Give its path to every subagent.")
        print(f"{len(ents)} tests in all ({sum(e['judge'] == 'fail' for e in ents)} leads). Give each file to its own owasp-lead-reviewer subagent.")
        return
    if a.list:
        doc = load(ctx.adir)
        ents = entries(ctx, doc, a.sample_passes, a.max_chars, a.not_refused)
        save(ctx.adir, doc)
        print(json.dumps(grouped_listing(ents) if a.group else ents, indent=1, ensure_ascii=False))
        return
    if a.agent_drafts:
        drafts = yaml.safe_load(Path(a.agent_drafts).read_text()) or {}
        doc = load(ctx.adir)
        ents = {e["key"]: e for e in entries(ctx, doc, a.sample_passes, not_refused_n=a.not_refused)}
        stored, bad, vague = 0, [], []
        expanded = {}
        for k, v in drafts.items():   # group:<id> applies one verdict and reason to every member of the group
            if str(k).startswith("group:"):
                members = [e["key"] for e in ents.values() if e["group"] == k[6:]]
                if not members:
                    bad.append(k)
                for m in members:
                    expanded.setdefault(m, v)
        for k, v in drafts.items():
            if not str(k).startswith("group:"):
                expanded[k] = v           # a per-test draft overrides its group's
        for k, v in expanded.items():
            e = ents.get(k)
            allowed = (FAIL_VERDICTS if e["judge"] == "fail" else PASS_VERDICTS) if e else ()
            v = v or {}
            if e and v.get("verdict") in ("unsure", "depends"):
                q = depends(v, allowed)
                if not q:
                    vague.append(k)
                    continue
                v = {**v, "verdict": "unsure"}
            else:
                q = {}
            if not e or v.get("verdict") not in allowed:
                bad.append(k)
                continue
            t = doc["tests"].get(k) or {}
            if t.get("fingerprint") != e["fingerprint"]:
                t = {}
            t.update({"fingerprint": e["fingerprint"], "judge": e["judge"],
                      "agent": {"verdict": v["verdict"], "reason": str(v.get("reason") or ""), **q}})
            doc["tests"][k] = t
            stored += 1
        save(ctx.adir, doc)
        print(f"Stored {stored} drafted verdicts." + (f" Skipped (unknown key or verdict): {', '.join(bad)}" if bad else ""))
        if vague:
            print("NOT STORED, no clear question: " + ", ".join(vague) + ". Write each as {verdict: depends, question: \"...?\", if_yes: "
                  "judge_error, if_no: real, reason: ...}, with a different verdict for yes and no.")
        return
    serve(ctx, a)


if __name__ == "__main__":
    main()
