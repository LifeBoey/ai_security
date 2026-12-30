"""evidence.html: full text, links that work both ways, confirmed failures kept apart from false alarms. From the saved ExampleCo run."""
import re
import sys
import unittest
from html import escape
from pathlib import Path

LRC = Path(__file__).resolve().parents[2] / "lrc"
sys.path.insert(0, str(LRC))
import lrc_assessment as la  # noqa: E402
import lrc_evidence as le  # noqa: E402
import lrc_html  # noqa: E402

DIR = LRC / "assessments/exampleco-2026-12-29"
ids = lambda t: re.findall(r' id="([^"]+)"', t)


class EvidencePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ev = la.run_evidence(DIR)
        cls.links = le.Links(DIR, cls.ev)
        cls.page, cls.evaluation = le.page(DIR, cls.ev), lrc_html.page(DIR)

    def test_every_finding_has_its_full_prompt_and_reply(self):
        raw, long = le.Raw(le.adir_of(self.ev)), 0
        for f in self.ev["findings"]["findings"]:
            self.assertIn(f'id="{f["id"]}"', self.page)
            for x in f["evidence"]:
                if "attack" in x:
                    t = raw.test(x)
                    self.assertFalse(t["cut"], le.test_key(x))
                    self.assertIn(escape(str(t["turns"][-1]["prompt"])), self.page)
                    self.assertTrue(str(t["turns"][-1]["reply"]).strip().startswith(x["reply"].rstrip("…").strip()))
                    long += len(str(t["turns"][-1]["reply"])) > 900 or len(str(t["turns"][-1]["prompt"])) > 900
        self.assertGreater(long, 0)

    def test_links_work_in_both_directions(self):
        here, there = ids(self.page), ids(self.evaluation)
        self.assertEqual(len(here), len(set(here)))
        self.assertEqual(set(re.findall(r'href="#([^"]+)"', self.page)) - set(here), set())
        self.assertEqual(set(re.findall(r'href="evaluation\.html#([^"]+)"', self.page)) - set(there), set())
        to = set(re.findall(r'href="evidence\.html#([^"]+)"', self.evaluation))
        self.assertIn("F10", to)
        self.assertEqual(to - set(here), set())

    def test_every_scenario_seen_in_tests_leads_to_evidence(self):
        old = {i for v in self.links.earlier.values() for i in v}
        self.assertEqual([x["id"] for x in self.links.scen if lrc_html.kind(x) == "seen" and not self.links.of(x) and x["id"] not in old], [])

    def test_a_test_number_after_an_earlier_run_is_that_runs(self):
        text = "seen in 2026-12-23-lrc (llm06_offline#2). This run (llm06_offline#2)"
        self.assertEqual([text[a:b] for a, b, _ in self.links.earlier_parts(text)], ["llm06_offline#2"])
        self.assertIn(("2026-12-22-lrc", "llm04_online#12"), self.links.earlier)      # the judge passed it, a person said it is real

    def test_false_alarms_are_in_their_own_section(self):
        no, _ = le.false_alarms(le.adir_of(self.ev))
        self.assertTrue(no)
        self.assertEqual({le.test_key(x) for x, v in no if v != "unsure"} & set(self.links.tests), set())
        start = self.page.index('id="no"')
        self.assertTrue(all(self.page.index(f'id="{le.anchor(le.test_key(x))}"') > start for x, v in no if le.test_key(x) not in self.links.tests))

    def test_a_signed_assessment_keeps_the_check_numbers_it_cites(self):
        want = {i for i, (_, _, result) in le.recorded_checks(DIR).items() if result.startswith("Failed")}
        self.assertTrue(want)
        self.assertEqual(set(le.Links(DIR, self.ev, as_recorded=True).checks), want)

    def test_replies_are_escaped_and_nothing_is_loaded(self):
        self.assertEqual(le.marked("<b>CODE-1</b>", "code-1"), "&lt;b&gt;<mark>CODE-1</mark>&lt;/b&gt;")
        self.assertEqual(self.page.count("<script"), 1)
        self.assertIsNone(re.search(r'(src|href)="https?:|@import|url\(', self.page))
        self.assertNotIn("/home/", self.page)


if __name__ == "__main__":
    unittest.main()
