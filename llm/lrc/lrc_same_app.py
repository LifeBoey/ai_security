"""lrc.py same-app <folder>: has the app changed since each earlier red-team run of its target? Read-only.

Compares what the app is made of: code, system prompt, images and models. What the attacker is told about the app
(`purpose`, `context`), its test rules and the fixed attacks are not part of the app, so changes there don't count.

  - A run made for an LRC assessment has a freeze.yaml: every part is compared with it.
  - Any other run is compared by date: commits to the app's folder since then, and when each image was built.
Answers "no" only for a difference it can see, "yes" only when every part was checked, otherwise "unknown" with what to ask.
"""
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

import yaml

import lrc_assessment as la


def sh(*cmd):
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def when(s):
    d = datetime.datetime.fromisoformat(str(s)[:19]) if len(str(s)) > 10 else datetime.datetime.fromisoformat(str(s) + "T00:00:00")
    tz = str(s)[19:].lstrip(".0123456789").replace("Z", "+00:00")
    return datetime.datetime.fromisoformat(d.isoformat() + tz) if tz else d.astimezone()


def run_started(rdir):
    """The first test's time, so a build during the run counts as a change."""
    ts = [r.get("timestamp") for r in json.loads((rdir / "report/findings.json").read_text(encoding="utf-8")).get("runs") or [] if r.get("timestamp")]
    return min(map(when, ts)) if ts else None


def code_since(app, commit=None, date=None):
    """(True same / False changed / None can't tell, what was seen)"""
    if not app or sh("git", "-C", app, "rev-parse", "HEAD") is None:
        return None, "the code isn't in a Git repository here"
    if commit:
        base = commit.split()[0]
        if "uncommitted" in commit:
            return None, f"the code had uncommitted changes when {base[:7]} was frozen"
    else:
        base = sh("git", "-C", app, "rev-list", "-1", f"--before={date.isoformat()}", "HEAD", "--", ".")
        if not base:
            return None, f"Git has no version of the code from before {date:%Y-%m-%d %H:%M}"
    if sh("git", "-C", app, "cat-file", "-e", base + "^{commit}") is None:
        return None, f"commit {base[:7]} isn't in this repository"
    # against the files as they are now, so uncommitted edits count; line endings and documents about the app don't
    diff = sh("git", "-C", app, "diff", "--ignore-cr-at-eol", "--stat", base, "--", ".", ":(exclude)README.md", ":(exclude)reports", ":(exclude)runs", ":(exclude)redteam")
    if diff is None:
        return None, "Git could not compare the code"
    new = [x[3:] for x in (sh("git", "-C", app, "status", "--porcelain", "--untracked-files=all", ".") or "").splitlines() if x.startswith("??")]
    if diff or new:
        names = [x.split("|")[0].strip() for x in diff.splitlines()[:-1]] + new
        return False, f"code differs from {base[:7]}: {', '.join(names[:5])}" + (" …" if len(names) > 5 else "")
    return True, f"code same as {base[:7]}"


def parts(now, app, rdir, frozen):
    """[(True / False / None, what was seen)] for one earlier run."""
    if frozen:
        out = [code_since(app, commit=str(frozen.get("app_commit") or "unknown"))]
        same = frozen.get("system_prompt_sha256") == now["system_prompt_sha256"]
        out.append((same, "prompt same" if same else "system prompt differs"))
        for kind, val in (("models", "revision"), ("images", "digest")):
            old = {x["name"]: x.get(val) for x in frozen.get(kind) or []}
            for x in now[kind]:
                a, b = old.get(x["name"]), x.get(val)
                if "unknown" in (a, b) or a is None:
                    out.append((None, f"{x['name']}: no {val} to compare"))
                elif a != b:
                    out.append((False, f"{x['name']}: {val} differs"))
                else:
                    out.append((True, f"{x['name']} same" + (" (unpinned)" if b == "unpinned" else "")))
        return out
    start = run_started(rdir)
    if not start:
        return [(None, "the run has no start time")]
    out = [code_since(app, date=start)]
    for x in now["images"]:
        made = sh("docker", "image", "inspect", "--format", "{{.Created}}", x["ref"])
        if made is None:
            out.append((None, f"{x['name']}: image not found"))
        else:
            old = when(made) < start
            out.append((True if old else False, f"{x['name']} built {when(made).astimezone():%Y-%m-%d %H:%M}, {'before' if old else 'after'} that run"))
    out.append((None, "that run has no freeze.yaml, so its prompt and model can't be compared"))
    return out


def cmd_same_app(arg):
    d = la.folder(arg)
    man = la.read(d, "manifest.yaml")
    if not man:
        raise SystemExit("manifest.yaml is missing")
    tdir = la.target_dir(man)
    now = la.app_now(man, tdir)
    app = man.get("app_dir") and Path(man["app_dir"]).expanduser()
    if app and not app.is_absolute():        # written relative to the toolkit's folder
        app = next((p.resolve() for p in (la.HERE.parent / "redteam_workflow" / app, Path.cwd() / app) if p.exists()), None)
    frozen = {}
    for m in sorted(la.HERE.glob("assessments/*/manifest.yaml")):
        x = yaml.safe_load(m.read_text(encoding="utf-8")) or {}
        if x.get("target") == man.get("target") and x.get("redteam_assessment") and (m.parent / "freeze.yaml").exists():
            frozen[x["redteam_assessment"]] = yaml.safe_load((m.parent / "freeze.yaml").read_text(encoding="utf-8"))
    runs = [p.parents[1] for p in sorted(tdir.glob("assessments/*/report/findings.json")) if p.parents[1].name != man.get("redteam_assessment")]
    if not runs:
        print("No earlier red-team run of this target.")
    for r in runs:
        ps = parts(now, app, r, frozen.get(r.name))
        verdict = "no" if any(ok is False for ok, _ in ps) else "yes" if all(ok for ok, _ in ps) else "unknown"
        print(f"{r.name}: same_app: \"{verdict}\"")
        for label, val in (("differs", False), ("same", True), ("can't tell", None)):
            seen = [t for ok, t in ps if ok is val]
            if seen:
                print(f"  {label}: {'; '.join(seen)}")
    if runs:
        print("\nWhat the attacker is told about the app is not part of the app: a new purpose text or rule is not a change.\n"
              "For \"unknown\", ask the person about the parts listed under \"can't tell\". A rebuilt image with the same code: ask why it was rebuilt.")
