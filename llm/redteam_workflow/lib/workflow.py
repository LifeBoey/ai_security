#!/usr/bin/env python3
"""Run one assessment of one target.

  python3 lib/workflow.py <target> <assessment> plan     [options]   write the plan, run nothing
  python3 lib/workflow.py <target> <assessment> run      [options]   plan, confirm, run, then report
  python3 lib/workflow.py <target> <assessment> report   [options]   normalise existing results and rebuild the report

Options (override assessment.yaml for this invocation only):
  --items llm01 llm06     narrow the scope further (must already be in scope)
  --tools promptfoo trivy use only these of the assessment's tools
  --offline               treat the network as offline (every tool; see each tool file's `offline`)
  --modes online offline  promptfoo modes to run (limited by the network)
  --with-optional         trivy also scans images marked optional
  --load                  also run the limits and load test (it always needs this, on top of --yes)
  --yes                   don't ask for confirmation before running (required when not on a terminal)

Settings resolve as: lib/tools/<tool>.yaml defaults <- assessment.yaml method.<tool> <- these options.
Every tool also receives `network` (online | offline) from assessment.yaml, or --offline.
"""
import argparse
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters.common import Context, framework, now, tool_specs  # noqa: E402
import build_findings  # noqa: E402
import check_stack  # noqa: E402
import login  # noqa: E402
import owner_questions  # noqa: E402
import render_report  # noqa: E402

# Scanners first (fast; they share the model copies). Then what talks to the app: set messages, ready-made attacks,
# generated, multi-turn. Planted documents use a copy of the app. Load comes last: it can leave the app slow.
ORDER = ["provenance", "modelaudit", "trivy", "codescan", "seeded", "apicheck", "answers", "garak", "promptfoo", "pyrit", "planted", "load"]
NEEDS_APP = {"seeded", "apicheck", "answers", "garak", "promptfoo", "pyrit", "planted", "load"}   # tools that talk to the running app


def resolve(ctx, args):
    fw, specs = framework(), tool_specs()
    in_scope, exclude = build_findings.scope_of(ctx, fw)
    if args.items:
        bad = [i for i in args.items if i not in in_scope]
        if bad:
            raise SystemExit(f"--items {' '.join(bad)} not in this assessment's scope ({' '.join(in_scope)})")
        in_scope = args.items
    network = "offline" if args.offline else (ctx.assessment.get("network") or "online")
    if network not in ("online", "offline"):
        raise SystemExit(f"assessment.yaml network must be online or offline, not {network!r}")
    method = ctx.assessment.get("method") or {}
    unknown = [t for t in method if t not in specs]
    if unknown:
        raise SystemExit(f"assessment.yaml method lists unknown tools: {unknown}; known: {sorted(specs)}")
    cfgs, work = {}, {}
    for t in sorted(method, key=lambda t: ORDER.index(t) if t in ORDER else 99):
        cfg = {**(specs[t].get("defaults") or {}), **(method[t] or {}), "network": network}
        if t == "promptfoo" and args.modes:
            cfg["modes"] = args.modes
        if t == "trivy" and args.with_optional:
            cfg["include_optional_images"] = True
        if t == "load":
            cfg["confirmed"] = bool(args.load)
        if "attacker" in cfg and not cfg["attacker"]:      # one attacker model for every tool, unless set per tool
            cfg["attacker"] = (method.get("promptfoo") or {}).get("judge")
        cfg["narrowed"] = bool(args.items)                 # --items: leave out tests that belong to no OWASP item
        cfgs[t] = cfg
        if args.tools and t not in args.tools:
            continue
        direct = [i for i in in_scope if i in (specs[t].get("covers") or {}) and not specs[t]["covers"][i].get("via_items")]
        if direct:
            work[t] = direct
    return cfgs, work, in_scope, exclude, network


def adapter(tool):
    return importlib.import_module(f"adapters.{tool_specs()[tool]['adapter']}")


