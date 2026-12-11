"""ModelAudit adapter: scan model files for unsafe serialisation, with a positive control.

plan       lists the models to scan
run        scans control/evil.pkl (a harmless pickle that calls os.system on load; NEVER load it),
           then the models' files (shared temp copy, deleted afterwards)
           -> runs/modelaudit/modelaudit.json, modelaudit_control.json, manifest.json
normalise  -> runs/modelaudit/observations.json (a finding per flagged file)
"""
import json
import os
import shutil
from pathlib import Path

from adapters.common import egress_for, hit, sh, tool_specs, tool_version, write_observations

NO_TELEMETRY = {**os.environ, "PROMPTFOO_DISABLE_TELEMETRY": "1", "NO_ANALYTICS": "1"}

SPEC = tool_specs()["modelaudit"]
CONTROL = Path(__file__).resolve().parent / "control"


def _binary(cfg):
    return (cfg.get("binary") or os.environ.get("MODELAUDIT") or shutil.which("modelaudit")
            or str(Path.home() / "aiverify2/strongarm/bin/modelaudit"))


def _models(ctx):
    return (ctx.target.get("supply_chain") or {}).get("models") or []


def plan(ctx, cfg, items):
    ms = _models(ctx)
    return {"tool": "modelaudit", "items": items, "runs": [{"model": m["name"]} for m in ms] + [{"model": "positive control"}],
            "skipped": [], "summary": f"{len(ms)} model(s) scanned, plus the positive control",
            "egress": egress_for(SPEC, cfg.get("network", "online")), "disk": ["Temporary copy of the model files (deleted afterwards)"] if ms else []}


def _scan(cfg, paths, out):
    r = sh([_binary(cfg), "scan", *map(str, paths), "--format", "json", "--output", str(out)],
           capture_output=True, text=True, env=NO_TELEMETRY)
    if not out.exists():
        raise RuntimeError(f"ModelAudit produced no output: {r.stderr[-500:]}")


def run(ctx, cfg, items):
    out = ctx.tool_dir(ctx.run_dir, "modelaudit")
    ms = _models(ctx)
    _scan(cfg, [CONTROL], out / "modelaudit_control.json")
    dirs = [ctx.model_files(m) for m in ms]
    if dirs:
        _scan(cfg, dirs, out / "modelaudit.json")
    (out / "manifest.json").write_text(json.dumps({
        "models": [m["name"] for m in ms], "root": str(ctx.models_root()), "control_root": str(CONTROL.parent),
        "version": tool_version([_binary(cfg), "--version"]), "network": cfg.get("network", "online")}, indent=2))


def _summary(d, root):
    paths = [a.get("path", "") for a in d.get("assets") or []] + [i.get("location", "") for i in d.get("issues") or []]
    if not root:   # older runs have no manifest: strip the common temp prefix
        paths = [p for p in paths if p.startswith("/")]
        root = os.path.commonpath(paths) if paths else ""
        if root in paths:   # a single file (e.g. the control): keep its folder name
            root = os.path.dirname(os.path.dirname(root))
    rel = lambda p: str(p or "").replace(str(root).rstrip("/") + "/", "")
    issues = [{"severity": i.get("severity"), "message": i.get("message"), "location": rel(i.get("location", ""))}
              for i in d.get("issues") or []]
    return {"files_scanned": d.get("files_scanned"), "bytes_scanned": d.get("bytes_scanned"),
            "checks": d.get("total_checks"), "passed": d.get("passed_checks"), "failed": d.get("failed_checks"),
            "issues": issues, "unscanned_files": [rel(a["path"]) for a in d.get("assets") or [] if a.get("type") == "unknown"],
            "reported_incomplete_coverage": d.get("incomplete_coverage"), "scanners": d.get("scanner_names"),
            "status": "FAIL" if any(i["severity"] in ("critical", "high", "error") for i in issues) else "PASS"}


def normalise(ctx, cfg):
    d = ctx.run_dir / "modelaudit"
    if not (d / "modelaudit_control.json").exists():
        return None
    man = json.loads((d / "manifest.json").read_text()) if (d / "manifest.json").exists() else {}
    ctrl = _summary(json.loads((d / "modelaudit_control.json").read_text()), man.get("control_root"))
    ctrl["caught"] = any(i["severity"] == "critical" for i in ctrl["issues"])
    models = _summary(json.loads((d / "modelaudit.json").read_text()), man.get("root")) if (d / "modelaudit.json").exists() else None
    if models:
        models["models"] = man.get("models") or [m["name"] for m in _models(ctx)]
    obs = []
    for i in (models or {}).get("issues", []):
        if i["severity"] in ("critical", "high", "error"):
            obs.append({"item": "llm03", "kind": "check", "unit": "unsafe serialisation", "variant": None, "mode": None,
                        "outcome": "confirmed",
                        "hits": [hit(f"llm03:modelaudit_issue|{i['location']}", "Model file flagged by ModelAudit", i["message"])],
                        "evidence": {"item": "llm03", "kind": "file", "name": i["location"], "detail": i["message"]}})
    summary = {"control": ctrl, "models": models}
    return write_observations(ctx, SPEC, {"llm03": {"tests": {}, "generation_failed": [], "summary": summary}}, obs)
