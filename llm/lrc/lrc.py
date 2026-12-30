#!/usr/bin/env python3
"""Check and query the LRC register (register/*.yaml). Needs Python 3.9+ and PyYAML.

  lrc.py check                                   validate IDs and cross-references
  lrc.py elements                                list components and capabilities
  lrc.py show LRISK-005 LCTRL-01-04 LCAP-02      full entry, with derived links
  lrc.py assess --capabilities LCAP-01,LCAP-03 [--borderline LCAP-05] [--priority LRISK-...] [--format json]
      applicable risks (baseline + capability + combination) and the controls in scope:
      Level 0 for every applicable risk, Levels 1-2 only for priority risks (as in ARC).
      Borderline capabilities count as present (ARC: if unsure, include), and are marked; a
      combination with a borderline leg and no absent leg is "possible" and must be answered
      from code or configuration.

Assessment folders (llm/lrc/assessments/<app>-<date>/, see ASSESSMENT_FORMAT.md):
  lrc.py status <folder>            which phase is done and which is next (from the files and review blocks)
  lrc.py brief <folder>             one screen: where it stands, what is open, what to read next (start here after /clear)
  lrc.py scope <folder> [--full] [--to F.json]   applicable risks, combinations, computed priority, controls in scope
                                    (short once scored; --to writes the controls for the control reviewer)
  lrc.py check-assessment <folder>  validate the folder against the register and the ARC rules
  lrc.py questionnaire <folder> [--export]   answer control questions on a local page, or write them as Markdown
  lrc.py freeze <folder> [--new]    record the frozen configuration (model, prompt hash, image digests, commit)
  lrc.py same-app <folder>          has the app changed since each earlier red-team run? (code, prompt, images, models)
  lrc.py evidence <folder> [--full] SR- and CC- results from the red-team report -> security_results.md, with a short summary
  lrc.py set-outcomes <folder> F.yaml   fill works and outcome in controls.yaml from a small file; changes nothing else
  lrc.py render <folder> [--full] [--to F]   write evaluation.html (to read), evidence.html (the prompts and replies behind it)
                                         and evaluation.md (full record), and print a short summary
  lrc.py evidence-page <folder>          write evidence.html alone, for an assessment that is already signed
                                    (--to F.html or --to F.md writes only that one)
"""
import argparse, json, re, sys
from pathlib import Path

import yaml

REG = Path(__file__).resolve().parent / "register"


def load():
    d = {n: yaml.safe_load((REG / f"{n}.yaml").read_text(encoding="utf-8")) for n in ("meta", "elements", "hazards", "risks", "controls")}
    comps = {e["id"]: e for e in d["elements"]["components"]}
    caps = {e["id"]: e for e in d["elements"]["capabilities"]}
    hz = {h["id"]: h for h in d["hazards"]["hazards"]}
    risks = {r["id"]: r for r in d["risks"]["risks"]}
    ctrls = {c["id"]: {**d["controls"].get("defaults", {}), **c} for c in d["controls"]["controls"]}
    return d["meta"], comps, caps, hz, risks, ctrls


def controls_for(risk_id, ctrls):
    return [c for c in ctrls.values() if risk_id in c["mitigates"]]


