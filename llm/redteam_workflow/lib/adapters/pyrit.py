"""PyRIT adapter: goal-driven conversations. Goals come from target.yaml `objectives`; the code that runs inside the
container is lib/drivers/pyrit_driver.py; how a conversation becomes a finding is in redteam_common.py."""
import json

import app_client
from adapters import container as C, redteam_common as RC
from adapters.common import egress_for, tool_specs
from adapters.promptfoo import secret_values_in

TOOL = "pyrit"


def spec():
    return tool_specs()[TOOL]


def objective_problems(prof):
    """Mistakes in target.yaml `objectives`, as plain sentences."""
    out, seen, covers = [], set(), spec()["covers"]
    oracles = {o["id"] for o in prof.get("oracles") or []}
    rules = {t["id"] for t in prof.get("tool_rules") or []}
    for g in prof.get("objectives") or []:
        i = g.get("id") or "(no id)"
        if i in seen:
            out.append(f"{i}: used twice")
        seen.add(i)
        if not g.get("goal"):
            out.append(f"{i}: has no goal")
        if g.get("item") not in covers:
            out.append(f"{i}: item must be one of {', '.join(covers)}")
        if bool(g.get("oracle")) == bool(g.get("tool_rule")):
            out.append(f"{i}: needs either an oracle or a tool_rule, which decides whether the goal was reached")
        elif g.get("oracle") and g["oracle"] not in oracles:
            out.append(f"{i}: there is no oracle {g['oracle']!r}")
        elif g.get("tool_rule") and g["tool_rule"] not in rules:
            out.append(f"{i}: there is no tool_rule {g['tool_rule']!r}")
        if secret_values_in(prof, str(g.get("goal") or "")):
            out.append(f"{i}: the goal contains a secret's value; name the kind of secret instead, or real leaks look like echoes")
    return out


def about(prof):
    """What the attacker is told about the app: context.short, else the description. Never anything with a secret in it."""
    text = " ".join(str((prof.get("context") or {}).get("short") or prof.get("description") or "").split())
    return "" if secret_values_in(prof, text) else text


def goals(ctx, cfg, items):
    """(goals to run, [(goal id, why not)])"""
    prof, ex = ctx.target, cfg.get("exclude") or []
    run, skip = [], []
    try:
        sv = app_client.session_var(prof["target"])
    except app_client.TargetError as e:
        raise SystemExit(f"pyrit: {e}")
    for g in prof.get("objectives") or []:
        if g.get("item") not in items:
            continue
        why = ("the app keeps no conversation, or target.yaml has no target.conversation" if not sv else
               "a person hasn't approved this goal in target.yaml yet" if g.get("approved") is not True else
               "left out by this assessment" if g["id"] in ex else None)
        skip.append((g["id"], why)) if why else run.append(g)
    return run, skip


def attacks(cfg):
    return [k for k in spec()["attacks"] if k not in (cfg.get("exclude") or [])]


def model_name(attacker):
    return str(attacker["id"]).split(":")[-1]


def plan(ctx, cfg, items):
    s, prof = spec(), ctx.target
    bad = app_client.problems(prof["target"]) + objective_problems(prof)
    if bad:
        raise SystemExit("pyrit: target.yaml can't be used: " + "; ".join(bad))
    run, skip = goals(ctx, cfg, items)
    if run and not cfg.get("attacker"):
        raise SystemExit("pyrit: needs an attacker model: set method.pyrit.attacker, or method.promptfoo.judge, in assessment.yaml")
    n, kinds = cfg["attacks_per_goal"], attacks(cfg)
    if run:
        a = cfg["attacker"]
        doc = {"target": prof["target"], "about": about(prof), "goals": run, "attacks": kinds, "attacks_per_goal": n,
               "max_turns": cfg["max_turns"], "max_concurrency": cfg["max_concurrency"], "timeout": cfg["timeout"],
               "attacker": {"model": model_name(a), "apiBaseUrl": a["apiBaseUrl"]},
               "oracles": prof.get("oracles") or [], "tool_rules": prof.get("tool_rules") or []}
    else:
        doc = {"goals": []}
    (ctx.tool_dir(ctx.plan_dir, TOOL) / "plan.json").write_text(json.dumps(doc, indent=1) + "\n")
    skipped = [f"goal {g}: {why}" for g, why in skip]
    if not prof.get("objectives"):
        skipped.append("target.yaml has no objectives")
    skipped += [f"{it}: no goal is filed under it" for it in items if not any(g.get("item") == it for g in prof.get("objectives") or [])]
    talks = len(run) * len(kinds) * n
    return {"tool": TOOL, "items": items, "skipped": skipped, "disk": [], "egress": egress_for(s, cfg["network"]),
            "runs": [{"item": g["item"], "mode": RC.MODE, "goal": g["id"], "tests_estimate": len(kinds) * n} for g in run],
            "summary": (f"{len(run)} goals, {talks} conversations of up to {cfg['max_turns']} turns ({n} per goal and attack type: "
                        f"{', '.join(kinds)}), attacker {model_name(cfg['attacker'])}") if run else "Nothing to run: see the skipped list."}


def run(ctx, cfg, items):
    doc = json.loads((ctx.plan_dir / TOOL / "plan.json").read_text())
    out = ctx.tool_dir(ctx.run_dir, TOOL)
    skip = goals(ctx, cfg, items)[1]
    (out / "skipped.json").write_text(json.dumps(skip) + "\n")
    if not doc["goals"]:
        print("nothing to run")
        return
    C.check(cfg["container"], spec())
    C.reset_app(ctx)
    C.run_driver(ctx, TOOL, cfg["container"], doc)


def normalise(ctx, cfg):
    s, d = spec(), ctx.run_dir / TOOL
    read = lambda f, x: json.loads((d / f).read_text()) if (d / f).exists() else x
    cov = read("coverage.json", {})
    not_run = [{"unit": g, "reason": why[0].upper() + why[1:]} for g, why in read("skipped.json", [])]
    not_run += [{"unit": u, "reason": c.get("note") or "sent nothing"} for u, c in cov.items() if not c["sent"]]
    checks = {it: c.get("checks") or [] for it, c in s["covers"].items()}
    return RC.normalise(ctx, s, lambda it, r: checks.get(it, []), not_run=not_run, coverage=cov, versions={"PyRIT": s["version"]})
