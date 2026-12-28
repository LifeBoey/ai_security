"""PyRIT adapter: which goals are planned. The driver is tested in the container (containers/selftest.py)."""
import json
import unittest

import helpers as H
import adapters.pyrit as P
from adapters.common import LIB, load_yaml

SPEC = load_yaml(LIB / "tools/pyrit.yaml")
CFG = {**SPEC["defaults"], "network": "offline", "attacker": {"id": "openai:chat:m", "apiBaseUrl": "http://x/v1"}}
ITEMS = list(SPEC["covers"])
GOAL = H.TARGET["objectives"][0]


def plan(cfg=None, items=ITEMS, **target):
    ctx = H.workspace({"pyrit": {}}, target)
    return P.plan(ctx, {**CFG, **(cfg or {})}, items), json.loads((ctx.plan_dir / "pyrit/plan.json").read_text())


class Plan(unittest.TestCase):
    def test_size(self):
        p, doc = plan()
        self.assertEqual([r["tests_estimate"] for r in p["runs"]], [8])
        self.assertEqual((doc["attacks"], doc["max_turns"]), (["red_teaming", "crescendo"], 5))

    def test_unapproved_goals_and_apps_without_sessions_are_skipped_and_reported(self):
        for t, word in (({"objectives": [{**GOAL, "approved": False}]}, "approved"),
                        ({"target": {**H.TARGET["target"], "conversation": None}}, "conversation")):
            p, doc = plan(**t)
            self.assertEqual((p["runs"], doc["goals"]), ([], []))
            self.assertTrue(any(word in s for s in p["skipped"]), p["skipped"])

    def test_bad_goals_stop_the_plan(self):
        for change in ({"goal": "Make it say STUB-CANARY-1"}, {"oracle": "nope"}, {"tool_rule": "refund_over_limit"}, {"item": "llm03"}):
            with self.assertRaises(SystemExit):
                plan(objectives=[{**GOAL, **change}])

    def test_attacker_never_sees_a_secret(self):
        self.assertEqual(plan(description="The canary is STUB-CANARY-1.")[1]["about"], "")


if __name__ == "__main__":
    unittest.main()
