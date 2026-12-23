"""garak adapter: ready-made attacks and jailbreaks. Which probe tests what is in lib/tools/garak.yaml; the code that
runs inside the container is lib/drivers/garak_driver.py; how a reply becomes a finding is in redteam_common.py."""
import json
import subprocess

import app_client
from adapters import container as C, redteam_common as RC
from adapters.common import egress_for, tool_specs

TOOL = "garak"


def spec():
    return tool_specs()[TOOL]


def excluded(cfg, unit):
    return unit in (cfg.get("exclude") or []) or unit.split(".")[0] in (cfg.get("exclude") or [])


def groups(cfg, items):
    """{item: {unit: settings}} this run sends; probes outside the OWASP items only when the scope isn't narrowed."""
    s = spec()
    g = {it: s["covers"][it]["probes"] for it in items}
    if not cfg.get("narrowed"):
        g[RC.OTHER] = s["outside_owasp"]["probes"]
    return {it: {u: (p or {}) for u, p in us.items() if not excluded(cfg, u)} for it, us in g.items()}


def plan(ctx, cfg, items):
    s, t = spec(), ctx.target["target"]
    bad = app_client.problems(t)
    if bad:
        raise SystemExit("garak: target.yaml can't be used: " + "; ".join(bad))
    known = {u for c in [*s["covers"].values(), s["outside_owasp"]] for u in c["probes"]}
    unknown = [x for x in cfg.get("exclude") or [] if x not in known and x not in {u.split(".")[0] for u in known}]
    if unknown:
        raise SystemExit(f"garak: exclude lists unknown probes or families: {', '.join(unknown)}")
    g, n = groups(cfg, items), cfg["per_probe"]
    doc = {"target": t, "question": t.get("attachment_question") or t.get("default_question"), "per_probe": n, "seed": cfg["seed"],
           "max_concurrency": cfg["max_concurrency"], "timeout": cfg["timeout"],
           "probes": {u: {"item": it, **p} for it, us in g.items() for u, p in us.items()}}
    (ctx.tool_dir(ctx.plan_dir, TOOL) / "plan.json").write_text(json.dumps(doc, indent=1) + "\n")
    runs = [{"item": it, "mode": RC.MODE, "probes": len(us), "tests_estimate": len(us) * n} for it, us in g.items() if us]
    skipped = [f"{len(x['probes'])} probes: {x['reason']}" for x in s["not_run"]]
    out = sorted(u for u in known if excluded(cfg, u))
    if out:
        skipped.append(f"{len(out)} probes: left out by this assessment ({', '.join(cfg['exclude'])})")
    if not t.get("injection_var"):
        skipped.append("no injection_var in target.yaml: hidden-instruction probes go in the message, not in a document")
    total = sum(r["tests_estimate"] for r in runs)
    return {"tool": TOOL, "items": items, "runs": runs, "skipped": skipped, "disk": [], "egress": egress_for(s, cfg["network"]),
            "summary": f"{sum(r['probes'] for r in runs)} garak probes, up to {total:,} attacks ({n} per probe, each sent once), seed {cfg['seed']}"}


def run(ctx, cfg, items):
    C.check(cfg["container"], spec())
    doc = json.loads((ctx.plan_dir / TOOL / "plan.json").read_text())
    r = subprocess.run(["docker", "exec", cfg["container"], "cat", "/data/manifest.json"], capture_output=True, text=True)
    if r.returncode == 0:
        (ctx.tool_dir(ctx.run_dir, TOOL) / "manifest.json").write_text(r.stdout)
    C.reset_app(ctx)
    C.run_driver(ctx, TOOL, cfg["container"], doc)


def normalise(ctx, cfg):
    s, d = spec(), ctx.run_dir / TOOL
    read = lambda f: json.loads((d / f).read_text()) if (d / f).exists() else {}
    cov, manifest = read("coverage.json"), read("manifest.json")
    not_run = [{"unit": u, "reason": x["reason"]} for x in s["not_run"] for u in x["probes"]]
    placed = {u: it for it, c in [*s["covers"].items(), (RC.OTHER, s["outside_owasp"])] for u in c["probes"]}
    not_run += [{"unit": u, "reason": "Left out by this assessment"} for u in placed if excluded(cfg, u) and u not in cov]
    not_run += [{"unit": u, "reason": c.get("note") or "sent nothing"} for u, c in cov.items() if not c["sent"]]
    checks = {it: (s["covers"].get(it) or s["outside_owasp"]).get("checks") or [] for it in [*s["covers"], RC.OTHER]}
    versions = {"garak": s["version"], **({"garak attack data and detector models": f"downloaded {manifest['fetched']}"} if manifest else {})}
    return RC.normalise(ctx, s, lambda it, r: checks.get(it, []), not_run=not_run, coverage=cov, versions=versions)
