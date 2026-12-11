# -*- coding: ascii -*-
"""VAMSA_ALIGN_FIX_2026_12_11. Two errors of G6c's alignment, asked on 20 Nov: the Kurma's Ayati stood in Yayati's
place (a name the other works give letter for letter now goes before one only like it), and the Brahmanda's Samksheya,
Kunti's son, stood at the dynasty's end (after the last name two lines share, a gap goes before a mismatch of the same
score; between two shared names the tie goes as before). The patcher needs the pin's patch first. Free; temp
folders only."""
import ast, json, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import vamsa_align as VA     # noqa: E402

MARK = "VAMSA_ALIGN_FIX_2026_12_11"


def st(a, rel, b, ch=1, ref=None):
    return {"ref": ref or "R%d" % ch, "a": a, "rel": rel, "b": b, "words": "tasya putrah", "doubt": False,
            "check": "verified", "chapter": ch}


def names(line):
    return [n for n, _r, _w in line]


class TheName(unittest.TestCase):
    def test_letter_for_letter_first(self):
        # Kurma 1,21.4: Nahusa's sons, Yayati and Ayati among them, neither with a son there
        sts = [st("Nahu\u1e63a", "son_of", "\u0100yu"), st("Yay\u0101ti", "son_of", "Nahu\u1e63a"),
               st("\u0100y\u0101ti", "son_of", "Nahu\u1e63a")]
        ps, kids = VA.tree(sts)
        self.assertGreaterEqual(VA.ratio(VA.nkey("\u0100y\u0101ti"), VA.nkey("Yay\u0101ti")), VA.SAME, "only like it")
        self.assertEqual(names(VA.line_from("\u0100yu", ps, kids, ["Nahu\u1e63a", "Yay\u0101ti"]))[-1], "Yay\u0101ti")
        self.assertEqual(names(VA.line_from("\u0100yu", ps, kids, ["Nahu\u1e63a", "\u0100y\u0101ti"]))[-1],
                         "\u0100y\u0101ti", "the one the others give, whichever it is")

    def test_most_shared_still_first(self):
        sts = [st("Jahnu", "son_of", "Kuru"), st("Par\u012bk\u1e63it", "son_of", "Kuru"),
               st("Suratha", "son_of", "Jahnu"), st("Vid\u016bratha", "son_of", "Suratha"),
               st("Janamejaya", "son_of", "Par\u012bk\u1e63it")]
        ps, kids = VA.tree(sts)
        # two names like the others' beat one name the same: the count first, the letters only on a tie
        self.assertEqual(names(VA.line_from("Kuru", ps, kids, ["Surata", "Vidurata", "Janamejaya"])),
                         ["Kuru", "Jahnu", "Suratha", "Vid\u016bratha"])


class TheOrder(unittest.TestCase):
    def test_only_ties_change(self):
        # a longer line still goes before a shorter one with a name given letter for letter
        sts = [st("Yay\u0101ti", "son_of", "Nahu\u1e63a"), st("\u0100y\u0101ti", "son_of", "Nahu\u1e63a"),
               st("Kuru", "son_of", "\u0100y\u0101ti"), st("Jahnu", "son_of", "Kuru")]
        ps, kids = VA.tree(sts)
        self.assertEqual(names(VA.line_from("Nahu\u1e63a", ps, kids, ["Yay\u0101ti"])),
                         ["Nahu\u1e63a", "\u0100y\u0101ti", "Kuru", "Jahnu"])


class TheTail(unittest.TestCase):
    def test_a_last_name_next_to_the_last_shared(self):
        cols = ["Sahasrajit", "Satajit", "Haihaya", "Dharmanetra", "Kunti", "Sahanji", "Mahismat", "Bhadrasrenya"]
        b = ["Sahasrajit", "Satajit", "Haihaya", "Dharmanetra", "Kunti", "Samksheya"]
        al = VA.align(cols, b)
        self.assertIn((5, 5), al, al)
        self.assertEqual([x for x in al if x[0] is None], [], al)

    def test_between_two_shared_as_before(self):
        self.assertEqual(VA.align(["A", "Bee", "Cee", "Dee"], ["A", "Xox", "Dee"]),
                         [(0, 0), (1, None), (2, 1), (3, 2)])
        self.assertEqual(VA.align(["Kuru", "Jahnu", "Suratha"], ["Kuru", "Suratha"]), [(0, 0), (1, None), (2, 1)])

    def test_the_table(self):
        L = lambda *ns: [(n, "R", "w") for n in ns]
        t = VA.table({"bndp2": L("Sahasrajit", "Satajit", "Haihaya", "Dharmanetra", "Kunti", "Samksheya"),
                      "vip4": L("Sahasrajit", "Satajit", "Haihaya", "Dharma", "Dharmanetra", "Kunti", "Sahajit",
                                "Mahismat", "Bhadrasrenya")})
        gen = [r["gen"] for r in t["rows"] if "bndp2" in r["cells"] and r["cells"]["bndp2"][0] == "Samksheya"]
        self.assertEqual(gen, [6], "Kunti's son, a generation below Kunti")
        self.assertEqual(len(t["rows"]), 9)


class ThePatcher(unittest.TestCase):
    def patcher(self):
        return REPO / "scripts" / "patch_vamsa_align_fix_2026_12_11.py"

    def test_needs_the_pin_first(self):
        src = self.patcher().read_text(encoding="ascii")
        req = ast.literal_eval(src.split("REQUIRES = ", 1)[1].split("   #", 1)[0])
        self.assertEqual(req, {"scripts/vamsa_findings.py": "VAMSA_FINDINGS_PIN_2026_12_11"})

    def test_replays_once(self):
        # each file as it is now, the patcher's edits taken back, gives a file without the mark; the edits again, now
        src = self.patcher().read_text(encoding="ascii")
        ns = {}
        exec(src.split("\ndef nl_of")[0], ns)
        for rel in ns["FILES"]:
            now = (REPO / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
            if MARK not in now:
                self.skipTest("not applied here")
            mine = [e for e in ns["E"] if e[0] == rel]
            back = now
            for f, n, old, new in reversed(mine):
                self.assertEqual(back.count(new), 1, (rel, n))
                back = back.replace(new, old)
            self.assertNotIn(MARK, back, rel)
            fwd = back
            for f, n, old, new in mine:
                self.assertEqual(fwd.count(old), 1, (rel, n))
                fwd = fwd.replace(old, new)
            self.assertEqual(fwd, now, rel)


class TheFiles(unittest.TestCase):
    def test_ascii_and_mark(self):
        for f in (REPO / "scripts" / "vamsa_align.py", Path(__file__)):
            b = f.read_bytes()
            self.assertTrue(all(x < 128 for x in b), f.name)
            self.assertIn(MARK.encode(), b)


if __name__ == "__main__":
    unittest.main()
