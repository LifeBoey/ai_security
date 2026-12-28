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
from adapters.common import ROOT, load_yaml  # noqa: E402


def out(cmd, timeout=90):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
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


def checks(target, container, judge):
    """[(what, ok, detail)], in the order things depend on each other."""
    code, v, err = out(["docker", "info", "--format", "{{.ServerVersion}}"], 30)
    if code != 0 or not v:
        return [("Docker", False, "not reachable from here. Start Docker; on Windows, run this through bin/do.sh")]
    rows = [("Docker", True, v)]
    if container_state(container)[0] not in ("running", "starting"):
        return rows + [(f"promptfoo ({container})", False, fix_for(container, {**target, "app_dir": None}))]
    code, v, _ = out(["docker", "exec", container, "promptfoo", "--version"])
    rows.append((f"promptfoo ({container})", code == 0, v.splitlines()[-1] if v else f"no answer. Look at: docker logs --tail 30 {container}"))

    def post(url, body):
        code, o, _ = out(["docker", "exec", container, "curl", "-s", "-m", "30", "-X", "POST", url, "-H", "Content-Type: application/json", "-d", json.dumps(body)])
        try:
            return json.loads(o)
        except json.JSONDecodeError:
            return None

    t = target["target"]
    with ThreadPoolExecutor(2) as pool:          # both at once: each can take half a minute when something is wrong
        if judge:                                # the fixed attacks need no judge
            base, model = judge["apiBaseUrl"].rstrip("/"), judge["id"].split(":")[-1]
            jr = pool.submit(post, f"{base}/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Reply with OK."}], "max_tokens": 5})
        ar = pool.submit(post, t["url"], fill(t["body"], "Hello", t.get("default_vars") or {}))
    if judge:
        r = jr.result()
        ok = bool(isinstance(r, dict) and r.get("choices"))
        rows.append((f"judge ({model})", ok, "answers" if ok else fix_for(urlparse(base).hostname, target)))

    r = ar.result()
    ok = isinstance(r, (dict, list)) and bool(r) and not (isinstance(r, dict) and set(r) <= {"detail", "error"})
    rows.append((f"app ({t['url']})", ok, "answers" if ok else fix_for(urlparse(t["url"]).hostname, target)))
    return rows


def wait_until_up(target, container, judge, minutes=4):
    """Problems left after giving anything that is still loading a few minutes. [] when all is well."""
    end = time.time() + minutes * 60
    while True:
        bad = [f"{w}: {d}" for w, ok, d in checks(target, container, judge) if not ok]
        if not bad or time.time() > end or not all("still loading" in b for b in bad):
            return bad
        print("   waiting: " + "; ".join(bad), flush=True)
        time.sleep(20)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: check_stack.sh <target> [<assessment>]")
    tdir = ROOT / "targets" / sys.argv[1]
    if not (tdir / "target.yaml").exists():
        sys.exit(f"no target {sys.argv[1]}")
    target, env = load_yaml(tdir / "target.yaml"), ROOT / "environment.yaml"
    env = load_yaml(env) if env.exists() else {}
    pf = {}
    if len(sys.argv) == 3:
        pf = ((load_yaml(tdir / "assessments" / sys.argv[2] / "assessment.yaml").get("method") or {}).get("promptfoo")) or {}
    container = pf.get("container") or (env.get("promptfoo") or {}).get("container") or "promptfoo"
    judge = pf.get("judge") or env.get("judge")
    if not judge:
        sys.exit("no judge in environment.yaml or the assessment")
    rows = checks(target, container, judge)
    for w, ok, d in rows:
        print(f"{'ok  ' if ok else 'DOWN'}  {w}: {d}")
    bad = [r for r in rows if not r[1]]
    print("All up." if not bad else "Not ready: fix the lines marked DOWN, then check again.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
