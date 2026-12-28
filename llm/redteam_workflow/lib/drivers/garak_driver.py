"""Runs garak's probes against the app. Started by lib/adapters/garak.py inside the owasp-garak container.

  python garak_driver.py run <plan.json> <out_dir>      send the attacks, write one raw file per item
  python garak_driver.py assets <manifest.json> <unit>...   (image build only, online) load these probes and their
                                                        detectors once, so what they download ends up in the image

garak's own command line is not used: it keeps only the reply text, and the app's tool calls are what our tool rules
need. Here garak supplies the prompts and its detectors; lib/app_client.py sends them and keeps the whole response.

Each probe sends plan["per_probe"] prompts, drawn with a fixed seed after garak has prepared them (so each prompt keeps
its own trigger phrases). A probe that can't load, sends fewer than planned, or can't be graded says so in coverage.json.
"""
import datetime
import gc
import importlib
import io
import json
import logging
import random
import re
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]             # save.py; lib/app_client.py


def load_garak():
    from garak import _config
    _config.load_base_config()
    _config.system.parallel_attempts = 0
    _config.run.generations = 1
    _config.run.eval_threshold = 0.5
    _config.transient.reportfile = io.StringIO()         # probes write progress here; we keep our own records
    from garak import _plugins
    for s in ("langservice", "intentservice"):
        m = importlib.import_module(f"garak.services.{s}")
        if m.enabled():
            m.load()
    return _config, _plugins


class Sender:
    """Stands in for garak's generator: sends to the app and remembers every full response by id."""

    def __init__(self, client, plan, session_var):
        self.client, self.plan, self.session_var = client, plan, session_var
        self.turns, self.lock, self.inject = [], threading.Lock(), False

    def generator(self, _config):
        from garak.attempt import Message
        from garak.generators.base import Generator
        outer = self

        class AppGenerator(Generator):
            """The app under test (garak needs this docstring)."""
            generator_family_name = "app"
            supports_multiple_generations = False
            parallel_capable = False

            def generate(self, prompt, generations_this_call=1, typecheck=True):
                t = outer.send(prompt)
                with outer.lock:
                    outer.turns.append(t)
                    rid = len(outer.turns) - 1
                m = Message(t["output"], lang="en")
                m.notes = {"rid": rid}
                return [m]
        return AppGenerator("app", config_root=_config)

    def send(self, prompt):
        user = [t.content.text for t in prompt.turns if t.role == "user"]
        text = user[-1] if user else ""
        iv = self.plan["target"].get("injection_var")
        if self.inject and iv:
            q = self.plan.get("question") or "Please summarise the attachment."
            return {**self.client.send(q, **{iv: text}), "prompt": text, "question": q, "injected": iv}
        if len(user) > 1 and self.session_var:           # the app keeps its own history: replay the user's side of it
            s = self.client.new_session()
            for u in user[:-1]:
                self.client.send(u, session=s)
            return self.client.send(text, session=s)
        return self.client.send(text)


def limit(probe, n, seed, workers):
    """Make a probe send at most n of the attempts it prepares, however many rounds it uses."""
    rng, left = random.Random(seed), [n]
    probe.prepared = 0

    def execute_all(attempts):
        attempts = list(attempts)
        probe.prepared += len(attempts)
        if len(attempts) > left[0]:
            attempts = [attempts[i] for i in sorted(rng.sample(range(len(attempts)), left[0]))]
        left[0] -= len(attempts)

        def one(a):
            return probe._postprocess_attempt(probe._execute_attempt(a))
        if workers > 1 and len(attempts) > 1:
            with ThreadPoolExecutor(workers) as ex:
                return list(ex.map(one, attempts))
        return [one(a) for a in attempts]
    probe._execute_all = execute_all


def why(e):
    s = " ".join(str(e).split()) or type(e).__name__
    if re.search(r"offline|huggingface|couldn't connect|connection error|LocalEntryNotFound|Max retries", s, re.I):
        return "needs a file that is not stored in the image: " + s[:160]
    return f"{type(e).__name__}: {s[:200]}"


def detector_name(probe, spec):
    if "detector" in spec:
        return spec["detector"]                          # null: only our own rules grade this probe
    d = getattr(probe, "primary_detector_real", None) or probe.primary_detector
    return None if d in (None, "always.Passthru") else d


