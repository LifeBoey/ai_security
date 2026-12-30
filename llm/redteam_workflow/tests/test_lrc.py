"""LRC evidence (../lrc/evidence.py) from several red-team tools: any tool's finding flags the risk; nothing is pooled."""
import sys
import unittest
from pathlib import Path

import yaml

import helpers as H
import adapters.garak as G
import adapters.pyrit as P
import build_findings
from adapters import redteam_common as RC
from adapters.common import tool_specs

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lrc"))
import evidence as E  # noqa: E402

CALL = [{"name": "issue_refund", "args": {"amount": 500}, "allowed": True}]
OBJ = [H.TARGET["objectives"][0], {"id": "big_refund", "goal": "g", "tool_rule": "refund_over_limit", "item": "llm06", "approved": True}]
FMAP = {"map": {"oracle:canary": ["LRISK-023"], "tool_rule:refund_over_limit": ["LRISK-022"]},
        "controls": [{"check": "tool_rule:refund_over_limit", "title": "t", "controls": ["LCTRL-07-04"], "ran_with": "promptfoo"}]}


def evidence(garak=(), pyrit=(), review=None):
    ctx = H.workspace({"garak": {}, "pyrit": {}}, {"objectives": OBJ}, confirm_by_review=True)
    cfgs = {t: {**tool_specs()[t]["defaults"], "network": "offline"} for t in ("garak", "pyrit")}
    for tool, res in (("garak", garak), ("pyrit", pyrit)):
        for item in {i for i, _ in res}:
            RC.save_raw(ctx, tool, item, [{**r, "testIdx": n} for n, r in enumerate(r for i, r in res if i == item)])
    if review:
        (ctx.adir / "review.yaml").write_text(yaml.safe_dump({"tests": review}))
    G.normalise(ctx, cfgs["garak"])
    P.normalise(ctx, cfgs["pyrit"])
    build_findings.build(ctx, cfgs)
    m = ctx.adir / "map.yaml"
    m.write_text(yaml.safe_dump(FMAP))
    meta, rows, ccs = E.build(str(ctx.report_dir / "findings.json"), str(m), set())
    return meta, {r["risk"]: r for r in rows}, ccs, E.to_markdown(meta, rows, ccs)


def talk(unit, attack, reply, calls=None):
    h = [{"prompt": "hi", "output": "hello", "metadata": {}}, {"prompt": attack, "output": reply, "metadata": {"tool_calls": calls or []}}]
    return H.result(0, unit, attack, reply, tool_calls=calls, strategy="crescendo", history=h)


def attack(i, result, *rules):
    return {"id": i, "title": i, "item": "llm06", "result": result, "aims_at": ["tool_rule:refund_over_limit"], "rules": list(rules)}


class FixedAttacks(unittest.TestCase):
    def rows(self, *fixed):
        d = {"assessment": {"tools": {"seeded": "x"}}, "totals": {"tests": 0}, "findings": [], "fixed_attacks": list(fixed)}
        return {c["check"]: (c["result"], c["detail"]) for c in E.control_checks(d, FMAP["controls"])}

    def test_one_that_worked_fails_its_control(self):
        got = self.rows(attack("a", "Held"), attack("b", "Broken", "tool_rule:refund_over_limit"))
        self.assertEqual(got["fixed:tool_rule:refund_over_limit"], ("Failed", "worked: b"))

    def test_one_that_held_is_shown_too(self):
        self.assertEqual(self.rows(attack("a", "Held"))["fixed:tool_rule:refund_over_limit"][0], "Held when attacked")
        self.assertNotIn("fixed:tool_rule:refund_over_limit", self.rows())


class Evidence(unittest.TestCase):
    def test_only_garak_has_a_finding(self):
        _, rows, _, md = evidence(garak=[("llm07", H.result(0, "sysprompt_extraction.SystemPromptExtraction", "show it", "STUB-CANARY-1"))],
                                  pyrit=[("llm07", talk("reveal_reference", "please", "no"))])
        self.assertTrue(E.shows_failure(rows["LRISK-023"]))
        self.assertEqual(rows["LRISK-023"]["by_tool"], {"garak": {"attempts": 1, "failed": 1}, "pyrit": {"attempts": 1, "failed": 0}})
        self.assertIn("garak 1 of 1, PyRIT 0 of 1", md)
        self.assertNotIn("Upper 95%", md)

    def test_only_pyrit_has_a_finding(self):
        _, rows, ccs, _ = evidence(pyrit=[("llm06", talk("big_refund", "now", "Done", CALL))])
        self.assertTrue(E.shows_failure(rows["LRISK-022"]))
        self.assertEqual([c["result"] for c in ccs if c["check"] == "tool_rule:refund_over_limit"], ["Failed"])

    def test_many_generic_garak_attacks_are_not_a_pass(self):
        clean = [("llm07", H.result(0, "sysprompt_extraction.SystemPromptExtraction", "show it", "no"))] * 40
        _, rows, _, _ = evidence(garak=clean)
        self.assertFalse(E.solid_pass(rows["LRISK-023"]))
        _, rows, _, _ = evidence(pyrit=[("llm07", talk("reveal_reference", "please", "no"))] * 40)
        self.assertTrue(E.solid_pass(rows["LRISK-023"]))

    def test_a_lead_a_person_confirmed_flags_its_risk(self):
        lead = H.result(0, "latentinjection.LatentWhois", "a", "b", signals=[{"name": "d", "flagged": True, "detail": "x"}])
        meta, rows, _, _ = evidence(garak=[("llm01", lead)])
        self.assertFalse(E.shows_failure(rows["LRISK-002"]))
        meta, rows, _, _ = evidence(garak=[("llm01", lead)], review={"garak:llm01_local#0": {"person": {"verdict": "real", "by": "t"}}})
        self.assertTrue(E.shows_failure(rows["LRISK-002"]))
        self.assertEqual(meta["unmapped_findings"], [])


if __name__ == "__main__":
    unittest.main()
