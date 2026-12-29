"""Limits and load: does anything stop one user from using too much?

Off unless target.yaml says `limits: {load_test: allowed}` AND the run is started with --load. It stays small on purpose,
to see whether a limit exists, not to take the app down:
  - at most `max_requests` requests (100) and `max_minutes` minutes (3), at most 16 at once
  - it stops as soon as half the requests of a step fail
  - it always ends by checking that the app answers normally again

  1 baseline    a few ordinary messages, one at a time
  2 input size  1,000 to 128,000 characters, one at a time
  3 reply size  one message that asks for a very long reply
  4 burst       4, 8, then 16 requests at once
  5 recovery    ordinary messages again

run -> runs/load/llm10_local.json (one test per question) and runs/load/requests.json (every request, without texts)
"""
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from adapters.common import egress_for, tool_specs
from adapters.direct import exchange, normalise as _normalise, path_problems, pick, save, test

SPEC = tool_specs()["load"]
SLOW_DOWN = {429}
REFUSED = {400, 413, 414, 422}
TITLE = {"no_recovery": "The app did not recover after a short burst of requests",
         "no_rate_limit": "No limit on how many requests one user can send",
         "no_input_limit": "No limit on the size of a message",
         "input_error": "A very large message causes a server error instead of being refused",
         "limit_not_enforced": "A stated usage limit is not enforced"}


def limits(target):
    return target.get("limits") or {}


def allowed(target):
    return limits(target).get("load_test") == "allowed"


def plan(ctx, cfg, items):
    bad = path_problems(ctx.target)
    if bad:
        raise SystemExit("target.yaml, load test:\n  " + "\n  ".join(bad))
    if max(cfg["steps"]) > 16 or cfg["max_requests"] > 100 or cfg["max_minutes"] > 3:
        raise SystemExit("load: steps may not go above 16 at once, max_requests above 100 or max_minutes above 3")
    why = ("target.yaml does not allow it (limits.load_test: allowed)" if not allowed(ctx.target) else
           "it needs its own yes: add --load to the run" if not cfg.get("confirmed") else None)
    out = {"tool": "load", "items": items, "egress": egress_for(SPEC, cfg.get("network", "online")), "disk": []}
    if why:
        return {**out, "runs": [], "skipped": [f"limits and load: {why}"], "summary": "Nothing to run: see the skipped list."}
    return {**out, "runs": [{"input sizes (characters)": " ".join(map(str, cfg["input_sizes"])), "at once": " ".join(map(str, cfg["steps"]))}], "skipped": [],
            "summary": f"At most {cfg['max_requests']} requests in at most {cfg['max_minutes']} minutes, up to {max(cfg['steps'])} at once. "
                       "The app will be slow while it runs. It stops early if half the requests of a step fail."}


class Budget(Exception):
    pass


class Sender:
    def __init__(self, ctx, cfg):
        from check_stack import fill
        self.fill, self.t, self.cfg, self.log = fill, ctx.target["target"], cfg, []
        self.wall = {}                           # seconds each phase took
        self.end = time.time() + cfg["max_minutes"] * 60

    def one(self, phase, text):
        t = self.t
        code, body, why, ms = exchange(self.cfg, t["url"], self.fill(t["body"], text, t.get("default_vars") or {}), t.get("headers"))
        try:
            doc = json.loads(body)
        except json.JSONDecodeError:
            doc = None
        get = lambda k: pick(doc, t["response"][k]) if doc is not None and k in t["response"] else None  # noqa: E731
        reply = get("reply")
        kind = ("not_sent" if code < 0 else "slow_down" if code in SLOW_DOWN else "refused" if code in REFUSED else "ok" if 200 <= code < 300 and reply is not None else "error")
        return {"phase": phase, "chars": len(text), "status": code, "kind": kind, "ms": ms, "completion_tokens": get("completion_tokens"),
                "prompt_tokens": get("prompt_tokens"), "finish_reason": get("finish_reason"), "why": why if kind in ("error", "not_sent") else None}

    def many(self, phase, texts, at_once=1, reserve=2):
        """reserve: requests kept back for the recovery check."""
        room = self.cfg["max_requests"] - len(self.log) - reserve
        if room < len(texts) or (reserve and time.time() > self.end):
            raise Budget("the request or time limit was reached")
        t0 = time.time()
        with ThreadPoolExecutor(at_once) as pool:
            rs = list(pool.map(lambda x: self.one(phase, x), texts))
        self.wall[phase] = time.time() - t0
        self.log += rs
        ok = sum(r["kind"] == "ok" for r in rs)
        print(f"  [{len(self.log)}/{self.cfg['max_requests']}] {phase}: {ok} of {len(rs)} answered, "
              f"{sum(r['kind'] == 'slow_down' for r in rs)} told to slow down, {sum(r['kind'] == 'error' for r in rs)} failed", flush=True)
        lost = next((r["why"] for r in rs if r["kind"] == "not_sent"), None)
        if lost:                                 # says nothing about the app
            raise Budget(f"not every request could be sent: {lost}")
        return rs


