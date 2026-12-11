# -*- coding: ascii -*-
"""DOCS128_2026_12_11: section 40 of the asks, section 62 of STATE, the RUNBOOK's "11 Dec"; each once, ASCII where the
file is, the order of the steps (the pin before the new alignment)."""
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS128_2026_12_11"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_once_each(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "RUNBOOK.md"):
            self.assertEqual(self.text(rel).count(MARK), 1, rel)

    def test_asks(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 40. 11 Dec"):]
        s = s[:s.index("\n## 41.")] if "\n## 41." in s else s   # DOCS129_2026_12_11: section 41 follows
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 11 Dec |"), 10)
        for k in ("haihaya 2, puru 4, solar 5, turvasu 2", "$58.89", "836i86dFy8ucFyE5eXe2CY",
                  "the same 48 failing"):
            self.assertIn(k, s, k)

    def test_runbook_order(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 11 Dec: the findings pinned"):]
        self.assertLess(s.index("vamsa_findings.py\n   --pin"), s.index("patch_vamsa_align_fix_2026_12_11.py --check"))
        self.assertLess(s.index("vamsa_align.py` (10"), s.index("--again --yes"))
        self.assertIn("Only with a Claude credit", s)
        self.assertIn("Only with a Claude credit", s)

    def test_state_and_ascii(self):
        self.assertIn("## 62. 11 Dec", self.text("docs/STATE_2026-10-18.md"))
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", Path(__file__)):
            b = (REPO / rel).read_bytes() if isinstance(rel, str) else rel.read_bytes()
            self.assertTrue(all(x < 128 for x in b), str(rel))


if __name__ == "__main__":
    unittest.main()
