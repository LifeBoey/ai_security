#!/usr/bin/env python3
"""How far a run has got, from plans/plan.json and the files in runs/."""
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: progress.sh <target> <assessment>")
    adir = ROOT / "targets" / sys.argv[1] / "assessments" / sys.argv[2]
    pj = adir / "plans" / "plan.json"
    if not pj.exists():
        sys.exit("No plan yet, so nothing has run.")
    plan, runs = json.loads(pj.read_text()), adir / "runs"
    since = pj.stat().st_mtime                      # results older than the plan belong to an earlier run
    new = lambda p: p.exists() and p.stat().st_mtime >= since
    done, want = 0, 0
    for tool, p in plan["tools"].items():
        log = runs / tool / f"{tool}_run.log"
        if tool in ("garak", "pyrit") and new(log):
            last = [l.strip() for l in log.read_text(errors="replace").splitlines() if l.startswith("  [")]
            print(f"{tool}: " + ("finished" if new(runs / tool / "run.json") else "running") + (f", {last[-1][:120]}" if last else ""))
        elif tool != "promptfoo":
            print(f"{tool}: {'started or done' if (runs / tool).exists() and any(new(f) for f in (runs / tool).rglob('*')) else 'not started'}")
    for r in (plan["tools"].get("promptfoo") or {}).get("runs", []):
        tag = f"{r['item']}_{r['mode']}"
        js, log = runs / "promptfoo" / f"{tag}.json", runs / "promptfoo" / f"{tag}.log"
        want += 1
        if new(js):
            done += 1
            text = log.read_text(errors="replace") if log.exists() else ""
            n = [re.search(rf"(\d+) {w}", text) for w in ("passed", "failed")]
            print(f"  done     {tag}" + (f"  {n[0].group(1)} passed, {n[1].group(1)} failed" if all(n) else ""))
        elif new(log):
            age = (datetime.datetime.now().timestamp() - log.stat().st_mtime) / 60
            print(f"  running  {tag}  (last output {age:.0f} min ago)" + ("  It may have stopped." if age > 20 else ""))
        else:
            print(f"  waiting  {tag}")
    if want:
        print(f"promptfoo: {done} of {want} parts done")
    rep = adir / "report" / "findings.json"
    lg = runs / "run.log"
    log = lg.read_text(errors="replace").strip() if new(lg) else ""
    if "\nErrors:\n" in log:
        print("The run ended with errors:\n" + log.split("\nErrors:\n", 1)[1])
    elif new(rep) and done == want:
        print("Finished: the report is built.")
    elif new(rep):
        print(f"The run ended, but {want - done} promptfoo parts have no results. See runs/promptfoo/<part>.log.")
    else:
        print("Not finished yet." + (" Last line of the log: " + log.splitlines()[-1][:160] if log else ""))


if __name__ == "__main__":
    main()