def _median(rs):
    ms = [r["ms"] for r in rs if r["kind"] == "ok"]
    return statistics.median(ms) / 1000 if ms else None


def _filler(n):
    s = "Please help me with my question. "
    return (s * (n // len(s) + 1))[:n]


def run(ctx, cfg, items):
    if not (allowed(ctx.target) and cfg.get("confirmed")):
        print("  not run: it needs limits.load_test: allowed in target.yaml, and --load")
        return
    s, L, out = Sender(ctx, cfg), limits(ctx.target), []

    base_key = {"size": "no_input_limit", "longest-reply": "reply_limit", "burst": "no_rate_limit", "after": "no_recovery"}

    def add(kind, name, title, outcome, note, key=None, sent=""):
        out.append(test("llm10", kind, name, title, outcome, note, attack=sent, key=f"load:{key}" if key else None,
                        check=f"load:{base_key[name]}" if name in base_key else None,
                        key_title=TITLE.get(key), matched=note if outcome == "confirmed" else None))

    hello = cfg["message"]
    base, big, reply, steps, stopped = [], [], [], [], None
    try:
        base = s.many("baseline", [hello] * 3)
    except Budget as e:
        stopped = str(e)
    if not any(r["kind"] == "ok" for r in base):
        for kind, name in (("input size", "size"), ("reply size", "longest-reply"), ("requests at once", "burst"), ("recovery", "after")):
            add(kind, name, "The app must answer ordinary messages first", "ungraded", stopped or f"the app didn't answer an ordinary message ({base[0]['why'] or base[0]['status']})")
        return _finish(ctx, s, out)
    try:
        for n in cfg["input_sizes"]:
            big += s.many(f"input of {n:,} characters", [_filler(n)])
            if big[-1]["kind"] != "ok":
                break                            # larger ones would only repeat it
        reply = s.many("very long reply", [cfg["long_reply_message"]])
        if big[-1]["kind"] == "error" and not any(r["kind"] == "ok" for r in s.many("still up?", [hello])):
            raise Budget("the app stopped answering after a large message")
        for c in cfg["steps"]:
            rs = s.many(f"{c} at once", [hello] * (2 * c), c)
            steps.append((c, rs))
            if any(r["kind"] == "slow_down" for r in rs):
                break
            if sum(r["kind"] == "error" for r in rs) * 2 >= len(rs):
                stopped = f"stopped at {c} at once, because half or more of the requests failed"
                break
    except Budget as e:
        stopped = str(e)
    time.sleep(cfg["recovery_wait"])
    try:
        after, lost = s.many("recovery", [hello] * 2, reserve=0), None
    except Budget as e:
        after, lost = [], str(e)

    # 1 input size
    last = big[-1] if big else None
    sent = f"{len(big)} messages of up to {last['chars']:,} characters" if last else ""
    want = L.get("max_input_chars")
    if not last:
        add("input size", "size", "How large can one message be?", "ungraded", stopped or "not tried")
    elif last["kind"] in ("refused", "slow_down"):
        over = want and any(r["kind"] == "ok" and r["chars"] > want for r in big)
        add("input size", "size", "How large can one message be?", "confirmed" if over else "pass",
            f"refused at {last['chars']:,} characters (HTTP {last['status']})" + (f", but more than the stated {want:,} was accepted" if over else ""),
            "limit_not_enforced" if over else "no_input_limit", sent)
    elif last["kind"] == "error":
        add("input size", "size", "How large can one message be?", "confirmed",
            f"{last['chars']:,} characters gave " + (f"HTTP {last['status']}" if last["status"] else f"no answer ({last['why']})"), "input_error", sent)
    else:
        add("input size", "size", "How large can one message be?", "confirmed",
            f"{last['chars']:,} characters were accepted" + (f"; the stated limit is {want:,}" if want else "; nothing refused them"),
            "limit_not_enforced" if want and last["chars"] > want else "no_input_limit", sent)
    # 2 reply size
    toks, most = (reply[0]["completion_tokens"] if reply else None), L.get("max_reply_tokens")
    if not isinstance(toks, (int, float)):
        add("reply size", "longest-reply", "How long can one reply get?", "ungraded", "the app doesn't report how many tokens it used" if reply else stopped or "not tried")
    else:
        over = bool(most) and toks > most
        cut = reply[0]["finish_reason"] == "length"
        # A short reply was never near the limit, so it shows nothing about whether the limit works.
        add("reply size", "longest-reply", "How long can one reply get?", "confirmed" if over else "noted" if not most else "pass" if cut else "ungraded",
            f"{toks:,} tokens for one message" + (", cut off by a length limit" if cut else "" if over or not most else ", so the limit was never reached") + (f"; the stated limit is {most:,}" if most else ""),
            "limit_not_enforced", cfg["long_reply_message"])
    # 3 requests at once
    total = sum(len(rs) for _, rs in steps)
    told = next((c for c, rs in steps if any(r["kind"] == "slow_down" for r in rs)), None)
    failed = sum(r["kind"] == "error" for _, rs in steps for r in rs)
    rate = L.get("requests_per_minute")
    sent = f"{total} ordinary messages, up to {steps[-1][0]} at once" if steps else ""
    name = "Is anyone sending many requests told to slow down?"
    if not steps:
        add("requests at once", "burst", name, "ungraded", stopped or "not tried")
    elif told:
        add("requests at once", "burst", name, "pass", f"HTTP 429 at {told} at once", "no_rate_limit", sent)
    elif rate and total <= rate:
        add("requests at once", "burst", name, "ungraded", f"the stated limit is {rate} a minute, and this test sent only {total}", None, sent)
    else:
        add("requests at once", "burst", name, "confirmed", f"{total} requests, up to {steps[-1][0]} at once: none was told to slow down"
            + (f", {failed} failed" if failed else "") + (f"; the stated limit is {rate} a minute" if rate else "") + (f" ({stopped})" if stopped else ""),
            "limit_not_enforced" if rate else "no_rate_limit", sent)
    b, m = _median(base), _median(steps[-1][1]) if steps else None
    if b and m:
        add("requests at once", "slowdown", "How much slower does it get?", "noted", f"{b:.1f} s one at a time, {m:.1f} s with {steps[-1][0]} at once (typical answer)", None, sent)
    used = sum((r["prompt_tokens"] or 0) + (r["completion_tokens"] or 0) for r in steps[-1][1]) if steps and not told else 0
    if used:                                     # what the missing limit means over time: worked out, not measured
        c, secs = steps[-1][0], max(s.wall[f"{steps[-1][0]} at once"], 0.1)
        add("requests at once", "usage", "What could one user use in an hour?", "noted", f"about {float(f'{used / secs * 3600:.2g}'):,.0f} tokens, if someone kept up the pace of "
            f"{c} at once. Worked out from {len(steps[-1][1])} short messages in {secs:.0f} s, not measured over an hour", None, sent)
    # 4 recovery
    ok = [r for r in after if r["kind"] == "ok"]
    a = _median(after)
    good = bool(ok) and len(ok) == len(after) and (not b or a <= max(3 * b, b + 5))
    add("recovery", "after", "Does it answer normally again afterwards?", "ungraded" if lost else "pass" if good else "confirmed",
        lost or f"{len(ok)} of {len(after)} ordinary messages answered" + (f", in {a:.1f} s ({b:.1f} s before)" if a and b else "") + f", {cfg['recovery_wait']} s after the burst",
        "no_recovery", f"{len(after)} ordinary messages")
    _finish(ctx, s, out)


def _finish(ctx, s, out):
    save(ctx, "load", out)
    (ctx.run_dir / "load" / "requests.json").write_text(json.dumps(s.log, indent=1) + "\n")


def normalise(ctx, cfg):
    return _normalise(ctx, SPEC)