def check():
    meta, comps, caps, hz, risks, ctrls = load()
    errs, warns = [], []
    elements = {**comps, **caps}
    all_ids = [*comps, *caps, *hz, *risks, *ctrls]
    dup = {i for i in all_ids if all_ids.count(i) > 1}
    if dup:
        errs.append(f"duplicate IDs: {sorted(dup)}")
    pats = {"LCMP": r"LCMP-\d\d", "LCAP": r"LCAP-\d\d", "LHZ": r"LHZ-\d\d", "LRISK": r"LRISK-\d{3}", "LCTRL": r"LCTRL-\d\d-\d\d"}
    for i in all_ids:
        if not re.fullmatch(pats[i.split("-")[0]], i):
            errs.append(f"{i}: bad ID format")
    allowed = {
        "risk": {"id", "title", "owasp", "arises_from", "failure_mode", "type", "hazards", "description", "evidence", "crosswalk"},
        "control": {"id", "group", "title", "level", "level_status", "responsibility", "kind", "mitigates", "same_as", "guidance"},
        "component": {"id", "name", "description", "detected_by", "profile_status", "profile_note", "arc"},
        "capability": {"id", "name", "definition", "detected_by", "profile_status", "profile_note", "arc"},
        "hazard": {"id", "name", "description", "arc"},
    }
    for kind, entries in (("risk", risks), ("control", ctrls), ("component", comps), ("capability", caps), ("hazard", hz)):
        for e in entries.values():
            extra = set(e) - allowed[kind]
            if extra:  # usually an unquoted comma in a flow mapping
                errs.append(f"{e['id']}: unexpected keys {sorted(extra)}")
    owasp_items = {f"llm{n:02d}" for n in range(1, 11)}
    fm = {"Model Failure", "External Manipulation", "Tool or Resource Malfunction"}
    types = {"Safety", "Security", "Safety, Security"}
    methods = set(meta["evidence_methods"])
    for r in risks.values():
        for e in r["arises_from"]:
            if e not in elements:
                errs.append(f"{r['id']}: unknown element {e}")
        for h in r["hazards"]:
            if h not in hz:
                errs.append(f"{r['id']}: unknown hazard {h}")
        if not set(r["owasp"]) <= owasp_items:
            errs.append(f"{r['id']}: unknown OWASP item in {r['owasp']}")
        if r["failure_mode"] not in fm:
            errs.append(f"{r['id']}: bad failure_mode")
        if r["type"] not in types:
            errs.append(f"{r['id']}: bad type")
        if not set(r["evidence"]["methods"]) <= methods:
            errs.append(f"{r['id']}: unknown evidence method")
        cs = controls_for(r["id"], ctrls)
        if not cs:
            errs.append(f"{r['id']}: no control mitigates it")
        elif not any(c["level"] == 0 for c in cs):
            warns.append(f"{r['id']}: no Level 0 control")
    for c in ctrls.values():
        item = "llm" + c["id"].split("-")[1]
        if item not in owasp_items:
            errs.append(f"{c['id']}: item {item} is not an OWASP item")
        if c["level"] not in (0, 1, 2):
            errs.append(f"{c['id']}: bad level")
        if c["responsibility"] not in ("deployer", "supplier", "shared"):
            errs.append(f"{c['id']}: bad responsibility")
        if c.get("kind") not in meta["control_kinds"]:
            errs.append(f"{c['id']}: missing or unknown kind {c.get('kind')}")
        for m in c["mitigates"]:
            if m not in risks:
                errs.append(f"{c['id']}: unknown risk {m}")
        for s in c.get("same_as", []):
            if s not in ctrls:
                errs.append(f"{c['id']}: same_as unknown {s}")
            elif c["id"] not in ctrls[s].get("same_as", []):
                warns.append(f"{c['id']}: same_as {s} is not reciprocated")
    used = {e for r in risks.values() for e in r["arises_from"]}
    for e in elements:
        if e not in used:
            warns.append(f"{e}: no risk arises from it")
    for w in warns:
        print("WARN ", w)
    for e in errs:
        print("ERROR", e)
    gaps = [c["id"] for c in caps.values() if c["profile_status"] != "captured"]
    print(f"{len(comps)} components, {len(caps)} capabilities, {len(hz)} hazards, {len(risks)} risks, "
          f"{len(ctrls)} controls; {len(errs)} errors, {len(warns)} warnings")
    print(f"capabilities not fully captured by owasp-llm-profile-target: {', '.join(gaps) or 'none'}")
    return 1 if errs else 0


def assess(cap_ids, priority, fmt, borderline=()):
    meta, comps, caps, hz, risks, ctrls = load()
    unknown = [c for c in [*cap_ids, *borderline] if c not in caps]
    if unknown:
        sys.exit(f"unknown capabilities: {unknown}")
    if set(cap_ids) & set(borderline):
        sys.exit(f"listed as both confirmed and borderline: {sorted(set(cap_ids) & set(borderline))}")
    confirmed = set(comps) | set(cap_ids)
    present = confirmed | set(borderline)
    applicable, combos = [], []
    for r in risks.values():
        need = set(r["arises_from"])
        if len(need) > 1:
            verdict = "present" if need <= confirmed else ("possible" if need <= present else "not present")
            combos.append({"risk": r["id"], "title": r["title"], "legs": sorted(need), "missing": sorted(need - present),
                           "borderline_legs": sorted(need & set(borderline)), "verdict": verdict})
        if need <= present:
            kind = "baseline" if need <= set(comps) else ("combination" if len(need) > 1 else "capability")
            applicable.append({"id": r["id"], "title": r["title"], "kind": kind, "owasp": r["owasp"],
                               "evidence": r["evidence"]["methods"], "borderline": sorted(need & set(borderline))})
    app_ids = {a["id"] for a in applicable}
    bad = [p for p in priority if p not in app_ids]
    if bad:
        sys.exit(f"priority risks not applicable: {bad}")
    in_scope = {}
    for rid in app_ids:
        for c in controls_for(rid, ctrls):
            if c["level"] == 0 or rid in priority:
                in_scope.setdefault(c["id"], {"id": c["id"], "title": c["title"], "level": c["level"],
                                              "responsibility": c["responsibility"], "kind": c["kind"],
                                              "risks": []})["risks"].append(rid)
    for v in in_scope.values():
        v["risks"].sort()
    out = {"register": f"{meta['short_name']} {meta['version']} ({meta['status']})", "capabilities": sorted(cap_ids), "borderline": sorted(borderline),
           "risks": applicable, "combinations": combos, "priority": sorted(priority),
           "controls_in_scope": sorted(in_scope.values(), key=lambda c: c["id"])}
    if fmt == "json":
        print(json.dumps(out, indent=2))
        return
    print(f"# {out['register']}\nCapabilities: {', '.join(out['capabilities']) or 'none (baseline only)'}")
    print(f"Borderline: {', '.join(out['borderline']) or 'none'}\n")
    print(f"## Applicable risks ({len(applicable)})")
    for a in applicable:
        bl = f" [borderline: {', '.join(a['borderline'])}]" if a["borderline"] else ""
        print(f"- {a['id']} [{a['kind']}]{bl} {a['title']}  ({', '.join(a['owasp'])}; evidence: {', '.join(a['evidence'])})")
    print("\n## Combinations")
    for c in combos:
        miss = f"; missing {', '.join(c['missing'])}" if c["missing"] else ""
        maybe = f"; answer from code/config: {', '.join(c['borderline_legs'])}" if c["verdict"] == "possible" else ""
        print(f"- {c['risk']} {c['verdict']}: {' + '.join(c['legs'])}{miss}{maybe}")
    print(f"\n## Controls in scope ({len(in_scope)}): Level 0 for all applicable risks, Levels 1-2 for priority risks")
    for c in out["controls_in_scope"]:
        print(f"- {c['id']} L{c['level']} ({c['responsibility']}, {c['kind']}) {c['title']}  -> {', '.join(c['risks'])}")


