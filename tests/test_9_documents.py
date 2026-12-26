"""The documents and pages: links, numbers, the ten steps, and the claims that they make."""
import json
import re
import unittest
from pathlib import Path

from tools import analyse, states

ROOT = Path(__file__).resolve().parent.parent
read = lambda name: (ROOT / name).read_text(encoding="utf-8")


class Documents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = analyse.summarise(ROOT / "results")
        cls.at = staticmethod(lambda d, p="turns", loss=0, thief="later": cls.s["grid"][f"{d}/{p}/{loss}"][thief])

    def test_every_link_to_a_file_works(self):
        for name in ("README.md", "REPORT.md", "docs/states.md"):
            targets = re.findall(r"\]\((?!https?:)([^)#]+)\)", read(name))
            for target in targets:
                self.assertTrue(((ROOT / name).parent / target).exists(), f"{name}: {target}")
        self.assertGreater(len(re.findall(r"\]\((?!https?:)", read("README.md"))), 8)

    def test_the_state_table_is_up_to_date(self):
        self.assertEqual(read("docs/states.md"), states.text())

    def test_the_saved_summary_belongs_to_the_saved_runs(self):
        saved = json.loads(read("results/summary.json"))
        now = json.loads(json.dumps(self.s))
        for part in ("grid", "delay", "checker", "soak", "real", "kem", "same", "demo"):
            self.assertEqual(saved[part], now[part], part)

    def test_the_pages_and_documents_carry_the_numbers_of_the_saved_runs(self):
        main = str(int(self.at("pieces32")["median"] + 0.5))
        for name in ("README.md", "REPORT.md", "results.html", "story.html", "project.json"):
            self.assertRegex(read(name), rf"\b{main}\b", name)
        for name in ("README.md", "REPORT.md"):
            self.assertNotRegex(read(name), r"<!-- saved: \w+ -->\n<!-- end -->", f"{name} has an empty place")

    def test_all_ten_steps_are_in_the_picture_the_readme_and_the_story(self):
        picture, story, readme = read("docs/architecture.svg"), read("story.html"), read("README.md")
        for step in range(1, 11):
            self.assertRegex(picture, rf">{step}</text>")
            self.assertRegex(readme, rf"(?m)^{step}\. ")
        for words in ("Ana writes", "A super key makes the little keys fresh", "so we cut it up", "One small piece goes with each note", "Ana locks her note",
                      "The post brings the note", "Bo collects pieces", "Rocky makes one copy", "Which notes can he read", "score board"):
            self.assertIn(words, story)

    def test_the_pages_load_nothing_from_elsewhere(self):
        for name in ("results.html", "story.html"):
            self.assertEqual(re.findall(r"""(?:src|srcset)\s*=\s*["']?https?:|url\(\s*["']?https?:|@import|<link|<iframe""", read(name)), [], name)

    def test_the_findings_in_the_text_hold_in_the_saved_runs(self):
        """If a new run changes the picture, the words in README, REPORT and on the page must change too."""
        at, extra = self.at, lambda d: self.s["grid"][f"{d}/turns/0"]
        for p in analyse.PATTERNS:                     # larger pieces, shorter exposure, in every pattern
            order = [at(d, p)["median"] for d in ("pieces32", "pieces64", "pieces128", "whole")]
            self.assertEqual(order, sorted(order, reverse=True), p)
            self.assertGreater(at("pieces32", p, 0.5)["median"], at("pieces32", p)["median"], p)  # losses slow it down
        self.assertGreater(at("pieces32", "ninety")["median"], 2 * at("pieces32")["median"])
        self.assertLess(at("every50")["median"], at("pieces32")["median"])                       # the whole key every 50 heals sooner
        self.assertGreater(extra("every50")["extra_max"], 1000)                                  # ... with some very large messages
        self.assertLess(extra("pieces32")["extra_max"], 45)
        for cell in self.s["grid"].items():
            never = cell[1]["later"]["never"]
            self.assertEqual(never, cell[1]["thefts"] if cell[0].startswith("classical") else 0, cell[0])
            self.assertEqual(cell[1]["thefts"], 1024, cell[0])
        self.assertLess(at("pieces32", thief="today")["median"], 5)
        self.assertTrue(json.loads(read("project.json"))["answer"])


if __name__ == "__main__":
    unittest.main()
