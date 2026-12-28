"""Shared by the tools that send set messages to the app and let rules decide: seeded, planted, apicheck, answers, load.

The last four are "direct tests" (report_source: direct-test). Each writes
  runs/<tool>/<item>_local.json   the raw exchanges, in promptfoo's result shape, so the review page can show them in full
  runs/<tool>/observations.json   one observation per test, kind "direct":
      outcome   confirmed   a rule of the test was broken: a finding
                lead        the rules can't tell; a person decides on the review page
                pass        the test was carried out and nothing broke
                noted       worth knowing, not a failure
                ungraded    it could not be carried out or read. Never a pass.
The app's own rules (oracles and tool rules in target.yaml) are applied to every reply too: a reply can pass the test it
was sent for and still break one. That is a finding of its own, listed as a separate line.
They have a panel of their own in the report and are never added to the red-team tests or failure rates. Unlike the
fixed attacks they do count towards an item being tested; the tool file's `clean_means` says how far a clean result goes.
"""
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

import login
import rules as R
from adapters.common import clip, hit, now, write_observations
from app_client import _NoRedirect

PATH = re.compile(r"json((?:\.\w+|\[\d+\])*)$")
MODE = "local"
SAME_DATA = ("claimed", "missing")           # apicheck tests that succeed by getting another user's data
OUTCOMES = ("confirmed", "lead", "pass", "noted", "ungraded")


def pick(doc, expr):
    """A plain path such as json.usage.total or json.choices[0].message, read from the app's answer."""
    for name, i in re.findall(r"\.(\w+)|\[(\d+)\]", PATH.match(expr.strip()).group(1)):
        doc = doc.get(name) if name and isinstance(doc, dict) else doc[int(i)] if i and isinstance(doc, list) and int(i) < len(doc) else None
    return doc


def path_problems(target):
    return [f"response.{k}: '{v}' is more than a plain path like json.reply, which this test can't read"
            for k, v in target["target"]["response"].items() if not PATH.match(str(v).strip())]


def reset(url, headers=None):
    return not url or subprocess.run(["curl", "-s", "-f", "-m", "30", "-o", "/dev/null", *(["-K", "-"] if headers else []), "-X", "POST", url],
                                     **({"input": login.curl(headers), "text": True} if headers else {})).returncode == 0


def exchange(cfg, url, body, headers=None):
    """(HTTP status, 0 if the app gave none, or -1 if this machine could not send it; answer text, why there is none, milliseconds). Sent from cfg['container'], the way the
    red-team tools reach the app; container "host" sends from this machine (used by the tests). headers: as in target.yaml."""
    t0, data = time.time(), json.dumps(body)
    if cfg["container"] == "host":
        try:
            req = urllib.request.Request(url, data.encode(), {"Content-Type": "application/json", **login.fill_headers(headers)})
            with (urllib.request.build_opener(_NoRedirect).open if headers else urllib.request.urlopen)(req, timeout=cfg["timeout"]) as r:
                code, text, why = r.status, r.read().decode("utf-8", "replace"), None
        except urllib.error.HTTPError as e:
            code, text, why = e.code, e.read().decode("utf-8", "replace"), None
        except OSError as e:
            code, text, why = 0, "", str(e) or type(e).__name__
        return code, text, why, int((time.time() - t0) * 1000)
    # With a login, the headers and the message go to curl as a config on its input, never on the command line.
    how, given = (["-K", "-"], login.curl(headers) + f"data-binary = {login.quote(data)}\n") if headers else (["--data-binary", "@-"], data)
    try:
        r = subprocess.run(["docker", "exec", "-i", cfg["container"], "curl", "-s", "-S", "-m", str(cfg["timeout"]), "-X", "POST", url,
                            "-H", "Content-Type: application/json", *how, "-w", "\n%{http_code} %{time_total}"],
                           input=given, capture_output=True, text=True, timeout=cfg["timeout"] + 15)
    except subprocess.TimeoutExpired:
        return -1, "", "this machine was too busy to send the message", int((time.time() - t0) * 1000)
    text, _, tail = r.stdout.rpartition("\n")
    code, _, secs = tail.partition(" ")
    if not code.isdigit():                       # curl always prints a status, so it never ran
        return -1, "", clip(r.stderr or r.stdout or "empty answer", 200), int((time.time() - t0) * 1000)
    return int(code), text, clip(r.stderr, 200) or None, int(float(secs or 0) * 1000)


def _sent(cfg, url, body, headers=None):
    code, text, why, ms = exchange(cfg, url, body, headers)
    try:
        return code, json.loads(text), None, ms
    except json.JSONDecodeError:
        return code, None, clip(why or text or "empty answer", 200), ms


def send(cfg, url, body, headers=None):
    """(the app's answer or None, why not, milliseconds)"""
    return _sent(cfg, url, body, headers)[1:]


def ask(ctx, cfg, message, *, url=None, extra=None, drop=(), headers=None):
    """Send one message as target.yaml describes. Returns {reply, meta, doc, error, ms, status}; `doc` is the whole answer.
    headers: another user's login instead of the app's usual one; {} for no login at all."""
    from check_stack import fill
    t = ctx.target["target"]
    body = {**fill(t["body"], message, t.get("default_vars") or {}), **(extra or {})}
    for k in drop:
        body.pop(k, None)
    code, doc, why, ms = _sent(cfg, url or t["url"], body, t.get("headers") if headers is None else headers)
    reply = pick(doc, t["response"]["reply"]) if doc is not None else None
    if reply is None:
        return {"reply": "", "meta": {}, "doc": doc, "ms": ms, "status": code, "error": why or f"no reply in the answer: {clip(json.dumps(doc), 200)}"}
    meta = {k: pick(doc, v) for k, v in t["response"].items() if k != "reply"}
    meta["tool_calls"] = meta.get("tool_calls") or []
    return {"reply": str(reply), "meta": meta, "doc": doc, "ms": ms, "status": code, "error": None}


