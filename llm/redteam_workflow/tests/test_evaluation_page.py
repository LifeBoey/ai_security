"""evaluation.html: complete, self-contained and safe, from the worked example."""
import re
import sys
import unittest
from pathlib import Path

LRC = Path(__file__).resolve().parents[2] / "lrc"
sys.path.insert(0, str(LRC))
import lrc_assessment as la  # noqa: E402
import lrc_html  # noqa: E402

DIR = LRC / "assessments/exampleco-2026-12-21-agent"


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html, cls.scope = lrc_html.page(DIR), la.scope(DIR)

    def test_every_scenario_and_control_is_there(self):
        ids = set(re.findall(r'id="([^"]+)"', self.html))
        want = {x["id"] for x in la.read(DIR, "residual.yaml")["scenarios"]} | {c["id"] for c in self.scope["controls_in_scope"]}
        self.assertEqual(want - ids, set())

    def test_every_link_inside_the_page_works(self):
        ids = set(re.findall(r'id="([^"]+)"', self.html))
        self.assertEqual({x for x in re.findall(r'href="#([^"]+)"', self.html)} - ids, set())

    def test_nothing_is_loaded_from_the_internet(self):
        self.assertIsNone(re.search(r'(src|href)="https?:|@import|url\(', self.html))

    def test_text_from_the_files_is_escaped(self):
        self.assertEqual(lrc_html.e('<script>"x"'), "&lt;script&gt;&quot;x&quot;")
        self.assertEqual(self.html.count("<script"), 1)


if __name__ == "__main__":
    unittest.main()
