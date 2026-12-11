# -*- coding: ascii -*-
"""DOCS130_2026_12_11: section 42 of the asks, section 64 of STATE, the RUNBOOK's "11 Dec, night", and the plan
docs/GRETIL_FIRST_2026-12-11.md: once each, ASCII where the file is, no placeholder in a command."""
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS130_2026_12_11"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_once_each(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "RUNBOOK.md"):
            self.assertEqual(self.text(rel).count(MARK), 1, rel)

    def test_section_42(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 42. 11 Dec, night"):]
        s = s[:s.index("\n## 43.")] if "\n## 43." in s else s
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 11 Dec |"), 6)
        for k in ("11 approved on 19 Nov", "repair_auto.py (230)", "GRETIL_FIRST_2026-12-11.md", "The Professor"):
            self.assertIn(k, s, k)

    def test_runbook_no_placeholder(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 11 Dec, night"):]
        self.assertIsNone(re.search(r"<[a-z][^>]*>", s), "no <placeholder> in the commands")
        self.assertIn("SA_CLAUDE_CREDIT_SINCE=2026-12-11", s)

    def test_the_plan(self):
        t = self.text("docs/GRETIL_FIRST_2026-12-11.md")
        for k in ("## Phase 0", "## Phase 1", "## Phase 2", "## Phase 3", "## Phase 4", "## Decisions for the owner"):
            self.assertIn(k, t, k)
        self.assertTrue(all(x < 128 for x in (REPO / "docs" / "GRETIL_FIRST_2026-12-11.md").read_bytes()))

    def test_ascii(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md"):
            self.assertTrue(all(x < 128 for x in (REPO / rel).read_bytes()), rel)
        self.assertTrue(all(x < 128 for x in Path(__file__).read_bytes()))


if __name__ == "__main__":
    unittest.main()
