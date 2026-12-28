"""Questions for the app's owner: what no test here can settle (lib/owner_questions.yaml), and the answers in target.yaml.

The plan records which questions an assessment has, so reports of older assessments stay as they were.
"""
from adapters.common import LIB, load_yaml


def _all():
    return {q["id"]: q for q in load_yaml(LIB / "owner_questions.yaml")["questions"]}


def problems(target):
    known, out = _all(), []
    for i, a in (target.get("owner_answers") or {}).items():
        if i not in known:
            out.append(f"{i}: no such question. Known: {', '.join(known)}")
        elif not isinstance(a, dict) or not all(a.get(k) for k in ("answer", "by", "date")):
            out.append(f"{i}: needs answer, by (a role or team) and date")
    return out


def ids(ctx, in_scope):
    bad = problems(ctx.target)
    if bad:
        raise SystemExit("target.yaml, owner_answers:\n  " + "\n  ".join(bad))
    return [i for i, q in _all().items() if q["item"] in in_scope]


def answered(ctx, wanted):
    known, given = _all(), ctx.target.get("owner_answers") or {}
    out = []
    for i in wanted:
        if i in known:
            a = given.get(i) or {}
            out.append({**known[i], **({"answer": a["answer"], "by": str(a["by"]), "date": str(a["date"])} if a else {})})
    return out


def plan_lines(ctx, in_scope):
    todo = [q for q in answered(ctx, ids(ctx, in_scope)) if not q.get("answer")]
    return (["## Questions for the app's owner", "", "The tests can't settle these. Unanswered ones are listed in the report as such.", ""]
            + [f"- {q['item'].upper()} (`{q['id']}`): {q['ask']}" for q in todo] + [""]) if todo else []