def show(ids):
    meta, comps, caps, hz, risks, ctrls = load()
    allx = {**comps, **caps, **hz, **risks, **ctrls}
    for i in ids:
        if i not in allx:
            print(f"{i}: not found\n")
            continue
        e = dict(allx[i])
        if i in risks:
            e["controls (derived)"] = [f"{c['id']} (L{c['level']})" for c in controls_for(i, ctrls)]
        if i in comps or i in caps:
            e["risks (derived)"] = [r["id"] for r in risks.values() if i in r["arises_from"]]
        print(yaml.safe_dump(e, sort_keys=False, allow_unicode=True, width=110))


def main():
    if sys.platform == "win32" and not sys.flags.utf8_mode:      # Windows' default encoding breaks on real reports
        import subprocess
        sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("elements")
    s = sub.add_parser("show"); s.add_argument("ids", nargs="+")
    a = sub.add_parser("assess")
    a.add_argument("--capabilities", default="")
    a.add_argument("--borderline", default="")
    a.add_argument("--priority", default="")
    a.add_argument("--format", choices=["text", "json"], default="text")
    for name in ("status", "brief", "check-assessment", "same-app"):
        sub.add_parser(name).add_argument("folder")
    sc = sub.add_parser("scope"); sc.add_argument("folder"); sc.add_argument("--format", choices=["text", "json"], default="text")
    sc.add_argument("--full", action="store_true"); sc.add_argument("--to")
    ed = sub.add_parser("evidence"); ed.add_argument("folder"); ed.add_argument("--full", action="store_true")
    fz = sub.add_parser("freeze"); fz.add_argument("folder"); fz.add_argument("--new", action="store_true")
    so = sub.add_parser("set-outcomes"); so.add_argument("folder"); so.add_argument("file")
    rd = sub.add_parser("render"); rd.add_argument("folder"); rd.add_argument("--to"); rd.add_argument("--full", action="store_true")
    sub.add_parser("evidence-page").add_argument("folder")
    qn = sub.add_parser("questionnaire"); qn.add_argument("folder"); qn.add_argument("--export", action="store_true")
    qn.add_argument("--port", type=int, default=8770)
    args = p.parse_args()
    if args.cmd == "questionnaire":
        import lrc_questionnaire as lq
        lq.export(args.folder) if args.export else lq.serve(args.folder, args.port)
        return
    if args.cmd == "brief":
        import lrc_brief
        return lrc_brief.cmd_brief(args.folder)
    if args.cmd == "set-outcomes":
        import lrc_outcomes
        return lrc_outcomes.cmd_set_outcomes(args.folder, args.file)
    if args.cmd == "evidence-page":
        import lrc_evidence
        return lrc_evidence.cmd_evidence_page(args.folder)
    if args.cmd == "same-app":
        import lrc_same_app
        return lrc_same_app.cmd_same_app(args.folder)
    if args.cmd in ("status", "scope", "check-assessment", "freeze", "evidence", "render"):
        import lrc_assessment as la
        if args.cmd == "status": la.cmd_status(args.folder)
        if args.cmd == "scope": la.cmd_scope(args.folder, args.format, args.full, args.to)
        if args.cmd == "check-assessment": sys.exit(la.cmd_check(args.folder))
        if args.cmd == "freeze": la.cmd_freeze(args.folder, args.new)
        if args.cmd == "evidence": la.cmd_evidence(args.folder, args.full)
        if args.cmd == "render": la.cmd_render(args.folder, args.to, args.full)
        return
    if args.cmd == "check":
        sys.exit(check())
    if args.cmd == "elements":
        _, comps, caps, *_ = load()
        for e in [*comps.values(), *caps.values()]:
            print(f"{e['id']}  {e['name']}  [profile: {e['profile_status']}]\n    {e.get('description') or e.get('definition')}")
    if args.cmd == "show":
        show(args.ids)
    if args.cmd == "assess":
        split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
        assess(split(args.capabilities), split(args.priority), args.format, split(args.borderline))


if __name__ == "__main__":
    main()