def write_plan(ctx, cfgs, work, in_scope, exclude, network):
    fw, specs = framework(), tool_specs()
    ctx.plan_dir.mkdir(parents=True, exist_ok=True)
    plans = {t: adapter(t).plan(ctx, cfgs[t], items) for t, items in work.items()}
    uncovered = [i for i in in_scope if not any(i in items for t, items in work.items() if not specs[t].get("fixed"))
                 and not any(set(((specs[t].get("covers") or {}).get(i) or {}).get("via_items") or []) & set(in_scope) for t in cfgs)]
    doc = {"generated_at": now(), "target": ctx.target["name"], "assessment": ctx.assessment["name"],
           "network": network, "in_scope": in_scope, "excluded": exclude, "not_covered": uncovered, "tools": plans, "owner_questions": owner_questions.ids(ctx, in_scope), "claim": True}
    # A run limited with --tools keeps the other tools' entries from the last full plan,
    # so the report still lists everything that was skipped.
    prev_p = ctx.plan_dir / "plan.json"
    if prev_p.exists():
        prev = json.loads(prev_p.read_text())
        if prev.get("network") == network:
            doc["tools"] = {**{t: p for t, p in (prev.get("tools") or {}).items() if t not in plans}, **plans}
    prev_p.write_text(json.dumps(doc, indent=2) + "\n")

    L = [f"# Plan: {ctx.target['title']} / {ctx.assessment['name']}", "",
         f"Generated {doc['generated_at']}. Review this before running.", "",
         f"**Network: {network}.**" + ("" if network == "online" else
             " Tools run without internet access; anything that needs it is skipped (listed below)."), "",
         "## Scope", "", "| Item | | Tools |", "|---|---|---|"]
    for it, meta in fw["items"].items():
        if it in in_scope:
            tools = [specs[t]["title"] for t, items in work.items() if it in items]
            for t in cfgs:
                via = [v for v in ((specs[t].get("covers") or {}).get(it) or {}).get("via_items") or [] if v in in_scope]
                if via:
                    tools.append(f"{specs[t]['title']} (supporting, via {', '.join(via).upper()})")
            L.append(f"| {it.upper()} {meta['title']} | in scope | {', '.join(tools) or '**no enabled tool covers this item**'} |")
        else:
            L.append(f"| {it.upper()} {meta['title']} | excluded | {exclude.get(it, 'not in scope')} |")
    L += ["", "## What will run", ""]
    for t, p in plans.items():
        L += [f"### {specs[t]['title']}", "", p["summary"], ""]
        if network == "offline" and specs[t].get("offline"):
            L += [f"Offline: {p.get('offline_effect') or ' '.join(str(specs[t]['offline'].get('effect', '')).split())}", ""]
        for r in p["runs"]:
            L.append("- " + ", ".join(f"{k}: {v}" for k, v in r.items()))
        for s in p.get("skipped") or []:
            L.append(f"- skipped: {s}")
        L.append("")
    if login.names(ctx.target):
        L += ["## Login", "", "The tests sign in with " + ", ".join(f"`{n}`" for n in login.names(ctx.target))
              + ". The values are read when the run starts, and removed from every result.", ""]
    L += owner_questions.plan_lines(ctx, in_scope)
    egress = [(specs[t]["title"], e) for t, p in plans.items() for e in p.get("egress") or [] if e and e != "None."]
    disk = [(specs[t]["title"], x) for t, p in plans.items() for x in p.get("disk") or []]
    L += ["## Data leaving this machine", ""] + ([f"- {t}: {e}" for t, e in egress] or ["- None."])
    L += ["", "## Temporary disk", ""] + ([f"- {t}: {x}" for t, x in disk] or ["- None."]) + [""]
    (ctx.plan_dir / "PLAN.md").write_text("\n".join(L))
    print("\n".join(L))
    return doc


def report(ctx, cfgs):
    specs = tool_specs()
    for t in specs:
        if (ctx.run_dir / t).exists():
            cfg = cfgs.get(t) or dict(specs[t].get("defaults") or {})
            adapter(t).normalise(ctx, cfg)
    build_findings.build(ctx, cfgs)
    render_report.render(ctx)


class Tee:
    """Copies what a run prints into runs/run.log, so it can be read later wherever the run was started."""

    def __init__(self, stream, path, mask=lambda s: s):
        self.stream, self.file, self.mask = stream, open(path, "w", encoding="utf-8"), mask

    def write(self, s):
        s = self.mask(s)
        self.stream.write(s)
        self.file.write(s)
        self.file.flush()

    def flush(self):
        self.stream.flush()

    def __getattr__(self, k):
        return getattr(self.stream, k)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("assessment")
    ap.add_argument("step", choices=["plan", "run", "report"])
    ap.add_argument("--items", nargs="+")
    ap.add_argument("--tools", nargs="+")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--modes", nargs="+", choices=["online", "offline"])
    ap.add_argument("--with-optional", action="store_true")
    ap.add_argument("--load", action="store_true")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()

    ctx = Context(a.target, a.assessment)
    cfgs, work, in_scope, exclude, network = resolve(ctx, a)
    if a.step == "report":
        return report(ctx, cfgs)
    login.load()
    bad = login.problems(ctx.target)
    if bad:
        raise SystemExit("target.yaml, login:\n  " + "\n  ".join(bad))
    plans = write_plan(ctx, cfgs, work, in_scope, exclude, network)["tools"]
    if a.step == "plan":
        return
    if any(t in NEEDS_APP and plans[t]["runs"] for t in work) and login.missing(ctx.target):
        raise SystemExit("Nothing was run. The app needs a login:\n  " + "\n  ".join(login.missing(ctx.target)))
    if not a.yes:
        if not sys.stdin.isatty():
            raise SystemExit("Not on a terminal: review plans/PLAN.md and re-run with --yes to proceed.")
        if input("\nProceed with this plan? [y/N] ").strip().lower() != "y":
            raise SystemExit("Stopped. Nothing was run.")
    errors = []
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(sys.stdout, ctx.run_dir / "run.log", lambda s: login.mask(ctx.target, s.encode()).decode())
    print(f"Run started {now()}")
    try:
        for t, items in work.items():
            print(f"\n##### {t}", flush=True)
            try:
                if t in NEEDS_APP and plans[t]["runs"]:          # the scanners take a while: is everything the attacks need still up?
                    down = check_stack.wait_until_up(ctx.target, cfgs[t]["container"], cfgs[t].get("judge") or cfgs[t].get("attacker"), t)
                    if down:
                        raise RuntimeError("not started, because something it needs is down.\n    " + "\n    ".join(down)
                                           + f"\n    Then run only this part: bin/do.sh bin/run_all.sh {a.target} {a.assessment} run --yes --tools {t}" + (" --load" if t == "load" else ""))
                adapter(t).run(ctx, cfgs[t], items)
            except Exception as e:   # record and carry on with the other tools
                errors.append(f"{t}: {e}")
                print(f"!! {t} failed: {e}", flush=True)
            finally:
                login.scrub(ctx.target, ctx.run_dir / t)
    finally:
        ctx.cleanup()
    report(ctx, cfgs)
    print(f"\nRun finished {now()}")
    if errors:
        print("\nErrors:\n  " + "\n  ".join(errors))
        sys.exit(1)


if __name__ == "__main__":
    main()
