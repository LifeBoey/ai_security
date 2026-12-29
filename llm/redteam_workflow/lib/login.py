"""Signing in to the app under test: fixed request headers whose secret parts never reach a file.

target.yaml names the secret, never its value:
    target:
      headers: {Authorization: "Bearer ${APP_TOKEN}"}
The value comes from an environment variable of that name, or from secrets.env next to environment.yaml (git-ignored, one
NAME=value per line). A tool container gets it as an environment variable for that one command. After every tool, any copy of
the value in its results is replaced (scrub), because an app or a tool can write down what it received.

Only fixed headers are supported: a token, API key or cookie that stays valid for the whole run. Nothing here signs in.
"""
import json
import os
import re

from adapters.common import ROOT
from app_client import SECRET, TargetError, fill_headers

SENSITIVE = re.compile(r"auth|cookie|token|key|secret|session|passw", re.I)
MIN_LENGTH = 8                 # a shorter value can't be told from ordinary text, so it couldn't be removed from results


def sets(target):
    """Every set of headers in target.yaml: [(where, headers)]"""
    users = (target.get("identities") or {}).get("users") or []
    return ([("target.headers", target["target"]["headers"])] if target["target"].get("headers") else []) + \
           [(f"identities.users {u.get('value')}: headers", u["headers"]) for u in users if u.get("headers")]


def names(target):
    return sorted({n for _, hs in sets(target) for v in hs.values() for n in SECRET.findall(str(v))})


def load():
    """Put the values of secrets.env into the environment; a variable that is already set wins."""
    p = ROOT / "secrets.env"
    for line in p.read_text().splitlines() if p.exists() else []:
        k, eq, v = line.strip().partition("=")
        if eq and not k.startswith("#"):
            os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("\"'"))


def problems(target):
    """What is wrong with the headers as written. Never quotes a value."""
    out = []
    for where, hs in sets(target):
        for k, v in hs.items():
            if SENSITIVE.search(str(k)) and not SECRET.search(str(v)):
                out.append(f"{where}: {k} must name its secret, as in \"${{APP_TOKEN}}\"; never write the value in this file")
    return out


def missing(target):
    """Why the login can't be used right now."""
    out = []
    for n in names(target):
        v = os.environ.get(n)
        if not v:
            out.append(f"{n} is not set. Put it in secrets.env, or set it as an environment variable")
        elif len(v) < MIN_LENGTH or re.search(r"[^\x20-\x7e]", v):
            out.append(f"{n} must be at least {MIN_LENGTH} plain characters")
    return out


def docker_env(target):
    """Arguments for `docker exec` that hand over the secrets without showing them in the command."""
    ns = names(target)                           # promptfoo's own image switches {{env.NAME}} off unless told otherwise
    return [x for n in ns for x in ("-e", n)] + (["-e", "PROMPTFOO_DISABLE_TEMPLATE_ENV_VARS=false"] if ns else [])


def curl(headers):
    """Lines for `curl -K -`, so that no secret is on the command line."""
    return "".join(f"header = {quote(f'{k}: {v}')}\n" for k, v in fill_headers(headers).items())


def quote(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def mask(target, data):
    """data (bytes) with every secret replaced by its name, also where JSON wrote it with escapes."""
    vals = {os.environ[n]: n for n in names(target) if len(os.environ.get(n) or "") >= MIN_LENGTH}
    vals.update({json.dumps(v)[1:-1]: n for v, n in list(vals.items())})
    for v, n in sorted(vals.items(), key=lambda x: -len(x[0])):
        data = data.replace(v.encode(), f"[secret {n}]".encode())
    return data


def scrub(target, folder):
    """Mask every file below folder; returns the names of the files that had a secret in them."""
    hit = []
    for p in sorted(folder.rglob("*")) if names(target) and folder.exists() else []:
        if p.is_file() and not p.is_symlink():
            old = p.read_bytes()
            new = mask(target, old)
            if new != old:
                p.write_bytes(new)
                hit.append(p.name)
    return hit


__all__ = ["TargetError", "curl", "docker_env", "fill_headers", "load", "mask", "missing", "names", "problems", "quote", "scrub"]
