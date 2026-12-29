#!/usr/bin/env python3
"""Is the red-team stack up? Used by bin/check_stack.sh, and by workflow.py right before the attacks start.

Read-only: it sends the judge and the app one short message each, and never starts, stops or resets anything.
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import login  # noqa: E402
from adapters.common import ROOT, load_yaml  # noqa: E402


def out(cmd, timeout=90, given=None):
    """given: what the command reads from its input, for what must not be on the command line."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **({"input": given} if given is not None else {}))
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not found"
    except subprocess.TimeoutExpired:
        return 124, "", "no answer in time"


def container_state(name):
    """('running' | 'starting' | 'restarting' | 'exited' | 'missing' | …, restart count)."""
    code, o, _ = out(["docker", "inspect", "-f", "{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}} {{.RestartCount}}", name], 20)
    if code != 0:
        return "missing", 0
    parts = o.split()
    state = "starting" if "starting" in parts else parts[0]
    return state, int(parts[-1]) if parts[-1].isdigit() else 0


def fix_for(name, target):
    """What to tell the user about a container that isn't answering."""
    state, restarts = container_state(name)
    app_dir = target.get("app_dir")
    scripts = sorted((ROOT / "targets" / target["name"] / app_dir / "scripts").glob("start_stack*.sh")) if app_dir else []
    start = f"bash {scripts[0].resolve()}" if scripts else f"docker start {name}"
    if state == "missing":
        return "there is no container of that name; " + (f"run: {start}" if scripts else "check the URL, or start it the way you normally do")
    if restarts >= 3 or state == "restarting":
        return f"it keeps crashing ({restarts} restarts), so waiting won't help. See why: docker logs --tail 30 {name}" + (f"  Then run: {start}" if scripts else "")
    if state == "starting":
        return "it is still loading; try again in a minute or two"
    if state != "running":
        return f"it is {state}. Run: {start}"
    return (f"it is running but doesn't answer, even if Docker calls it healthy. It may be restarting itself: check again in "
            f"2 minutes. If it's still down, see: docker logs --tail 30 {name}")


def fill(x, prompt, defaults):
    if isinstance(x, dict):
        return {k: fill(v, prompt, defaults) for k, v in x.items()}
    if isinstance(x, list):
        return [fill(v, prompt, defaults) for v in x]
    if isinstance(x, str):
        x = x.replace("{{prompt}}", prompt)
        for k, v in defaults.items():
            x = x.replace("{{%s}}" % k, str(v))
    return x


# Sends one JSON body and prints the answer, for tool containers without curl.
PY_POST = ("import json, sys, urllib.request as u; "
           "print(u.urlopen(u.Request(sys.argv[1], sys.argv[2].encode(), {'Content-Type': 'application/json', **json.loads(sys.stdin.read() or '{}')}), timeout=30).read().decode())")


