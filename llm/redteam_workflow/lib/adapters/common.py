"""Shared pieces for tool adapters.

Every adapter (lib/adapters/<tool>.py) implements the same three functions:

  plan(ctx, cfg, items)  -> dict   write what will run into ctx.plan_dir/<tool>/, return a summary
  run(ctx, cfg, items)             run the tool, write raw output into ctx.run_dir/<tool>/
  normalise(ctx, cfg)    -> dict   read the raw output, write ctx.run_dir/<tool>/observations.json

`cfg` is the tool's resolved settings (tool defaults <- assessment method <- command line).
`items` is the in-scope OWASP items this tool covers directly.

observations.json (schema owasp-llm-observations/1) is the only thing the findings builder reads:
  {schema, tool, title, source, generated_at,
   items: {<item>: {tests: {<mode>: n}, generation_failed: [], summary: {...}}},
   runs: [{item, mode, file, tests, timestamp, eval_id}],
   observations: [{item, kind: test|check|fixed, unit, variant, mode, outcome: confirmed|lead|pass|ungraded|error,
                   hits: [{key, title, matched, target_ref?}], judge: {...}?, evidence: {...},
                   lead_group: not_refused?}],
   not_run: [{unit, reason}]?, coverage: {unit: {planned, sent, graded}}?, versions: {name: version}?}
Red-team tools other than promptfoo also write evidence.tool, and may use the item "other" for tests that fit no
OWASP item. "not_refused" marks leads that only say the app didn't refuse; they are sampled for review.
"""
import datetime
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

import default_rules

LIB = Path(__file__).resolve().parent.parent
ROOT = LIB.parent
OBS_SCHEMA = "owasp-llm-observations/1"
CLIP = 900


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def clip(s, n=CLIP):
    s = str(s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def sh(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, **kw)


def tool_version(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().splitlines()[-1]
    except Exception:
        return None


def load_yaml(p):
    return yaml.safe_load(Path(p).read_text())


def framework():
    return load_yaml(LIB / "owasp.yaml")


def tool_specs():
    return {d["tool"]: d for d in (load_yaml(p) for p in sorted((LIB / "tools").glob("*.yaml")))}


class Context:
    """Everything an adapter needs about one assessment of one target."""

    def __init__(self, target, assessment):
        tdir = ROOT / "targets" / target
        self.target = default_rules.apply(load_yaml(tdir / "target.yaml"))
        self.target_dir = tdir.resolve()
        self.adir = (tdir / "assessments" / assessment).resolve()
        if not (self.adir / "assessment.yaml").exists():
            raise SystemExit(f"no assessment at {self.adir / 'assessment.yaml'}")
        self.assessment = load_yaml(self.adir / "assessment.yaml")
        self.framework = framework()
        self.plan_dir = self.adir / "plans"
        self.run_dir = self.adir / "runs"
        self.report_dir = self.adir / "report"
        self._models_tmp = None
        self._models = {}

    def resolve(self, path):
        p = Path(path)
        return p if p.is_absolute() else (self.target_dir / p).resolve()

    def tool_dir(self, base, tool):
        d = base / tool
        d.mkdir(parents=True, exist_ok=True)
        return d

    # Model files are copied once per workflow invocation and shared by the scanners that need them.
    def model_files(self, m):
        if m["name"] in self._models:
            return self._models[m["name"]]
        if self._models_tmp is None:
            self._models_tmp = Path(tempfile.mkdtemp(prefix=f"owasp_models_{self.target['name']}_"))
        dest = self._models_tmp / m["name"]
        fetch_model(m, dest, self)
        self._models[m["name"]] = dest
        return dest

    def models_root(self):
        return self._models_tmp

    def cleanup(self):
        if self._models_tmp:
            shutil.rmtree(self._models_tmp, ignore_errors=True)   # never keep model copies
            self._models_tmp, self._models = None, {}


def fetch_model(m, dest, ctx):
    """Copy a model's files into dest, dereferencing symlinks (e.g. the Hugging Face cache)."""
    src = m["source"]
    dest.mkdir(parents=True)
    if "docker_volume" in src:
        r = sh(["docker", "run", "--rm", "-v", f"{src['docker_volume']}:/src:ro", "-v", f"{dest}:/dst",
                "busybox", "sh", "-c", f"cp -rL /src/{src['path'].strip('/')}/. /dst/ && chown -R {os.getuid()}:{os.getgid()} /dst"])
    elif "container" in src:
        r = sh(["docker", "cp", "-L", f"{src['container']}:{src['path'].rstrip('/')}/.", str(dest)])
    elif "path" in src:
        shutil.copytree(ctx.resolve(src["path"]), dest, dirs_exist_ok=True, symlinks=False)
        return
    else:
        raise ValueError(f"unknown model source: {src}")
    if r.returncode != 0:
        raise RuntimeError(f"could not copy model files for {m['name']}")


def write_observations(ctx, spec, items, observations, runs=None, **extra):
    """extra: optional top-level keys, such as not_run [{unit, reason}], coverage {unit: counts}, versions {}."""
    doc = {"schema": OBS_SCHEMA, "tool": spec["tool"], "title": spec["title"], "source": spec["report_source"],
           "generated_at": now(), "items": items, "runs": runs or [], "observations": observations,
           **{k: v for k, v in extra.items() if v}}
    out = ctx.tool_dir(ctx.run_dir, spec["tool"]) / "observations.json"
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc


def egress_for(spec, network):
    """What the tool sends out in this network mode, from its tool file."""
    e = spec.get("egress") or {}
    out = e.get(network) if network in e else e.get("any")
    return [] if not out or str(out).strip().startswith("None") else [" ".join(str(out).split())]


def hit(key, title, matched, **extra):
    return {"key": key, "title": title, "matched": matched, **extra}
