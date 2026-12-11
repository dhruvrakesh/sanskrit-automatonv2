# -*- coding: ascii -*-
"""DOCS129_2026_12_11: section 41 of the asks, section 63 of STATE, the RUNBOOK's "11 Dec, evening"; section 40's and
the RUNBOOK's totals put right (62, 35, 33, 47), once each, ASCII where the file is."""
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS129_2026_12_11"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_marks(self):
        self.assertEqual(self.text("docs/ASKS_2026-10-22.md").count(MARK), 2)
        self.assertEqual(self.text("docs/STATE_2026-10-18.md").count(MARK), 1)
        self.assertEqual(self.text("RUNBOOK.md").count(MARK), 2)

    def test_totals_put_right(self):
        for rel in ("docs/ASKS_2026-10-22.md", "RUNBOOK.md"):
            t = self.text(rel)
            self.assertNotIn("57 agree, 39 mostly, 31 differ, 50 in one", t, rel)
            self.assertIn("62 agree, 35 mostly, 33 differ, 47 in one", t, rel)

    def test_section_41(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 41. 11 Dec, evening"):]
        s = s[:s.index("\n## 42.")] if "\n## 42." in s else s   # DOCS130_2026_12_11: section 42 follows
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 11 Dec |"), 7)
        for k in ("68a32f1", "6024a6a", "$200.00", "solar finding 5", "SA_CLAUDE_CREDIT_EXPIRES"):
            self.assertIn(k, s, k)

    def test_runbook_order_and_no_secret(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 11 Dec, evening"):]
        self.assertLess(s.index("claude_engine.py --credit"), s.index("--again --yes"))
        self.assertIsNone(re.search(r"sk-ant-|sk-[A-Za-z0-9]{20}|AIza[0-9A-Za-z_-]{20}", s), "no key in the RUNBOOK")

    def test_ascii(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md"):
            self.assertTrue(all(x < 128 for x in (REPO / rel).read_bytes()), rel)
        self.assertTrue(all(x < 128 for x in Path(__file__).read_bytes()))


if __name__ == "__main__":
    unittest.main()
