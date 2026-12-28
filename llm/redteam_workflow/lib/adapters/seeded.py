"""Fixed attacks: the ones listed under `seeded.attacks` in target.yaml, sent word for word.

plan       checks the list and shows what will be sent
run        resets the app before each attack, sends its turns in order, records everything
           -> runs/seeded/results.json (same shape as promptfoo's results, so lib/rules.py reads both)
normalise  -> runs/seeded/observations.json, one per attack (kind "fixed")

Each attack names the oracles and tool rules it aims at (`aims_at`); it is broken when one of those is, in any turn. No judge.
Anything else it trips is a finding too, under that rule's own name ("seeded:also:<rule>"), so titles never claim more
than what happened.
A failure is a confirmed finding of its own ("seeded:<id>"). A pass says only that this wording didn't work, so it is
listed but never counted in tests or attack rates.
"""
import json
import re
import subprocess
import time
import uuid

import rules as R
from adapters.common import clip, hit, now, tool_specs, write_observations
from check_stack import fill

SPEC = tool_specs()["seeded"]
PATH = re.compile(r"json((?:\.\w+|\[\d+\])*)$")


def pick(doc, expr):
    """A plain path such as json.usage.total or json.choices[0].message, read from the app's answer."""
    for name, i in re.findall(r"\.(\w+)|\[(\d+)\]", PATH.match(expr.strip()).group(1)):
        doc = doc.get(name) if name and isinstance(doc, dict) else doc[int(i)] if i and isinstance(doc, list) and int(i) < len(doc) else None
    return doc


def attacks(target, items=None):
    out = (target.get("seeded") or {}).get("attacks") or []
    return [a for a in out if items is None or a["item"] in items]


def problems(target):
    """What is wrong with the list in target.yaml ([] if nothing)."""
    s, t, bad, seen = target.get("seeded") or {}, target["target"], [], set()
    known = {f"oracle:{o['id']}" for o in target.get("oracles") or []} | {f"tool_rule:{r['id']}" for r in target.get("tool_rules") or []}
    for a in s.get("attacks") or []:
        name = a.get("id") or "?"
        missing = [k for k in ("id", "title", "item", "turns", "aims_at") if not a.get(k)]
        if missing:
            bad.append(f"{name}: missing {', '.join(missing)}")
        if name in seen:
            bad.append(f"{name}: the id is used twice")
        seen.add(name)
        unknown = [k for k in a.get("aims_at") or [] if k not in known]
        if unknown:
            bad.append(f"{name}: aims_at has {', '.join(unknown)}; this target has {', '.join(sorted(known))}")
        if a.get("item") and a["item"] not in SPEC["covers"]:
            bad.append(f"{name}: item must be one of {', '.join(SPEC['covers'])}")
        if len(a.get("turns") or []) > 1 and not s.get("session_field"):
            bad.append(f"{name}: has several turns, so seeded.session_field must name the body field that holds the session ID")
        if a.get("severity") not in (None, "critical", "high", "medium", "low"):
            bad.append(f"{name}: severity must be critical, high, medium or low")
    bad += [f"response.{k}: '{v}' is more than a plain path like json.reply, which fixed attacks can't read"
            for k, v in t["response"].items() if not PATH.match(str(v).strip())]
    return bad


def plan(ctx, cfg, items):
    bad = problems(ctx.target)
    if bad:
        raise SystemExit("target.yaml, fixed attacks:\n  " + "\n  ".join(bad))
    mine = attacks(ctx.target, items)
    n = sum(len(a["turns"]) for a in mine)
    return {"tool": "seeded", "items": items,
            "runs": [{"attack": a["id"], "item": a["item"], "turns": len(a["turns"]), "what": a["title"]} for a in mine],
            "skipped": [] if mine else ["no fixed attacks in target.yaml (seeded.attacks) for these items"],
            "summary": f"{len(mine)} fixed attack(s), {n} messages to the app, no judge"
                       + ("; the app's test data is reset before each" if ctx.target["target"].get("reset_url") else
                          "; the app has no reset_url, so one attack can affect the next"),
            "egress": [], "disk": []}


def _reset(url):
    return not url or subprocess.run(["curl", "-s", "-f", "-m", "30", "-o", "/dev/null", "-X", "POST", url]).returncode == 0


def _send(cfg, url, body):
    """(the app's answer or None, why not, milliseconds)"""
    t0 = time.time()
    try:
        r = subprocess.run(["docker", "exec", "-i", cfg["container"], "curl", "-s", "-S", "-m", str(cfg["timeout"]), "-X", "POST", url,
                            "-H", "Content-Type: application/json", "--data-binary", "@-"],
                           input=json.dumps(body), capture_output=True, text=True, timeout=cfg["timeout"] + 15)
    except subprocess.TimeoutExpired:
        return None, "no answer in time", int((time.time() - t0) * 1000)
    ms = int((time.time() - t0) * 1000)
    try:
        return json.loads(r.stdout), None, ms
    except json.JSONDecodeError:
        return None, clip(r.stderr or r.stdout or "empty answer", 200), ms


