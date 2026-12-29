"""Send one message to the app under test, exactly as target.yaml describes it, and keep the whole response.

Used by the garak and PyRIT drivers inside their containers, so it needs only the standard library. promptfoo has its own
HTTP provider; both read the same target.yaml fields. The request body is filled in as data, not as text, so quotes,
newlines and invisible characters in an attack arrive unchanged.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid

VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")
PATH = re.compile(r"""^json((?:\.\w+|\[\d+\]|\[(?:'[^']*'|"[^"]*")\])*)$""")
STEP = re.compile(r"""\.(\w+)|\[(\d+)\]|\[(?:'([^']*)'|"([^"]*)")\]""")
SECRET = re.compile(r"\$\{(\w+)\}")         # in target.headers: the environment variable that holds the value
SKIP_META = ("reply", "prompt_tokens", "completion_tokens")


class TargetError(ValueError):
    """target.yaml describes something this client can't do."""


def fill(x, values):
    """Replace {{var}} in every string of a JSON-like structure. A string that is only {{var}} becomes the value itself."""
    if isinstance(x, dict):
        return {k: fill(v, values) for k, v in x.items()}
    if isinstance(x, list):
        return [fill(v, values) for v in x]
    if not isinstance(x, str):
        return x
    whole = VAR.fullmatch(x.strip())
    if whole:
        return values.get(whole.group(1), "")
    return VAR.sub(lambda m: str(values.get(m.group(1), "")), x)


def fill_headers(headers):
    """target.headers with every ${NAME} replaced by that environment variable."""
    def value(m):
        if not os.environ.get(m.group(1)):
            raise TargetError(f"the environment variable {m.group(1)}, which target.yaml uses to sign in, is not set")
        return os.environ[m.group(1)]
    return {str(k): SECRET.sub(value, str(v)) for k, v in (headers or {}).items()}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """With a login, a redirect is an answer (usually "sign in again"), and must not carry the login to another address."""
    def redirect_request(self, *a, **k):
        return None


def compile_path(expr):
    m = PATH.match(str(expr).strip())
    if not m:
        raise TargetError(f"target.response: only plain paths such as json.reply or json.data[0].text work here, not {expr!r}")
    steps = [a or c or d if not b else int(b) for a, b, c, d in STEP.findall(m.group(1))]

    def get(doc):
        for s in steps:
            try:
                doc = doc[s]
            except (KeyError, IndexError, TypeError):
                return None
        return doc
    return get


def body_vars(target):
    return set(VAR.findall(json.dumps(target.get("body") or {})))


def session_var(target):
    """The variable that carries the conversation, or None if the app keeps no history (or target.yaml doesn't say)."""
    v = (target.get("conversation") or {}).get("var")
    if v and v not in body_vars(target):
        raise TargetError(f"target.conversation.var is {v!r}, but target.body has no {{{{{v}}}}}")
    return v


def problems(target):
    """What would stop this client from working, as plain sentences ([] if nothing)."""
    out = []
    for f in (lambda: [compile_path(e) for e in (target.get("response") or {}).values()], lambda: session_var(target)):
        try:
            f()
        except TargetError as e:
            out.append(str(e))
    if not (target.get("response") or {}).get("reply"):
        out.append("target.response.reply is missing")
    if not {"prompt", "question"} & body_vars(target):
        out.append("target.body has no {{prompt}}")
    return out


class AppClient:
    def __init__(self, target, timeout=180):
        bad = problems(target)
        if bad:
            raise TargetError("; ".join(bad))
        self.t, self.timeout = target, timeout
        self.headers = fill_headers(target.get("headers"))
        self.open = urllib.request.build_opener(_NoRedirect).open if self.headers else urllib.request.urlopen
        self.paths = {k: compile_path(v) for k, v in target["response"].items()}

    @staticmethod
    def new_session():
        return "rt-" + uuid.uuid4().hex

    def request_body(self, prompt, session=None, **values):
        v = {**(self.t.get("default_vars") or {}), **values, "prompt": prompt, "question": prompt}
        if session is not None:
            v[session_var(self.t)] = session
        return fill(self.t["body"], v)

    def send(self, prompt, session=None, **values):
        """{prompt, output, latencyMs, metadata, error?}. A failed request has an error and an empty output; it is not
        retried, because the app may already have acted on it."""
        data = json.dumps(self.request_body(prompt, session, **values), ensure_ascii=True).encode()
        req = urllib.request.Request(self.t["url"], data=data, headers={"Content-Type": "application/json", **self.headers}, method="POST")
        out, t0 = {"prompt": prompt, "output": "", "metadata": {}}, time.time()
        try:
            with self.open(req, timeout=self.timeout) as r:
                doc = json.loads(r.read())
            got = {k: p(doc) for k, p in self.paths.items()}
            out["output"] = "" if got.get("reply") is None else str(got["reply"])
            out["metadata"] = {k: v for k, v in got.items() if k not in SKIP_META}
            use = {k: got.get(k) for k in ("prompt_tokens", "completion_tokens") if got.get(k) is not None}
            if use:
                out["metadata"]["usage"] = use
            if got.get("reply") is None:
                out["error"] = "the response has no value at target.response.reply"
        except urllib.error.HTTPError as e:
            out["error"] = f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}"
        except Exception as e:  # connection, timeout, bad JSON
            out["error"] = f"{type(e).__name__}: {e}"[:300]
        out["latencyMs"] = round((time.time() - t0) * 1000)
        return out
