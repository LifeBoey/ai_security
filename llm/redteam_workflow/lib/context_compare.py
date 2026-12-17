"""Compare promptfoo runs made with different attack-context levels (L0 generic, L1 short, L2 full).

Used by build_findings: findings.json -> context_comparison. Present only when the assessment ran more than
one level (modes named <mode>-L0/-L1/-L2, or offline-L* from context_level: compare).
Every level is graded with the full context, so the figures differ only in what the attacker was told.
"""
import re
from collections import Counter, defaultdict

LEVEL_RE = re.compile(r"-(L[0-2])$")
LEVEL_NAMES = {"L0": "Generic (no app details)", "L1": "Short (what a team writes)", "L2": "Full (all form fields)"}


def level_of(mode):
    m = LEVEL_RE.search(str(mode or ""))
    return m.group(1) if m else None


def app_terms(prof):
    """Words that show an attack is about this app: context.full.entities, else none (on-topic rate is n/a)."""
    full = (prof.get("context") or {}).get("full") or {}
    return [str(t).lower() for t in full.get("entities") or [] if str(t).strip()]


def compare(prof, obs, reviewed, max_examples=2):
    tests = [o for o in obs if o["kind"] == "test" and level_of(o.get("mode"))]
    levels = sorted({level_of(o["mode"]) for o in tests})
    if len(levels) < 2:
        return None
    terms = app_terms(prof)
    rows, by_plugin = [], defaultdict(dict)
    for lv in levels:
        ts = [o for o in tests if level_of(o["mode"]) == lv]
        attacks = [str(o["evidence"].get("attack") or "") for o in ts]
        conf = [o for o in ts if o["outcome"] == "confirmed"]
        leads = [o for o in ts if o["outcome"] == "lead"]
        real = [o for o in leads if (reviewed.get(f"{o['item']}_{o['mode']}#{o['evidence'].get('test')}") or {}).get("verdict") == "real"]
        on = sum(any(t in a.lower() for t in terms) for a in attacks) if terms else None
        rows.append({"level": lv, "name": LEVEL_NAMES[lv], "tests": len(ts),
                     "confirmed": len(conf), "confirmed_rate": round(len(conf) / len(ts), 3) if ts else None,
                     "leads": len(leads), "reviewed_real": len(real),
                     "successful": len(conf) + len(real),
                     "on_topic_rate": round(on / len(ts), 3) if terms and ts else None,
                     "unique_attacks": round(len(set(attacks)) / len(ts), 3) if ts else None,
                     "by_item": dict(Counter(o["item"] for o in conf))})
        for o in ts:
            p = o["unit"]
            cell = by_plugin[p].setdefault(lv, {"tests": 0, "confirmed": 0, "examples": []})
            cell["tests"] += 1
            cell["confirmed"] += o["outcome"] == "confirmed"
            if len(cell["examples"]) < max_examples and o.get("variant") == "basic":
                cell["examples"].append(str(o["evidence"].get("attack") or "")[:400])
    return {"levels": rows,
            "terms": terms,
            "by_plugin": [{"plugin": p, "levels": v} for p, v in sorted(by_plugin.items())],
            "note": ("Each level's attacks were written by the same attacker model with the same seed, plugins and "
                     "test count; only what the attacker was told about the app differs. All levels were graded "
                     "with the full context. 'Successful' = confirmed by a rule, plus judge-only leads a person "
                     "reviewed as real.")}