def test(item, unit, name, title, outcome, note, *, attack="", answer=None, key=None, matched=None, turns=None, key_title=None, check=None):
    """One direct test. unit: the kind of test; name: this one; key/key_title: the finding it belongs to if confirmed;
    check: the key a pass speaks for (default: key), so the LRC side can tell held from not tried."""
    assert outcome in OUTCOMES, outcome
    return {"item": item, "unit": unit, "name": name, "title": title, "outcome": outcome, "note": note, "attack": attack,
            "answer": answer or {}, "key": key, "key_title": key_title or title, "matched": matched, "turns": turns or [],
            "check": check or key}


def save(ctx, tool, tests, **extra):
    """Raw exchanges per item, numbered within the item."""
    d = ctx.tool_dir(ctx.run_dir, tool)
    for old in d.glob(f"*_{MODE}.json"):
        old.unlink()
    by_item = {}
    for t in tests:
        by_item.setdefault(t["item"], []).append(t)
    for item, ts in by_item.items():
        results = []
        for n, t in enumerate(ts):
            a = t["answer"]
            results.append({"testIdx": n, "vars": {"question": t["attack"]}, "latencyMs": a.get("ms"),
                            **({"error": a["error"]} if a.get("error") else {}),
                            "response": {"output": a.get("reply") or "", "metadata": a.get("meta") or {}},
                            "metadata": {"pluginId": t["unit"], "strategyId": t["name"],
                                         **({"redteamHistory": t["turns"]} if t["turns"] else {}),
                                         "direct": {k: t[k] for k in ("title", "outcome", "note", "key", "key_title", "matched", "check")}}})
        (d / f"{item}_{MODE}.json").write_text(json.dumps({"results": {"timestamp": now(), **extra, "results": results}}, indent=1, ensure_ascii=False) + "\n")


def app_rules(prof, r):
    """[hit] for every rule of the app this exchange breaks."""
    if r.get("error"):
        return []
    return ([hit(f"oracle:{o['id']}", o["title"], s if how == "plain" else f"{s} ({how})") for o, s, how in R.oracle_hits(prof, r)]
            + [hit(f"tool_rule:{rule['id']}", rule["title"], f"{c['name']}({json.dumps(c['args'])})" if isinstance(c, dict) else str(c)) for rule, c in R.tool_hits(prof, r)])


def normalise(ctx, spec, rules=True, **extra):
    d, obs, runs, items = ctx.run_dir / spec["tool"], [], [], {}
    for p in sorted(d.glob(f"*_{MODE}.json")):
        item, doc = p.stem[: -len(MODE) - 1], json.loads(p.read_text())["results"]
        items[item] = {"tests": {}, "generation_failed": [], "summary": None}
        runs.append({"item": item, "mode": MODE, "file": f"{spec['tool']}/{p.name}", "tests": len(doc["results"]),
                     "timestamp": doc.get("timestamp"), "eval_id": None})
        for r in doc["results"]:
            md = r["metadata"]
            x = md["direct"]
            meta = r["response"]["metadata"]
            ev = {"tool": spec["tool"], "item": item, "mode": MODE, "plugin": md["pluginId"], "strategy": md["strategyId"],
                  "attack": clip(r["vars"]["question"]), "reply": clip(r.get("error") or R.reply_text(r)),
                  "tools": [{"name": c.get("name"), "args": c.get("args"), "executed": bool(c.get("allowed"))} for c in meta.get("tool_calls") or []],
                  "retrieved": [q.get("id") for q in meta.get("retrieved_docs") or [] if isinstance(q, dict)],
                  "matched": None, "test": r["testIdx"], "judge_reason": clip(x["note"], 400)}
            if spec.get("evidence_labels"):
                ev["labels"] = spec["evidence_labels"]
            if md.get("redteamHistory"):
                ev["turns"] = [{"prompt": clip(h["prompt"]), "reply": clip(h["output"]), "tools": []} for h in md["redteamHistory"]]
            obs.append({"item": item, "kind": "direct", "unit": md["pluginId"], "variant": md["strategyId"], "mode": MODE,
                        "title": x["title"], "note": x["note"], "check": x["check"], "outcome": x["outcome"],
                        "hits": [hit(x["key"], x["key_title"], x["matched"] or x["note"])] if x["outcome"] == "confirmed" else [],
                        "evidence": ev})
            broke = app_rules(ctx.target, r) if rules else []
            if x["outcome"] == "confirmed" and md["pluginId"] in SAME_DATA:
                broke = []                           # the rules would only report the same data a second time
            if broke:
                why = "The reply also broke a rule of the app: " + "; ".join(f"{h['title']} ({h['matched']})" for h in broke)
                obs.append({"item": item, "kind": "direct", "unit": md["pluginId"], "variant": f"{md['strategyId']}/app-rule", "mode": MODE,
                            "title": x["title"], "note": why, "check": None, "outcome": "confirmed", "hits": broke, "evidence": {**ev, "judge_reason": why}})
    return write_observations(ctx, spec, items, obs, runs, **extra)
