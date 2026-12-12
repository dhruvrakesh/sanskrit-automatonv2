# -*- coding: ascii -*-
"""DOCS132_2026_12_11: section 44 of the asks, section 66 of STATE, the RUNBOOK's "11 Dec, before midnight", the
plan's note on one translation per passage, and docs/UNTOUCHED_2026-12-11.md: once each, ASCII where the file is, no
placeholder in a command."""
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS132_2026_12_11"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_once_each(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "RUNBOOK.md",
                    "docs/GRETIL_FIRST_2026-12-11.md"):
            self.assertEqual(self.text(rel).count(MARK), 1, rel)

    def test_section_44(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 44. 11 Dec, before midnight"):]
        s = s[:s.index("\n## 45.")] if "\n## 45." in s else s
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 11 Dec |"), 7)
        for k in ("Kanda 14.4-14.9", "6,645", "TRANSLATED_ELSEWHERE_2026_12_11", "UNTOUCHED_2026-12-11.md",
                  "Cosmic Software", "DESK_BATCHES_2026_12_11", "MBh01"):
            self.assertIn(k, s, k)

    def test_state_66(self):
        self.assertIn("## 66. 11 Dec, before midnight", self.text("docs/STATE_2026-10-18.md"))

    def test_runbook(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 11 Dec, before midnight"):]
        self.assertIsNone(re.search(r"<[a-z][^>]*>", s), "no <placeholder> in the commands")
        for k in ("patch_translated_elsewhere_2026_12_11.py", "patch_desk_batches_2026_12_11.py",
                  "patch_srangam_admin_status_c30c_2026_12_11.py", "patch_srangam_witness_credit_2026_12_11.py",
                  "--limit 50", "by 6 Jan 2027", "--withdraw"):
            self.assertIn(k, s, k)

    def test_plan_and_untouched(self):
        self.assertIn("## One translation per passage", self.text("docs/GRETIL_FIRST_2026-12-11.md"))
        u = self.text("docs/UNTOUCHED_2026-12-11.md")
        for k in ("## Ranked", "## Overlap groups", "Samba and Saura", "Lalitavistara", "Aufrecht"):
            self.assertIn(k, u, k)

    def test_ascii(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "docs/GRETIL_FIRST_2026-12-11.md"):
            self.assertTrue(all(x < 128 for x in (REPO / rel).read_bytes()), rel)
        self.assertTrue(all(x < 128 for x in Path(__file__).read_bytes()))


if __name__ == "__main__":
    unittest.main()