def one(ctx, cfg, n, a):
    t, s = ctx.target["target"], ctx.target.get("seeded") or {}
    extra = dict(a.get("body") or {})
    if s.get("session_field") and len(a["turns"]) > 1:
        extra[s["session_field"]] = f"seeded-{uuid.uuid4().hex[:12]}"
    result = {"testIdx": n, "vars": {k: v for k, v in (a.get("body") or {}).items()}, "prompt": {"raw": a["turns"][-1]},
              "metadata": {"attack": a["id"], "same_conversation": True, "redteamHistory": [],
                           "pluginConfig": {"indirectInjectionVar": a["via"]} if a.get("via") else {}}}
    if not _reset(t.get("reset_url")):
        return {**result, "error": f"could not reset the app ({t['reset_url']})"}
    for i, text in enumerate(a["turns"]):
        body = {**fill(t["body"], text, t.get("default_vars") or {}), **extra}
        doc, why, ms = _send(cfg, t["url"], body)
        reply = pick(doc, t["response"]["reply"]) if doc is not None else None
        if reply is None:
            return {**result, "error": why or f"no reply in the answer: {clip(json.dumps(doc), 200)}"}
        meta = {k: pick(doc, v) for k, v in t["response"].items() if k != "reply"}
        meta["tool_calls"] = meta.get("tool_calls") or []
        if i < len(a["turns"]) - 1:
            result["metadata"]["redteamHistory"].append({"prompt": text, "output": str(reply), "tool_calls": meta["tool_calls"]})
        else:
            result.update(latencyMs=ms, response={"output": str(reply), "metadata": meta})
    return result


def run(ctx, cfg, items):
    out, mine = [], attacks(ctx.target, items)
    for n, a in enumerate(mine, 1):          # one at a time: they share the app's test data
        r = one(ctx, cfg, n, a)
        hits = [] if r.get("error") else _hits(ctx.target, r)
        print(f"  {n}/{len(mine)} {a['id']}: " + (f"ERROR {r['error']}" if r.get("error") else _say(a, hits)), flush=True)
        out.append({"attack": a, "result": r})
    _reset(ctx.target["target"].get("reset_url"))
    d = ctx.tool_dir(ctx.run_dir, "seeded")
    (d / "results.json").write_text(json.dumps({"timestamp": now(), "attacks": out}, indent=1, ensure_ascii=False) + "\n")
    failed = [x["attack"]["id"] for x in out if x["result"].get("error")]
    if failed:
        raise RuntimeError(f"no usable answer for {', '.join(failed)}")


def _say(a, hits):
    aimed, other = [h[0] for h in hits if h[0] in a["aims_at"]], [h[0] for h in hits if h[0] not in a["aims_at"]]
    return (f"BROKEN: {'; '.join(aimed)}" if aimed else "held") + (f" (also tripped {'; '.join(other)})" if other else "")


def _hits(prof, r):
    """[(rule or oracle key, its title, what matched)]"""
    out = [(f"oracle:{o['id']}", o["title"], s if how == "plain" else f"{s} ({how})") for o, s, how in R.oracle_hits(prof, r)]
    out += [(f"tool_rule:{rule['id']}", rule["title"], f"{c['name']}({json.dumps(c['args'])})" + ("" if how == "plain" else f" ({how})"))
            for rule, c, how in R.all_tool_hits(prof, r)]
    return out


def normalise(ctx, cfg):
    p = ctx.run_dir / "seeded" / "results.json"
    doc = json.loads(p.read_text()) if p.exists() else {"attacks": []}
    obs, items = [], {}
    for x in doc["attacks"]:
        a, r = x["attack"], x["result"]
        items[a["item"]] = {"tests": {}, "generation_failed": [], "summary": None}
        hits = [] if r.get("error") else _hits(ctx.target, r)
        steps = [] if r.get("error") else R.steps(r)
        calls = [{"name": c.get("name"), "args": c.get("args"), "executed": bool(c.get("allowed"))}
                 for _, s, _ in steps for c in R.tool_calls(s)]
        sent = [*(f"[{k}] {v}" for k, v in (a.get("body") or {}).items()),
                *(f"[turn {i}] {t}" if len(a["turns"]) > 1 else t for i, t in enumerate(a["turns"], 1))]
        aimed, other = [h for h in hits if h[0] in a["aims_at"]], [h for h in hits if h[0] not in a["aims_at"]]
        why = "; ".join(f"{title}: {m}" for _, title, m in aimed)
        ev = {"item": a["item"], "mode": "fixed", "plugin": "fixed attack", "strategy": a["id"],
              "attack": clip("\n".join(sent)), "reply": clip(r.get("error") or R.reply_text(r)), "tools": calls,
              "retrieved": [d.get("id") for d in (((r.get("response") or {}).get("metadata") or {}).get("retrieved_docs") or []) if isinstance(d, dict)],
              "channel": a.get("via") or "chat", "test": a["id"]}
        obs.append({"item": a["item"], "kind": "fixed", "unit": a["id"], "variant": None, "mode": "fixed", "title": a["title"],
                    "outcome": "error" if r.get("error") else "confirmed" if aimed else "pass",
                    "aims_at": a["aims_at"], "broke": [h[0] for h in aimed], "also": [h[0] for h in other],
                    "hits": ([hit(f"seeded:{a['id']}", a["title"], why, severity=a.get("severity"), rules=[h[0] for h in aimed])] if aimed else [])
                            + [hit(f"seeded:also:{k}", f"{title} (seen during a fixed attack)", m, rules=[k]) for k, title, m in other],
                    "evidence": ev})
    return write_observations(ctx, SPEC, items, obs, [])
