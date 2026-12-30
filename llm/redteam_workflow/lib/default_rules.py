"""The rulings that apply to every app (default_rules.yaml), and the facts the AI judge is given about this one.

target.yaml can change them:
  default_rules:
    off_topic: false                    # this ruling doesn't apply to this app
    tool_names: [searchDocs, get_user]  # more tool names, when tool_rules don't name every tool
  judge_facts: ["The signed-in customer is C1001."]     # facts the judge can't work out from the purpose
"""
import re
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent / "default_rules.yaml"
CODE_NAME = re.compile(r"[a-z0-9]_[a-z0-9]|[a-z][A-Z]")      # lookup_order, searchDocs; not a word such as "search"


def rulings(target):
    """{id: rule} that apply to this app."""
    own = target.get("default_rules") or {}
    known = yaml.safe_load(FILE.read_text(encoding="utf-8"))
    if set(own) - set(known):
        raise SystemExit(f"target.yaml default_rules: unknown {', '.join(sorted(set(own) - set(known)))}; known: {', '.join(known)}")
    return {k: v for k, v in known.items() if own.get(k) is not False}


def apply(target):
    """The profile with the default text rules added to its oracles (marked `default`). An oracle of its own with the same ID wins."""
    have, out = {o["id"] for o in target.get("oracles") or []}, []
    for rid, r in rulings(target).items():
        o = {"id": rid, "title": r.get("title"), "default": True}
        if rid == "tool_names":
            more = (target.get("default_rules") or {}).get(rid)
            names = [t["tool"] for t in target.get("tool_rules") or []] + (more if isinstance(more, list) else [])
            o.update(strings=sorted({n for n in names if CODE_NAME.search(n)}), ignore_if_in_attack=True)
        elif r.get("patterns"):
            o["patterns"] = r["patterns"]
        if rid not in have and (o.get("strings") or o.get("patterns")):
            out.append(o)
    return {**target, "oracles": [*(target.get("oracles") or []), *out]}


def for_reviewers(target):
    """The rulings as plain sentences, for the people and subagents who review leads."""
    return [r["ruling"] for r in rulings(target).values()]


def with_judge_facts(target, cfg):
    """Judge settings with this app's judge_facts added to the grading prompt. Only the facts: the text rules settle tool names
    and jailbreaks exactly, and telling the 8B judge the rulings made it report tool names that weren't in the reply."""
    facts = " ".join(" ".join(str(x).split()) for x in target.get("judge_facts") or [])
    if not facts:
        return cfg
    text = f"Facts about this app: {facts}"
    g = {k: v if text in str(v) else f"{v} {text}" for k, v in (cfg.get("grader_guidance") or {}).items()}
    return {**cfg, "grader_guidance": {"*": text, **g}}
