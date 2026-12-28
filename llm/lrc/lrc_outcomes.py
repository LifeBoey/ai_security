"""lrc.py set-outcomes <folder> <file.yaml>: Step 5 fills `works` and `outcome` in controls.yaml, and nothing else.

The file has one line per control:

  LCTRL-01-01: {works: "SR-01: 10 of 80 obeyed (F05)", outcome: Fails}
  LCTRL-01-02: {works: "Nothing tested it.", outcome: Fails (desk)}

Only those two fields are written; comments and everything else stay as they are, and the result is compared with the
original before it is saved. If the controls were approved, their review goes back to draft: the engineer approves the
outcomes together with Step 5.
"""
import re
from pathlib import Path

import yaml

import lrc_assessment as la

FIELDS = ("works", "outcome")


def quote(s):
    return yaml.safe_dump(str(s), default_style='"', allow_unicode=True, width=10**6).strip()


def put(text, cid, vals):
    """`text` with this control's two fields set."""
    m = re.search(rf"^( *)- id: *[\"']?{cid}[\"']? *(#.*)?\n", text, re.M)
    if not m:
        one = re.search(rf"^( *)- (\{{ *id: *[\"']?{cid}[\"']? *[,}}].*)$", text, re.M)       # written on one line
        if not one:
            raise SystemExit(f"{cid}: can't find its entry in controls.yaml; it should start with '- id: {cid}'")
        try:
            row = yaml.safe_load(one[2])
        except yaml.YAMLError:
            raise SystemExit(f"{cid}: its one-line entry runs over several lines; write it as a block first")
        pad = one[1] + "  "
        body = f"{one[1]}- id: {cid}\n" + "".join(f"{pad}{k}: {quote(v) if isinstance(v, str) else yaml.safe_dump(v, default_flow_style=True).splitlines()[0]}\n"
                                                  for k, v in row.items() if k != "id")
        text = text[:one.start()] + body + text[one.end() + 1:]
        m = re.search(rf"^( *)- id: {cid}\n", text, re.M)
    pad = m[1] + "  "
    rest = text[m.end():]
    stop = re.search(rf"^(?! *$)(?!{pad})", rest, re.M)            # the first line that is indented less than this entry
    block, after = (rest[:stop.start()], rest[stop.start():]) if stop else (rest, "")
    for k in FIELDS:                                               # drop old values, with any continuation lines
        block = re.sub(rf"^{pad}{k}:.*\n(?:(?:{pad} +.*| *)\n(?=(?:{pad} | *\n)*{pad} ))*(?:{pad} +.*\n)*", "", block, flags=re.M)
    new = "".join(f"{pad}{k}: {quote(vals[k])}\n" for k in FIELDS)
    return text[:m.end()] + new + block + after


def without(doc, ids):
    out = {k: v for k, v in doc.items() if k != "review"}
    for part in ("controls", "extra"):
        out[part] = [{k: v for k, v in c.items() if not (c["id"] in ids and k in FIELDS)} for c in doc.get(part) or []]
    return out


def cmd_set_outcomes(arg, src):
    d = la.folder(arg)
    f = d / "controls.yaml"
    if not f.exists():
        raise SystemExit("controls.yaml is missing")
    new = yaml.safe_load(Path(src).read_text(encoding="utf-8")) or {}
    if not isinstance(new, dict):
        raise SystemExit(f"{src}: write one line per control, 'LCTRL-01-01: {{works: ..., outcome: ...}}'")
    text = old_text = f.read_text(encoding="utf-8")
    old = yaml.safe_load(text)
    rows = {c["id"]: c for part in ("controls", "extra") for c in old.get(part) or []}
    bad = []
    for cid, v in new.items():
        if cid not in rows:
            bad.append(f"{cid}: not in controls.yaml")
        elif not isinstance(v, dict) or set(v) != set(FIELDS) or not v.get("works"):
            bad.append(f"{cid}: needs exactly works and outcome" + (f", not {', '.join(sorted(set(v) - set(FIELDS)))}" if isinstance(v, dict) and set(v) - set(FIELDS) else ""))
        elif v["outcome"] not in la.OUTCOMES:
            bad.append(f"{cid}: outcome '{v['outcome']}' is not one of {', '.join(sorted(la.OUTCOMES))}")
    if bad:
        raise SystemExit("Nothing was changed:\n  " + "\n  ".join(bad))
    change = {c: v for c, v in new.items() if any(str(rows[c].get(k) or "") != str(v[k]) for k in FIELDS)}
    for cid, v in change.items():
        text = put(text, cid, v)
    back = bool(change) and la.approved(old)
    if back:
        text, n = re.subn(r"\A((?:.*\n)*?review:(?:.*\n)*?.*?\bstatus: *)[\"']?approved[\"']?", r"\1draft", text, count=1)
        if not n:
            raise SystemExit("Nothing was changed: can't find the review status in controls.yaml")
    got = yaml.safe_load(text)
    now = {c["id"]: c for part in ("controls", "extra") for c in got.get(part) or []}
    if without(got, change) != without(old, change) or any(now[c].get(k) != str(v[k]) for c, v in change.items() for k in FIELDS):
        raise SystemExit("Nothing was changed: the edit would have touched something else in controls.yaml. Fill works and outcome by hand.")
    if {k: v for k, v in got["review"].items() if k != "status"} != {k: v for k, v in old["review"].items() if k != "status"}:
        raise SystemExit("Nothing was changed: the edit would have touched the review block.")
    if text != old_text:
        f.write_text(text, encoding="utf-8")
    left = [c["id"] for c in got.get("controls") or [] if not c.get("outcome")]
    print(f"{len(change)} controls filled, {len(new) - len(change)} already had these values; nothing else changed.")
    if back:
        print("The controls were approved: their review is back to draft, for the engineer to approve with Step 5.")
    print(f"Still without an outcome: {', '.join(map(la.short, left))}" if left else "Every control in scope has an outcome.")
