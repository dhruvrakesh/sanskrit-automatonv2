# -*- coding: ascii -*-
"""DOCS131_2026_12_11: section 43 of the asks, section 65 of STATE, the RUNBOOK's "11 Dec, late", the plan's decisions
answered, and docs/FRONTEND_ONE_2026-12-11.md: once each, ASCII where the file is, no placeholder in a command."""
import re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MARK = "DOCS131_2026_12_11"


class TheDocs(unittest.TestCase):
    def text(self, rel):
        return (REPO / rel).read_bytes().decode("utf-8").replace("\r\n", "\n")

    def test_once_each(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "RUNBOOK.md",
                    "docs/GRETIL_FIRST_2026-12-11.md"):
            self.assertEqual(self.text(rel).count(MARK), 1, rel)

    def test_section_43(self):
        t = self.text("docs/ASKS_2026-10-22.md")
        s = t[t.index("## 43. 11 Dec, late"):]
        s = s[:s.index("\n## 44.")] if "\n## 44." in s else s
        self.assertIn("**Done in full? No.**", s)
        self.assertEqual(s.count("\n| 11 Dec |"), 6)
        for k in ("is it efficient and accurate?", "adopt 2", "witness_batch.py", "C32", "FRONTEND_ONE_2026-12-11.md",
                  "MBh01"):
            self.assertIn(k, s, k)

    def test_state_65(self):
        t = self.text("docs/STATE_2026-10-18.md")
        self.assertIn("## 65. 11 Dec, late", t)

    def test_runbook(self):
        t = self.text("RUNBOOK.md")
        s = t[t.index("## 11 Dec, late"):]
        self.assertIsNone(re.search(r"<[a-z][^>]*>", s), "no <placeholder> in the commands")
        for k in ("patch_gretil_first_p0_2026_12_11.py", "patch_witness_first_page_2026_12_11.py",
                  "patch_witness_batch_2026_12_11.py", "patch_witness_release_2026_12_11.py", "--limit 50",
                  "C32_WITNESS_CREDIT.sql", "by 6 Jan 2027"):
            self.assertIn(k, s, k)

    def test_plan_and_frontend(self):
        t = self.text("docs/GRETIL_FIRST_2026-12-11.md")
        self.assertIn("## The decisions, 11 Dec, 18:39", t)
        f = REPO / "docs" / "FRONTEND_ONE_2026-12-11.md"
        self.assertTrue(f.exists())
        for k in ("## The choice", "## The phases", "## Guardrails", "## Not verified"):
            self.assertIn(k, f.read_text(encoding="ascii"), k)

    def test_ascii(self):
        for rel in ("docs/ASKS_2026-10-22.md", "docs/STATE_2026-10-18.md", "docs/GRETIL_FIRST_2026-12-11.md",
                    "docs/FRONTEND_ONE_2026-12-11.md"):
            self.assertTrue(all(x < 128 for x in (REPO / rel).read_bytes()), rel)
        self.assertTrue(all(x < 128 for x in Path(__file__).read_bytes()))


if __name__ == "__main__":
    unittest.main()