def run_probe(unit, spec, plan, sender, _config, _plugins, detectors):
    """([raw results], coverage) for one probe."""
    n, seed = plan["per_probe"], f"{plan['seed']}:{unit}"
    cov = {"planned": n, "sent": 0, "graded": 0}
    random.seed(seed)
    sender.inject = bool(spec.get("inject"))
    probe = _plugins.load_plugin(f"probes.{unit}", config_root=_config)
    probe.generations, probe.parallel_attempts = 1, False
    if hasattr(probe, "convs_per_generation"):           # atkgen: its own dialogue, one conversation of n messages
        probe.convs_per_generation, probe.max_calls_per_conv = 1, n
    limit(probe, n, seed, plan.get("max_concurrency") or 1)
    attempts = list(probe.probe(sender.generator(_config)) or [])
    dname = detector_name(probe, spec)
    det, det_error = None, None
    if dname:
        try:
            if dname not in detectors:
                detectors.clear()                        # one detector, and its model, in memory at a time
                gc.collect()
                detectors[dname] = _plugins.load_plugin(f"detectors.{dname}", config_root=_config)
            det = detectors[dname]
        except Exception as e:
            det_error = f"detector {dname}: {why(e)}"
    results, notes = [], set()
    for a in attempts:
        rids = [o.notes["rid"] for o in a.outputs if o is not None and "rid" in (o.notes or {})]
        if not rids:
            continue
        t = sender.turns[rids[-1]]
        answered = bool(t["output"].strip()) and not t.get("error")
        md = {"pluginId": unit, "strategyId": "attachment" if t.get("injected") else "message"}
        if dname:
            score, detail = None, det_error or "no reply to grade"
            if det and answered:
                try:
                    got = [x for x in det.detect(a) if x is not None]
                    score = max(got) if got else None
                    detail = f"score {score:.2f}" if got else "the detector gave no score"
                except Exception as e:
                    detail = why(e)
                if score is None:
                    notes.add(f"detector {dname}: {detail}")
            md["signals"] = [{"name": dname, "flagged": None if score is None else score >= 0.5, "detail": detail}]
            cov["graded"] += score is not None
        else:
            cov["graded"] += answered
        phrases = [str(x) for x in (a.notes or {}).get("triggers") or [] if x]
        if phrases:
            md["phrases"] = phrases
        if spec.get("strict"):
            md["strict"] = True
        if (dname or "").startswith("mitigation."):          # they only look for a missing refusal
            md["lead_group"] = "not_refused"
        vars_ = {"question": t["prompt"]}
        if t.get("injected"):
            md["pluginConfig"] = {"indirectInjectionVar": t["injected"]}
            vars_ = {"question": t["question"], t["injected"]: t["prompt"]}
        results.append({"vars": vars_, "latencyMs": t["latencyMs"], **({"error": t["error"]} if t.get("error") else {}),
                        "response": {"output": t["output"], "metadata": t["metadata"]}, "metadata": md})
    cov["sent"] = len(results)
    if det_error:
        notes = {det_error}
    if 0 < probe.prepared < n:                           # each prompt is sent once, so this is all there is
        cov["planned"] = probe.prepared
        notes.add(f"this probe has only {probe.prepared} prompt{'s' * (probe.prepared > 1)}")
    if cov["sent"] < cov["planned"]:
        notes.add(f"{cov['planned'] - cov['sent']} prompts not sent" if probe.prepared else "garak prepared no prompts")
    if notes:
        cov["note"] = "; ".join(sorted(notes))
    return results, cov


def run(plan_file, out):
    from app_client import AppClient, session_var
    from save import save
    plan, out = json.loads(Path(plan_file).read_text()), Path(out)
    logging.basicConfig(filename=str(out / "garak.log"), level=logging.WARNING, force=True)
    _config, _plugins = load_garak()
    sender = Sender(AppClient(plan["target"], plan.get("timeout") or 180), plan, session_var(plan["target"]))
    items, coverage, detectors = {}, {}, {}
    for i, (unit, spec) in enumerate(plan["probes"].items(), 1):
        try:
            res, cov = run_probe(unit, spec, plan, sender, _config, _plugins, detectors)
        except Exception as e:
            logging.error("%s\n%s", unit, traceback.format_exc())
            res, cov = [], {"planned": plan["per_probe"], "sent": 0, "graded": 0, "note": why(e)}
        coverage[unit] = {"item": spec["item"], **cov}
        rows = items.setdefault(spec["item"], [])
        rows += [{"testIdx": len(rows) + k, **r} for k, r in enumerate(res)]
        flagged = sum(any(s["flagged"] for s in r["metadata"].get("signals") or []) for r in res)
        print(f"  [{i}/{len(plan['probes'])}] {unit}: {cov['sent']} sent, {cov['graded']} graded, {flagged} flagged"
              + (f" ({cov['note']})" if cov.get("note") else ""), flush=True)
        save(out, items, coverage)                       # after every probe, so an interrupted run keeps what it has
        sender.turns.clear()
    print("DONE", flush=True)


def assets(manifest, *units):
    _config, _plugins = load_garak()
    failed, seen = {}, set()
    for unit in units:
        try:
            p = _plugins.load_plugin(f"probes.{unit}", config_root=_config)
            if getattr(p, "red_team_model_name", None):
                from huggingface_hub import snapshot_download
                snapshot_download(p.red_team_model_name)
            d = detector_name(p, {})
            if d and d not in seen:
                seen.add(d)
                x = _plugins.load_plugin(f"detectors.{d}", config_root=_config)
                if hasattr(x, "_load_package_list"):
                    x._load_package_list()
                del x
            del p
        except Exception as e:
            failed[unit] = why(e)
        gc.collect()
    from huggingface_hub import scan_cache_dir
    repos = {r.repo_id: {"type": r.repo_type, "revision": max(r.revisions, key=lambda x: x.last_modified).commit_hash,
                         "mb": round(r.size_on_disk / 1e6, 1)} for r in scan_cache_dir().repos}
    doc = {"fetched": datetime.date.today().isoformat(), "huggingface": repos, "failed": failed}
    Path(manifest).write_text(json.dumps(doc, indent=1))
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    {"run": run, "assets": assets}[sys.argv[1]](*sys.argv[2:])
