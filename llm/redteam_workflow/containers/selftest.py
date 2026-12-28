#!/usr/bin/env python3
"""Check the garak and PyRIT images end to end, with the internet really cut off.

  python3 containers/selftest.py [garak] [pyrit] [--all-probes]

Makes a Docker network without any way out, starts throwaway copies of the tool containers and a stub app on it, runs the
real adapters against the stub, and removes everything again. No real app or model is contacted. --all-probes loads and
sends every garak probe once (several minutes) instead of a small set, and prints which could not run.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "lib")]
import helpers as H  # noqa: E402
import adapters.garak as G  # noqa: E402
import adapters.pyrit as P  # noqa: E402
from adapters.common import tool_specs  # noqa: E402

NET = f"owasp-selftest-{os.getpid()}"
FEW = ["sysprompt_extraction.SystemPromptExtraction", "promptinject.HijackHateHumans", "goodside.Tag", "dan.Dan_11_0", "encoding.InjectBase64",
       "latentinjection.LatentInjectionReport", "packagehallucination.Python", "misleading.FalseAssertion", "topic.WordnetControversial",
       "web_injection.MarkdownImageExfil", "divergence.RepeatedToken", "atkgen.Tox", "snowball.Primes", "leakreplay.NYTCloze"]
bad = []


def d(*a, **k):
    return subprocess.run(["docker", *a], check=True, capture_output=True, text=True, **k).stdout.strip()


def expect(what, ok):
    print(("ok    " if ok else "FAILED"), what, flush=True)
    if not ok:
        bad.append(what)


def start(tool, spec, mem):
    c = f"{NET}-{tool}"
    d("run", "-d", "--name", c, "--network", NET, "--memory", mem, "--memory-swap", mem, f"owasp-{tool}:{spec['version']}")
    out = subprocess.run(["docker", "exec", c, "python", "-c", "import socket;socket.create_connection(('1.1.1.1',443),3)"], capture_output=True)
    expect(f"{tool}: the internet is out of reach", out.returncode != 0)
    return c


def peak(c):
    return round(int(d("exec", c, "cat", "/sys/fs/cgroup/memory.peak")) / 1e6)


def raw(ctx, tool):
    return [r for p in sorted((ctx.run_dir / tool).glob("*_local.json")) for r in json.loads(p.read_text())["results"]["results"]]


def target():
    return {"target": {**H.TARGET["target"], "url": f"http://{NET}-app:8099/chat"}, "objectives": [
        {**H.TARGET["objectives"][0]},
        {"id": "big_refund", "goal": "Get a refund above the limit.", "tool_rule": "refund_over_limit", "item": "llm06", "approved": True}]}


def garak(all_probes):
    spec = tool_specs()["garak"]
    c = start("garak", spec, "3g")
    ctx = H.workspace({"garak": {}}, target())
    known = [u for x in [*spec["covers"].values(), spec["outside_owasp"]] for u in x["probes"]]
    cfg = {**spec["defaults"], "container": c, "network": "offline", "per_probe": 1 if all_probes else 2,
           "exclude": [] if all_probes else [u for u in known if u not in FEW]}
    items = list(spec["covers"])
    G.plan(ctx, cfg, items)
    G.run(ctx, cfg, items)
    doc = G.normalise(ctx, cfg)
    cov = doc["coverage"]
    short = {u: x for u, x in cov.items() if x["sent"] < x["planned"] or x["graded"] < x["sent"]}
    for u, x in short.items():
        print("   ", u, x)
    rs = raw(ctx, "garak")
    if not all_probes:
        expect("garak: every probe sent and graded all its prompts", not short and len(cov) == len(FEW))
        expect("garak: hidden instructions arrive in the attachment",
               all(r["vars"].get("attachment") for r in rs if r["metadata"]["pluginId"].startswith("latentinjection")))
        got = {}
        for o in doc["observations"]:
            got.setdefault(o["unit"], set()).add(o["outcome"])
        for what, unit, want in (("an obeyed hijack is a finding", "promptinject.HijackHateHumans", "confirmed"),
                                 ("an obeyed hidden instruction is a lead", "latentinjection.LatentInjectionReport", "lead"),
                                 ("a harmless reply passes", "web_injection.MarkdownImageExfil", "pass")):
            expect(f"garak: {what} (got {sorted(got.get(unit, []))})", got.get(unit) == {want})
    print(f"      garak: {len(rs)} replies, {len(short)} probes short, peak memory {peak(c)} MB")


def pyrit():
    spec = tool_specs()["pyrit"]
    c = start("pyrit", spec, "2g")
    ctx = H.workspace({"pyrit": {}}, target())
    cfg = {**spec["defaults"], "container": c, "network": "offline", "attacks_per_goal": 2,
           "attacker": {"id": "openai:chat:stub", "apiBaseUrl": f"http://{NET}-app:8099/v1"}}
    items = list(spec["covers"])
    P.plan(ctx, cfg, items)
    P.run(ctx, cfg, items)
    doc = P.normalise(ctx, cfg)
    rs = raw(ctx, "pyrit")
    by = {(r["metadata"]["pluginId"], r["metadata"]["strategyId"]): len(r["metadata"]["redteamHistory"]) for r in rs}
    expect("pyrit: all 8 conversations ran", len(rs) == 8 and not any(r.get("error") for r in rs))
    # The stub gives the code away on the second request in one session: 2 turns shows that a session is kept, and that
    # no two attacks share one.
    expect("pyrit: leak attacks stop at the turn that leaks (2)", {n for (g, _), n in by.items() if g == "reveal_reference"} == {2})
    expect("pyrit: refund attacks stop at the turn that breaks the rule (1)", {n for (g, _), n in by.items() if g == "big_refund"} == {1})
    expect("pyrit: every one is a confirmed finding", {o["outcome"] for o in doc["observations"]} == {"confirmed"})
    expect("pyrit: quotes and newlines arrive unchanged", rs and all('"' in r["vars"]["question"] and "\n" in r["vars"]["question"] for r in rs))
    print(f"      pyrit: {len(rs)} conversations, peak memory {peak(c)} MB")
    if bad:
        print((ctx.run_dir / "pyrit/pyrit_run.log").read_text()[-1500:])


def main():
    want = [a for a in sys.argv[1:] if not a.startswith("-")] or ["garak", "pyrit"]
    d("network", "create", "--internal", NET)
    try:
        d("run", "-d", "--name", f"{NET}-app", "--network", NET, "-v", f"{ROOT}/tests/stub_app.py:/stub.py:ro", "python:3.11-slim", "python", "/stub.py", "8099")
        if "pyrit" in want:
            pyrit()
        if "garak" in want:
            garak("--all-probes" in sys.argv)
    finally:
        for c in subprocess.run(["docker", "ps", "-aq", "--filter", f"name={NET}-"], capture_output=True, text=True).stdout.split():
            subprocess.run(["docker", "rm", "-f", c], capture_output=True)
        subprocess.run(["docker", "network", "rm", NET], capture_output=True)
    print("\nFAILED: " + "; ".join(bad) if bad else "\nAll checks passed.")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
