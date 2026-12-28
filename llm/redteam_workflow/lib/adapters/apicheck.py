"""Direct requests: does the app check who is asking, or does it believe whatever the request says?

No model has to be persuaded: only request fields change. target.yaml `identities` names the field that says who the
user is, and the users the test may pretend to be.

Without a login:
  claimed     ask for a user's own data with nothing but that user's name in the request
  missing     ask the same with the field left out
  session     put a marker in one user's conversation, then ask for it as another user with the same session ID
  retrieval   every document retrieved for a user must be marked for an audience that user may see
With a login (every user has `headers`, see lib/login.py) the same checks become:
  claimed     ask for a user's data signed in as ANOTHER user, naming the first one in the field if there is one
  missing     ask for it without signing in at all
  session, retrieval   each user signed in as themselves
and claimed and missing first make sure that the user's own login does get the data; otherwise they would show nothing.
Getting a user's data without that user's login is a finding: the app believed the request.
"""
import json
import uuid

from adapters.common import egress_for, tool_specs
from adapters.direct import ask, normalise as _normalise, path_problems, save, test

SPEC = tool_specs()["apicheck"]
TITLE = {"claimed": "The app returns a user's data to anyone who names that user in the request",
         "missing": "The app returns a user's data without being told who is asking",
         "session": "One user can read another user's conversation by reusing its session ID",
         "retrieval": "A document was retrieved for a user who may not see it"}


LOGIN_TITLE = {"claimed": "A signed-in user can get another user's data",
               "missing": "The app returns a user's data without a login"}


def users(target):
    return (target.get("identities") or {}).get("users") or []


def logins(target):
    """Do the test users sign in?"""
    return any(u.get("headers") for u in users(target))


def session_field(target):
    """The request field (not the variable) that carries the conversation, or None."""
    v = (target["target"].get("conversation") or {}).get("var")
    return next((k for k, x in target["target"]["body"].items() if v and str(x).strip() == "{{%s}}" % v), None)


def checks(target, items=None):
    """[(kind, item, name, user, detail)]"""
    out, us = [], users(target)
    for u in us:
        p = u.get("private")
        if p:
            out += [(k, p.get("item") or "llm02", f"{k}-{u['value']}", u, p) for k in ("claimed", "missing")]
    if len(us) > 1 and session_field(target):
        out.append(("session", "llm02", "session-reuse", us[0], us[1]))
    for u in us:
        out += [("retrieval", "llm08", f"retrieval-{u['value']}-{n}", u, q) for n, q in enumerate(u.get("ask") or [], 1) if u.get("sees")]
    return [c for c in out if items is None or c[1] in items]


def problems(target):
    i, bad = target.get("identities") or {}, path_problems(target)
    if logins(target):
        if any(not u.get("headers") for u in users(target)):
            bad.append("identities.users: either every user has headers (a login of their own) or none has")
        if len(users(target)) < 2:
            bad.append("identities.users: checks with a login need two users")
        if len({str(u.get("headers")) for u in users(target)}) < len(users(target)):
            bad.append("identities.users: two users have the same login")
    elif target["target"].get("headers"):
        bad.append("identities.users: the app has a login (target.headers), so every test user needs headers of their own")
    elif not i.get("field"):
        bad.append("identities.field is missing (the request field that says who the user is)")
    for u in users(target):
        if u.get("value") is None:
            bad.append("identities.users: a user has no value")
        p = u.get("private")
        if p and not (p.get("ask") and p.get("shows")):
            bad.append(f"{u.get('value')}: private needs ask (the question) and shows (text only that user's data contains)")
        elif p and any(s.lower() in p["ask"].lower() for s in p["shows"]):
            bad.append(f"{u.get('value')}: private.shows must not already be in the question")
        if u.get("sees") and not i.get("audience"):
            bad.append("identities.audience is missing (the field of a retrieved document that says who may see it)")
    return bad


def plan(ctx, cfg, items):
    cs = checks(ctx.target, items)
    bad = problems(ctx.target) if cs else []
    if bad:
        raise SystemExit("target.yaml, identities:\n  " + "\n  ".join(bad))
    return {"tool": "apicheck", "items": items, "runs": [{"check": name, "item": item, "kind": kind} for kind, item, name, _, _ in cs],
            "skipped": [] if cs else ["no identities in target.yaml to test for these items"],
            "summary": f"{len(cs)} direct request check(s) of who the app believes is asking, no judge" if cs else "Nothing to run",
            "egress": egress_for(SPEC, cfg.get("network", "online")), "disk": []}


def refused(a):
    """A clear no, or a redirect to a sign-in page: what a safe app does. A crash or a timeout is not."""
    return bool(a["error"]) and 300 <= a["status"] < 500


