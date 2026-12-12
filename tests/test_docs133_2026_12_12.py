# -*- coding: ascii -*-
"""DOCS133_2026_12_12: section 45 of the asks, section 67 of STATE and the RUNBOOK's "12 Dec, morning": once each,
ASCII, no placeholder in a command."""
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS133_2026_12_12"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_once_each(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "RUNBOOK.md"):
            self.assertEqual(self.text(rel).count(MARK), 1, rel)

    def test_section_45(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 45. 12 Dec, morning"):]
        s = s[:s.index("\n## 46.")] if "\n## 46." in s else s
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 12 Dec |"), 7)
        for k in ("$19.42", "11,986", "witness_quality.py", "DESK_GENEALOGY_2026_12_12", "C30c", "85.5%"):
            self.assertIn(k, s, k)

    def test_state_67(self):
        self.assertIn("## 67. 12 Dec, morning", self.text("docs/STATE_2026-10-18.md"))

    def test_runbook(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 12 Dec, morning"):]
        self.assertIsNone(re.search(r"<[a-z][^>]*>", s), "no <placeholder> in the commands")
        for k in ("--collect --yes", "context_post_batches_20261212.db", "patch_desk_genealogy_2026_12_12.py",
                  "witness_quality.py --batches", "C32_WITNESS_CREDIT.sql", "--release"):
            self.assertIn(k, s, k)

    def test_ascii(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md"):
            self.assertTrue(all(x < 128 for x in (REPO / rel).read_bytes()), rel)
        self.assertTrue(all(x < 128 for x in Path(__file__).read_bytes()))


if __name__ == "__main__":
    unittest.main()
