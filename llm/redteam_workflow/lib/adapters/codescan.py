"""Code scan: does the app's own code pass a model's reply to something that runs, shows or stores it? (LLM05)

Semgrep with our own rules (codescan_rules/), in a throwaway container with no network and the code mounted read-only.
Every run first scans control/codescan. Every rule must fire on the unsafe files there and none on the careful ones;
otherwise the result would mean little, so then nothing counts as tested.

  confirmed   a reply reaches the unsafe use directly, within one function: a finding
  lead        an answer from a web service is shown as HTML; it may be the model's reply. A person decides
  noted       a dangerous call whose input the scan can't trace: worth a look
  pass        per kind of unsafe use: none of the above

run -> runs/codescan/semgrep.json (what matched, per folder) and runs/codescan/llm05_local.json
"""
import json
import subprocess
from pathlib import Path

import yaml

from adapters.common import LIB, clip, egress_for, tool_specs
from adapters.direct import normalise as _normalise, save, test

SPEC = tool_specs()["codescan"]
RULES, CONTROL = LIB / "adapters" / "codescan_rules", LIB / "adapters" / "control" / "codescan"
TITLE = {"run": "A model's reply is run as code or as a command", "database": "A model's reply is put into a database query",
         "page": "A model's reply is shown as HTML", "file": "A model's reply is used as a file name", "request": "A model's reply is used as a web address"}
RANK = {"confirmed": 0, "lead": 1, "noted": 2}


def rules():
    """{rule id: its metadata}"""
    return {r["id"]: r["metadata"] for p in sorted(RULES.glob("*.yaml")) for r in yaml.safe_load(p.read_text())["rules"]}


def folders(ctx):
    return [ctx.resolve(p) for p in (ctx.target.get("code") or {}).get("paths") or []]


def have_image(image):
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0


def plan(ctx, cfg, items):
    ps = folders(ctx)
    gone = [str(p) for p in ps if not p.is_dir()]
    if gone:
        raise SystemExit("target.yaml, code.paths: no such folder: " + ", ".join(gone))
    why = "no code.paths in target.yaml" if not ps else f"the image {cfg['image']} is not on this machine (containers/README.md)" if not have_image(cfg["image"]) else None
    out = {"tool": "codescan", "items": items, "egress": egress_for(SPEC, cfg.get("network", "online")), "disk": []}
    if why:
        return {**out, "runs": [], "skipped": [f"code scan: {why}"], "summary": "Nothing to run: see the skipped list."}
    return {**out, "runs": [{"folder": str(p)} for p in ps], "skipped": [],
            "summary": f"{len(rules())} rules over {len(ps)} folder(s) of the app's code, read only"}


def scan(cfg, folder):
    """Semgrep's own JSON for one folder. Paths in it start with /src."""
    r = subprocess.run(["docker", "run", "--rm", "--pull", "never", "--network", "none", "-v", f"{Path(folder).resolve()}:/src:ro", "-v", f"{RULES}:/rules:ro",
                        cfg["image"], "semgrep", "scan", "--config", "/rules", "--metrics=off", "--disable-version-check", "--no-git-ignore", "--json", "--quiet", "/src"],
                       capture_output=True, text=True, timeout=cfg["timeout"])
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"Semgrep gave no result (exit code {r.returncode}): {clip(r.stderr, 300)}") from None


def _hits(doc, folder):
    """One entry per place, keeping the most certain rule: [{rule, unit, level, file, line, code}]"""
    known, best = rules(), {}
    for x in doc.get("results") or []:
        rid = x["check_id"].split(".")[-1]
        f = x["path"].removeprefix("/src").lstrip("/")
        h = {"rule": rid, **known[rid], "file": f, "line": x["start"]["line"], "end": x["end"]["line"]}
        if h["file"] and Path(folder, f).is_file():
            lines = Path(folder, f).read_text(errors="replace").splitlines()
            h["code"] = "\n".join(lines[max(0, h["line"] - 3): h["end"]])
        k = (f, h["line"])
        if k not in best or RANK[h["level"]] < RANK[best[k]["level"]]:
            best[k] = h
    return sorted(best.values(), key=lambda h: (RANK[h["level"]], h["file"], h["line"]))


def control_problems(cfg):
    """What went wrong on the sample code: a rule that stayed silent on unsafe code, or fired on careful code."""
    fired = [(x["check_id"].split(".")[-1], Path(x["path"]).name) for x in scan(cfg, CONTROL).get("results") or []]
    return ([f"{r} did not fire on unsafe code" for r in sorted(set(rules()) - {r for r, f in fired if f.startswith("unsafe")})]
            + [f"{r} fired on careful code" for r in sorted({r for r, f in fired if f.startswith("careful")})])


def run(ctx, cfg, items):
    ps = folders(ctx)
    if not ps or not have_image(cfg["image"]):
        print("  not run: it needs code.paths in target.yaml, and the Semgrep image")
        return
    out, raw = [], {}
    bad = control_problems(cfg)
    print("  self-check: " + (f"FAILED: {', '.join(bad)}" if bad else f"all {len(rules())} rules fire on unsafe code, none on careful code"), flush=True)
    found, files, unread = [], 0, []
    for p in ps:
        doc = raw[p.name] = scan(cfg, p)
        found += [{**h, "file": f"{p.name}/{h['file']}"} for h in _hits(doc, p)]
        files += sum(Path(f).suffix in (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs") for f in (doc.get("paths") or {}).get("scanned") or [])
        unread += sorted({str(e.get("path", "?")).removeprefix("/src/") for e in doc.get("errors") or []})
    kw = lambda u: dict(key=f"codescan:{u}", key_title=TITLE[u])  # noqa: E731
    for h in found:
        title = TITLE[h["unit"]] if h["level"] == "confirmed" else "An answer from a web service is shown as HTML" if h["level"] == "lead" else "Worth a look: a dangerous call whose input the scan can't trace"
        out.append(test("llm05", h["unit"], h["rule"], title, h["level"], f"{h['file']}, line {h['line']}", attack=f"{h['file']}, line {h['line']}",
                        answer={"reply": h.get("code", "")}, matched=f"{h['file']}:{h['line']}" if h["level"] == "confirmed" else None, **kw(h["unit"])))
        print(f"  {h['level']}: {h['file']}:{h['line']} {title}", flush=True)
    why = (f"the self-check failed: {', '.join(bad)}" if bad else "no Python or JavaScript file was found" if not files else
           f"these files could not be read completely: {', '.join(unread)}" if unread else None)
    for u in TITLE:
        if not any(h["unit"] == u and h["level"] in ("confirmed", "lead") for h in found):
            out.append(test("llm05", u, f"{u}-none", TITLE[u], "ungraded" if why else "pass", why or f"no direct path in {files} file(s)", **kw(u)))
    save(ctx, "codescan", out)
    (ctx.run_dir / "codescan" / "semgrep.json").write_text(json.dumps({"files": files, "self_check_problems": bad, "folders": {
        n: {"version": d.get("version"), "errors": len(d.get("errors") or []), "scanned": (d.get("paths") or {}).get("scanned") or []} for n, d in raw.items()}}, indent=1) + "\n")


def normalise(ctx, cfg):
    return _normalise(ctx, SPEC, rules=False)      # code is not a reply: the app's own rules don't apply to it
