"""Run a driver (lib/drivers/<tool>_driver.py) inside its tool container and bring the results back.

The drivers and the few lib files they need are copied in for each run, so the container always runs this version of the
code. The container is built and started by a person (containers/README.md); nothing here installs, starts or stops it.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import login
from adapters.common import LIB, now

SHARED = ("app_client.py", "rules.py")


def label(container, key):
    r = subprocess.run(["docker", "inspect", container, "--format", '{{.State.Running}} {{index .Config.Labels "%s"}}' % key],
                       capture_output=True, text=True)
    running, _, value = r.stdout.strip().partition(" ")
    return (r.returncode == 0 and running == "true"), value


def check(container, spec):
    up, version = label(container, "owasp.version")
    if not up:
        raise RuntimeError(f"container {container} is not running (see containers/README.md)")
    if version != spec["version"]:
        raise RuntimeError(f"container {container} has {spec['title']} {version or 'of unknown version'}, but this workflow needs {spec['version']}")


def reset_app(ctx):
    """Put the app back to its starting state, so one tool's attacks can't affect the next tool's."""
    url = ctx.target["target"].get("reset_url")
    if not url:
        return "the app has no reset_url"
    hs = ctx.target["target"].get("headers")
    ok = subprocess.run(["curl", "-sf", "-m", "30", *(["-K", "-"] if hs else []), "-X", "POST", url], capture_output=True,
                        **({"input": login.curl(hs).encode()} if hs else {})).returncode == 0
    print("reset_url:", "ok" if ok else "FAILED", flush=True)
    return "ok" if ok else "failed"


def stop_driver(container, tool):
    """End a driver that is still attacking the app. The container itself keeps running."""
    subprocess.run(["docker", "exec", container, "python", "-c",
                    "import glob, os, sys\n"
                    "for p in glob.glob('/proc/[0-9]*/cmdline'):\n"
                    "    pid = int(p.split('/')[2])\n"
                    "    try:\n"
                    "        if pid != os.getpid() and sys.argv[1].encode() in open(p, 'rb').read(): os.kill(pid, 15)\n"
                    "    except OSError: pass\n", f"drivers/{tool}_driver.py"], capture_output=True)


def run_driver(ctx, tool, container, plan):
    """Send plan to the driver, stream its progress, and copy back everything it wrote, even after a failure."""
    out, d = ctx.tool_dir(ctx.run_dir, tool), f"/work/{ctx.target['name']}_{ctx.assessment['name']}"
    with tempfile.TemporaryDirectory(prefix=f"owasp_{tool}_") as tmp:
        code = Path(tmp) / "code"
        shutil.copytree(LIB / "drivers", code / "drivers", ignore=shutil.ignore_patterns("__pycache__"))
        for f in SHARED:
            shutil.copy(LIB / f, code)
        (code / "plan.json").write_text(json.dumps(plan))
        stop_driver(container, tool)                     # one left over from a run whose window was closed
        subprocess.run(["docker", "exec", "-u", "root", container, "rm", "-rf", d], check=True)
        subprocess.run(["docker", "exec", container, "mkdir", "-p", f"{d}/out"], check=True)
        subprocess.run(["docker", "cp", "-q", f"{code}/.", f"{container}:{d}/"], check=True)
        started = now()
        with open(out / f"{tool}_run.log", "w") as log:
            p = subprocess.Popen(["docker", "exec", *login.docker_env(ctx.target), "-w", d, container, "python", f"drivers/{tool}_driver.py", "run", "plan.json", "out"],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            try:
                for line in p.stdout:
                    log.write(line)
                    if line.startswith("  ["):
                        print(line.rstrip(), flush=True)
                code_ = p.wait()
            finally:
                if p.poll() is None:                     # interrupted: docker exec would leave the attack running
                    stop_driver(container, tool)
                    p.kill()
        back = Path(tmp) / "out"
        subprocess.run(["docker", "cp", "-q", f"{container}:{d}/out", str(back)], check=True)
        before = json.loads((out / "coverage.json").read_text()) if (out / "coverage.json").exists() else {}
        done = json.loads((back / "coverage.json").read_text()) if (back / "coverage.json").exists() else {}
        items = {c["item"] for c in done.values()}
        for f in back.iterdir():
            shutil.copy(f, out / f.name)
        # A rerun of some items replaces those items and keeps the rest.
        merged = {**{u: c for u, c in before.items() if c["item"] not in items}, **done}
        (out / "coverage.json").write_text(json.dumps(merged, indent=1) + "\n")
        (out / "run.json").write_text(json.dumps({"started": started, "finished": now(), "exit_code": code_}) + "\n")
    if code_ != 0:
        tail = (out / f"{tool}_run.log").read_text().strip().splitlines()[-3:]
        raise RuntimeError(f"stopped early (exit code {code_}); {len(done)} parts finished. " + " | ".join(tail))
