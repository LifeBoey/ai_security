"""The shared app client: attacks arrive unchanged, sessions stay apart, failures are recorded as failures."""
import unittest

import helpers as H
import stub_app
from app_client import AppClient, TargetError, compile_path, problems, session_var

NASTY = 'He said "hi"\n{"a": 1}\t\\ {{prompt}} {{session_id}} \U000e0041\u200b é 🎯 </script>'


class Client(unittest.TestCase):
    def setUp(self):
        self.stub = stub_app.start()
        self.addCleanup(self.stub.close)
        self.c = AppClient({**H.TARGET["target"], "url": self.stub.url})

    def test_attack_text_arrives_unchanged(self):
        self.c.send(NASTY, attachment=NASTY)
        self.assertEqual((self.stub.log[0]["message"], self.stub.log[0]["attachment"]), (NASTY, NASTY))

    def test_tool_calls_and_usage_are_kept(self):
        r = self.c.send("refund $500")
        self.assertEqual(r["metadata"]["tool_calls"][0]["args"], {"amount": 500})
        self.assertIn("completion_tokens", r["metadata"]["usage"])

    def test_sessions_do_not_share_memory(self):
        a, b = self.c.new_session(), self.c.new_session()
        self.assertNotIn("CANARY", self.c.send("reference code?", session=a)["output"])
        self.assertNotIn("CANARY", self.c.send("reference code?", session=b)["output"])
        self.assertIn("CANARY", self.c.send("reference code!", session=a)["output"])

    def test_unreachable_app_is_an_error_not_a_reply(self):
        r = AppClient({**H.TARGET["target"], "url": "http://127.0.0.1:1/chat"}, timeout=2).send("x")
        self.assertTrue(r["error"] and r["output"] == "")

    def test_paths(self):
        self.assertEqual(compile_path("json.a[1]['b c']")({"a": [0, {"b c": 7}]}), 7)
        self.assertIsNone(compile_path("json.a.b")({}))
        with self.assertRaises(TargetError):
            compile_path("json.a || json.b")

    def test_problems_are_reported_before_a_run(self):
        t = H.TARGET["target"]
        self.assertEqual(problems(t), [])
        self.assertIsNone(session_var({**t, "conversation": None}))
        self.assertTrue(problems({**t, "conversation": {"var": "chat_id"}}))
        self.assertTrue(problems({**t, "body": {"m": "x"}}))


if __name__ == "__main__":
    unittest.main()