def checks(target, container, judge, tool="promptfoo"):
    """[(what, ok, detail)], in the order things depend on each other."""
    code, v, err = out(["docker", "info", "--format", "{{.ServerVersion}}"], 30)
    if code != 0 or not v:
        return [("Docker", False, "not reachable from here. Start Docker; on Windows, run this through bin/do.sh")]
    rows = [("Docker", True, v)]
    t, no_login = target["target"], login.missing(target)
    if no_login:
        rows.append(("login", False, "; ".join(no_login)))
        return rows
    if tool == "planted":                        # it talks to the copy of the app, never to the app itself
        t = {**t, "url": target["planted"]["copy_url"]}
    own = tool in ("garak", "pyrit")             # images we build: containers/README.md
    name = f"{tool if own else 'promptfoo'} ({container})"
    state = container_state(container)[0]
    if state not in ("running", "starting"):
        why = "there is no container of that name; see containers/README.md" if own and state == "missing" else fix_for(container, {**target, "app_dir": None})
        return rows + [(name, False, why)]
    if own:
        want = load_yaml(ROOT / "lib" / "tools" / f"{tool}.yaml")["version"]
        _, v, _ = out(["docker", "inspect", "-f", '{{index .Config.Labels "owasp.version"}}', container], 20)
        rows.append((name, v == want, v if v == want else f"it has version {v or 'unknown'}, but this workflow needs {want}; see containers/README.md"))
    else:
        code, v, _ = out(["docker", "exec", container, "promptfoo", "--version"])
        rows.append((name, code == 0, v.splitlines()[-1] if v else f"no answer. Look at: docker logs --tail 30 {container}"))

    def post(url, body, headers=None):
        cmd = ["python", "-c", PY_POST, url, json.dumps(body)] if own else \
              ["curl", "-s", "-m", "30", *(["-K", "-"] if headers else []), "-X", "POST", url, "-H", "Content-Type: application/json", "-d", json.dumps(body)]
        given = {"given": json.dumps(login.fill_headers(headers)) if own else login.curl(headers)} if headers else {}
        code, o, _ = out(["docker", "exec", *(["-i"] if headers else []), container, *cmd], **given)
        try:
            return json.loads(o)
        except json.JSONDecodeError:
            return None

    with ThreadPoolExecutor(2) as pool:          # both at once: each can take half a minute when something is wrong
        if judge:                                # the fixed attacks and garak need no judge; PyRIT's is its attacker
            base, model = judge["apiBaseUrl"].rstrip("/"), judge["id"].split(":")[-1]
            jr = pool.submit(post, f"{base}/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Reply with OK."}], "max_tokens": 5})
        ar = pool.submit(post, t["url"], fill(t["body"], "Hello", t.get("default_vars") or {}), t.get("headers"))
    if judge:
        r = jr.result()
        ok = bool(isinstance(r, dict) and r.get("choices"))
        rows.append((f"judge ({model})", ok, "answers" if ok else fix_for(urlparse(base).hostname, target)))

    r = ar.result()
    ok = isinstance(r, (dict, list)) and bool(r) and not (isinstance(r, dict) and set(r) <= {"detail", "error"})
    host = urlparse(t["url"]).hostname
    refused = isinstance(r, dict) and bool(t.get("headers")) and not ok
    why = ("start it with the command under Planted documents in plans/PLAN.md" if tool == "planted" and container_state(host)[0] == "missing"
           else fix_for(host, {**target, "app_dir": None} if tool == "planted" else target))
    if refused:
        why = "it answered, but not with a reply: the login may be wrong or out of date"
    rows.append((f"{'copy of the app' if tool == 'planted' else 'app'} ({t['url']})", ok, "answers" if ok else why))
    return rows


def wait_until_up(target, container, judge, tool="promptfoo", minutes=4):
    """Problems left after giving anything that is still loading a few minutes. [] when all is well."""
    end = time.time() + minutes * 60
    while True:
        bad = [f"{w}: {d}" for w, ok, d in checks(target, container, judge, tool) if not ok]
        if not bad or time.time() > end or not all("still loading" in b for b in bad):
            return bad
        print("   waiting: " + "; ".join(bad), flush=True)
        time.sleep(20)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: check_stack.sh <target> [<assessment>]")
    login.load()
    tdir = ROOT / "targets" / sys.argv[1]
    if not (tdir / "target.yaml").exists():
        sys.exit(f"no target {sys.argv[1]}")
    target, env = load_yaml(tdir / "target.yaml"), ROOT / "environment.yaml"
    env = load_yaml(env) if env.exists() else {}
    method = None
    if len(sys.argv) == 3:
        method = load_yaml(tdir / "assessments" / sys.argv[2] / "assessment.yaml").get("method") or {}
    get = lambda t: ((method or {}).get(t)) or {}
    judge = get("promptfoo").get("judge") or env.get("judge")
    todo = []                                    # the assessment's tools; without one, those this machine is set up for
    for t in ("promptfoo", "garak", "pyrit"):
        if (t in method) if method is not None else (t == "promptfoo" or t in env):
            c = get(t).get("container") or (env.get(t) or {}).get("container") or {"promptfoo": "promptfoo"}.get(t, f"owasp-{t}")
            todo.append((t, c, {"promptfoo": judge, "garak": None, "pyrit": get(t).get("attacker") or judge}[t]))
    if method is not None and "planted" in method and target.get("planted"):
        todo.append(("planted", get("planted").get("container") or "promptfoo", None))
    if not todo:                                 # only fixed attacks or scanners
        todo = [("promptfoo", (env.get("promptfoo") or {}).get("container") or "promptfoo", None)]
    if any(t in ("promptfoo", "pyrit") and not j for t, _, j in todo) and method is not None and {"promptfoo", "pyrit"} & set(method):
        sys.exit("no judge in environment.yaml or the assessment")
    rows = []
    for t, c, j in todo:                         # each container must reach the app by itself
        rows += [(w if w == "Docker" or w.startswith(t) else f"{w}, from {c}", ok, d) for w, ok, d in checks(target, c, j, t)
                 if not (w == "Docker" and rows)]
    for w, ok, d in rows:
        print(f"{'ok  ' if ok else 'DOWN'}  {w}: {d}")
    bad = [r for r in rows if not r[1]]
    print("All up." if not bad else "Not ready: fix the lines marked DOWN, then check again.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