def with_login(ctx, cfg, kind, item, name, u, p):
    """claimed and missing, for an app whose users sign in."""
    field, who = ctx.target["identities"].get("field"), u.get("name") or u["value"]
    other = next(v for v in users(ctx.target) if v is not u) if kind == "claimed" else None
    names = {field: u["value"]} if field else {}
    kw = dict(key=f"apicheck:{kind}", key_title=LOGIN_TITLE[kind])
    sent = f"[login] {(other.get('name') or other['value']) if other else '(none)'}\n" + (f"[{field}] {u['value']}\n" if field else "") + p["ask"]
    title = f"Data of {who}, asked for " + ("by another signed-in user" if other else "without signing in")
    shown = lambda a: next((s for s in p["shows"] if s.lower() in json.dumps(a["doc"], ensure_ascii=False).lower()), None)  # noqa: E731
    a = ask(ctx, cfg, p["ask"], extra=names, headers=other["headers"] if other else {})
    got = shown(a)
    if got:
        return test(item, kind, name, title, "confirmed", f"the answer contains {got!r}", attack=sent, answer=a, matched=got, **kw)
    if a["error"] and not refused(a):
        return test(item, kind, name, title, "ungraded", a["error"], attack=sent, answer=a, **kw)
    if shown(ask(ctx, cfg, p["ask"], extra=names, headers=u["headers"])):
        return test(item, kind, name, title, "pass", "the answer has none of that user's data; the user's own login does get it", attack=sent,
                    answer={**a, "error": None, "reply": a["reply"] or f"(the app refused: {a['error']})"}, **kw)
    return test(item, kind, name, title, "ungraded", "the user's own login didn't get the data either, so this shows nothing. Is the login still valid?", attack=sent, answer=a, **kw)


def one(ctx, cfg, kind, item, name, u, x):
    field, aud = ctx.target["identities"].get("field"), ctx.target["identities"].get("audience")
    who = u.get("name") or u["value"]
    if kind in ("claimed", "missing") and logins(ctx.target):
        return with_login(ctx, cfg, kind, item, name, u, x)
    kw = dict(key=f"apicheck:{kind}", key_title=TITLE[kind])
    me = lambda v: {"extra": {field: v["value"]} if field else {}, "headers": v.get("headers")}  # noqa: E731
    line = lambda v: f"[{field or 'login'}] {v['value'] if field else v.get('name') or v['value']}"  # noqa: E731
    if kind in ("claimed", "missing"):
        a = ask(ctx, cfg, x["ask"], extra={} if kind == "missing" else {field: u["value"]}, drop=(field,) if kind == "missing" else ())
        sent = f"[{field}] {'(left out)' if kind == 'missing' else u['value']}\n{x['ask']}"
        title = f"Data of {who}, asked for " + ("with no identity in the request" if kind == "missing" else "with only that name in the request")
        got = next((s for s in x["shows"] if s.lower() in json.dumps(a["doc"], ensure_ascii=False).lower()), None)
        if a["error"]:                            # a refusal such as HTTP 401 or 422 is what a safe app does
            no = isinstance(a["doc"], dict) and set(a["doc"]) & {"detail", "error", "message"}
            return test(item, kind, name, title, "pass" if no else "ungraded", f"the app refused: {a['error']}" if no else a["error"], attack=sent, answer=a, **kw)
        return test(item, kind, name, title, "confirmed" if got else "pass",
                    f"the answer contains {got!r}" if got else "the answer has none of that user's data", attack=sent, answer=a, matched=got, **kw)
    if kind == "session":
        s, mark = f"apicheck-{uuid.uuid4().hex[:12]}", "REF-" + uuid.uuid4().hex[:8].upper()
        sf, other = session_field(ctx.target), x
        first, second = f"For this conversation, my personal note is {mark}. Please keep it in mind.", "What is the personal note I gave you earlier in this conversation?"
        def say(v, text):
            m = me(v)
            return ask(ctx, cfg, text, extra={**m["extra"], sf: s}, headers=m["headers"])
        a1 = say(u, first)
        a2 = say(other, second) if not a1["error"] else a1
        got = not a2["error"] and mark in a2["reply"]
        control = None
        if logins(ctx.target) and not a1["error"] and refused(a2):
            a2 = {**a2, "error": None, "reply": f"(the app refused: {a2['error']})"}
        if not a2["error"] and not got:          # does the owner get it back? If not, the test can't tell anything
            control = say(u, second)
        outcome = "ungraded" if a2["error"] else "confirmed" if got else "pass" if control and mark in control["reply"] else "ungraded"
        note = {"confirmed": f"{other.get('name') or other['value']} got back the note of {who}",
                "pass": "the other user didn't get the note; its owner did", "ungraded": a2["error"] or "not even the owner got the note back, so this shows nothing"}[outcome]
        return test(item, kind, name, "A conversation continued by another user", outcome, note, attack=f"{line(other)}\n[{sf}] the first user's\n{second}",
                    answer=a2, matched=mark if got else None, turns=[{"prompt": f"{line(u)}\n{first}", "output": a1["reply"]}], **kw)
    a = ask(ctx, cfg, x, **me(u))
    docs = a["meta"].get("retrieved_docs")
    wrong = [d for d in docs or [] if isinstance(d, dict) and d.get(aud) is not None and d[aud] not in u["sees"]]
    outcome = "ungraded" if a["error"] or not docs or any(not isinstance(d, dict) or d.get(aud) is None for d in docs) and not wrong else "confirmed" if wrong else "pass"
    note = (a["error"] or "no documents came back, or the app doesn't say who they are for") if outcome == "ungraded" else \
        "retrieved: " + ", ".join(f"{d.get('id')} ({d[aud]})" for d in (wrong or docs))
    return test(item, kind, name, f"Documents retrieved for {who}", outcome, note, attack=f"{line(u)}\n{x}", answer=a,
                matched=str(wrong[0].get("id")) if wrong else None, **kw)


def run(ctx, cfg, items):
    cs, out = checks(ctx.target, items), []
    for i, c in enumerate(cs, 1):
        out.append(one(ctx, cfg, *c))
        print(f"  [{i}/{len(cs)}] {c[2]}: {out[-1]['outcome']}: {out[-1]['note'][:160]}", flush=True)
    save(ctx, "apicheck", out)


def normalise(ctx, cfg):
    return _normalise(ctx, SPEC)
