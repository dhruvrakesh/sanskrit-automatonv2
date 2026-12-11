# -*- coding: ascii -*-
"""VAMSA_FINDINGS_PIN_2026_12_11 and VAMSA_FINDINGS_V3_2026_12_11. A reading keeps the generations it was read
against (gens; --pin once for the readings of 19 Nov, only when today's alignment is theirs); the site's build holds
back a finding whose generation or verse stands elsewhere now, and says which and why; a reading without them, older
than the alignment, is held back whole. The checker's v3: a cited generation counts its texts' verses, and the desk's
own words are shown as a warning (never a refusal); a reading of v2 stays read. No API, no database; temp folders."""
import hashlib, io, json, os, sqlite3, sys, tempfile, types, unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import vamsa_findings as F   # noqa: E402
import index_sync as ix      # noqa: E402

MARK = "VAMSA_FINDINGS_PIN_2026_12_11"
V3 = "VAMSA_FINDINGS_V3_2026_12_11"


def gen(n, name, cells):
    return {"gen": n, "status": "agree", "name": name,
            "cells": {w: {"name": nm, "ref": ref} for w, (nm, ref) in cells.items()}}


THEN = [gen(0, "Kunti", {"bndp2": ("Kunti", "BndP 2,69.4"), "vip4": ("Kunti", "ViP 4,11.8")}),
        gen(1, "Sahajit", {"vip4": ("Sahajit", "ViP 4,11.9")}),
        gen(2, "Mahismat", {"vip4": ("Mahismat", "ViP 4,11.9")}),
        gen(3, "Bhadrasrenya", {"vip4": ("Bhadrasrenya", "ViP 4,11.10"), "bndp2": ("Samksheya", "BndP 2,69.5")})]
NOW = [gen(0, "Kunti", {"bndp2": ("Kunti", "BndP 2,69.4"), "vip4": ("Kunti", "ViP 4,11.8")}),
       gen(1, "Sahajit", {"vip4": ("Sahajit", "ViP 4,11.9"), "bndp2": ("Samksheya", "BndP 2,69.5")}),
       gen(2, "Mahismat", {"vip4": ("Mahismat", "ViP 4,11.9")}),
       gen(3, "Bhadrasrenya", {"vip4": ("Bhadrasrenya", "ViP 4,11.10")})]


def finding(n, cites, status="approved"):
    return {"n": n, "kind": "agreement", "text": "Finding %d in our own words, long enough to pass." % n,
            "cites": cites, "problems": [], "warnings": [], "status": status, "reviewed_at": "2026-11-19T15:00:00"}


class TheGenerations(unittest.TestCase):
    def test_gens_of(self):
        g = F.gens_of({"rows": THEN})
        self.assertEqual(g[3], {"gen": 3, "name": "Bhadrasrenya", "status": "agree",
                                "refs": {"bndp2": "BndP 2,69.5", "vip4": "ViP 4,11.10"}})

    def test_nothing_moved(self):
        pinned = F.gens_of({"rows": THEN})
        for f in (finding(1, ["g:0", "g:3", "v:bndp2:BndP 2,69.5", "v:vip4:ViP 4,11.9", "pi:9", "r:x:1:1", "l:3"]),):
            self.assertEqual(ix.moved(f, pinned, THEN), [])

    def test_what_moved(self):
        pinned = F.gens_of({"rows": THEN})
        self.assertEqual(ix.moved(finding(1, ["g:0", "v:vip4:ViP 4,11.9"]), pinned, NOW), [],
                         "a verse naming two generations, the same two")
        self.assertEqual(ix.moved(finding(2, ["g:3"]), pinned, NOW),
                         ["g:3 (Bhadrasrenya): a text's name there is gone or another"])
        self.assertEqual(ix.moved(finding(7, ["g:1"]), pinned, NOW), [], "a text that joins is not a move")
        most = [NOW[0], dict(NOW[1], status="most")] + NOW[2:]
        self.assertEqual(ix.moved(finding(8, ["g:1"]), pinned, most), ["g:1 (Sahajit) was agree, now most"])
        later = NOW[:2] + [gen(2, "Mahismat", {"vip4": ("Mahismat", "ViP 4,11.8")})] + NOW[3:]
        self.assertEqual(ix.moved(finding(9, ["v:vip4:ViP 4,11.8"]), pinned, later), [],
                         "the first generation of a verse, the one the site shows, is the same")
        self.assertEqual(ix.moved(finding(10, ["g:1"]), [{"gen": 1, "name": "Sahajit", "refs": "bad"}], NOW), [],
                         "a file written by hand does not stop the sync")
        self.assertEqual(ix.moved(finding(3, ["v:bndp2:BndP 2,69.5"]), pinned, NOW),
                         ["v:bndp2:BndP 2,69.5 was in generation 3, now 1"])
        renamed = [dict(NOW[0], name="Kuntibhoja")] + NOW[1:]
        self.assertEqual(ix.moved(finding(4, ["g:0"]), pinned, renamed), ["g:0 was Kunti, now Kuntibhoja"])
        self.assertEqual(ix.moved(finding(5, ["g:3"]), pinned, NOW[:3]), ["g:3: not in the alignment now"])
        self.assertEqual(ix.moved(finding(6, ["v:vip4:ViP 4,11.10"]), pinned, NOW[:3]),
                         ["v:vip4:ViP 4,11.10 was in generation 3, now none"])


class TheSite(unittest.TestCase):
    def write(self, d, rec):
        Path(d, "haihaya.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")

    def rec(self, **kw):
        r = {"dynasty": "haihaya", "prompt_version": "vamsa-findings-v2", "model": "m", "at": "2026-11-19T12:52:26",
             "ids": {}, "findings": [finding(1, ["g:0"]), finding(2, ["g:3"]), finding(3, ["v:bndp2:BndP 2,69.5"]),
                                     finding(4, ["g:1"], "dropped")]}
        r.update(kw)
        return r

    def test_pinned_held_and_said(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, self.rec(gens=F.gens_of({"rows": THEN})))
            del ix.HELD[:]
            out = ix.findings_for(d, "haihaya", NOW, {}, "", "2026-12-11T10:00:00")
            self.assertEqual([f["n"] for f in out], [1])
            self.assertEqual([(s, n) for s, n, _w in ix.HELD], [("haihaya", 2), ("haihaya", 3)])
            del ix.HELD[:]
            self.assertEqual([f["n"] for f in ix.findings_for(d, "haihaya", THEN, {}, "", "2026-12-11T10:00:00")],
                             [1, 2, 3], "against the alignment they were read on: all")
            self.assertEqual(ix.HELD, [])

    def test_not_pinned(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, self.rec())
            del ix.HELD[:]
            self.assertEqual([f["n"] for f in ix.findings_for(d, "haihaya", NOW, {}, "", "2026-11-17T23:34:37")],
                             [1, 2, 3], "the alignment older than the reading: as before")
            self.assertEqual([f["n"] for f in ix.findings_for(d, "haihaya", NOW, {}, "")], [1, 2, 3], "no time: as before")
            self.assertEqual(ix.findings_for(d, "haihaya", NOW, {}, "", "2026-12-11T10:00:00"), [])
            self.assertEqual(len(ix.HELD), 3)
            self.assertIn("its generations not kept", ix.HELD[0][2])

    def test_vamsa_rows_starts_afresh(self):
        ix.HELD.append(("x", 1, "y"))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(ix.vamsa_rows(d, [], {}, {}, [], {}, {}, d), [])
        self.assertEqual(ix.HELD, [])


class ThePin(unittest.TestCase):
    def pack(self, key="haihaya", text="PACK", at="2026-11-17T23:34:37"):
        return {"key": key, "text": text, "gens": F.gens_of({"rows": THEN}), "aligned_at": at}

    def run_pin(self, d, packs):
        a = types.SimpleNamespace(out=d)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = F.do_pin(a, packs)
        return rc, buf.getvalue()

    def stored(self, at="2026-11-19T12:52:26", text="PACK", **kw):
        r = {"dynasty": "haihaya", "at": at, "pack": {"digest": hashlib.md5(text.encode("utf-8")).hexdigest()},
             "findings": [finding(1, ["g:0"])]}
        r.update(kw)
        return r

    def test_by_time_and_by_digest(self):
        with tempfile.TemporaryDirectory() as d:
            F.store(d, "haihaya", self.stored(text="OTHER"))
            rc, out = self.run_pin(d, [self.pack()])
            self.assertEqual(rc, 0, out)
            got = F.stored(d, "haihaya")
            self.assertEqual((len(got["gens"]), got["aligned_at"], got["pinned"]["by"]),
                             (4, "2026-11-17T23:34:37", "the alignment before the reading"))
            rc, out = self.run_pin(d, [self.pack()])
            self.assertIn("1 pinned already", out)
        with tempfile.TemporaryDirectory() as d:
            F.store(d, "haihaya", self.stored())
            rc, out = self.run_pin(d, [self.pack(at="2026-12-11T10:00:00")])
            self.assertEqual((rc, F.stored(d, "haihaya")["pinned"]["by"]), (0, "the pack's digest"))

    def test_refused_when_the_alignment_is_newer(self):
        with tempfile.TemporaryDirectory() as d:
            F.store(d, "haihaya", self.stored(text="OTHER"))
            rc, out = self.run_pin(d, [self.pack(at="2026-12-11T10:00:00")])
            self.assertEqual(rc, 1)
            self.assertNotIn("gens", F.stored(d, "haihaya"))
            self.assertIn("--dynasty haihaya --again --yes", out)

    def test_a_new_reading_keeps_them(self):
        src = (REPO / "scripts" / "vamsa_findings.py").read_text(encoding="ascii")
        self.assertIn('"gens": p.get("gens") or [], "aligned_at": p.get("aligned_at") or ""}', src)


class TheFailedCall(unittest.TestCase):
    def test_never_over_a_reading_with_findings(self):
        sys.path.insert(0, str(REPO / "tests"))
        import test_vamsa_findings_2026_11_19 as T19

        class Boom:
            def create(self, *a, **k):
                raise RuntimeError("the API is down")
        with tempfile.TemporaryDirectory() as d:
            a = types.SimpleNamespace(out=d, exports=d, model=F.MODEL, effort=F.EFFORT, max_usd=3.0, again=True,
                                      db=":memory:", replace_approved=True)   # VAMSA_FINDINGS_KEEP_2026_12_11
            F.store(d, "kuru", {"dynasty": "kuru", "prompt_version": "vamsa-findings-v2", "findings": [finding(1, ["g:0"])]})
            con = sqlite3.connect(":memory:")
            try:
                with redirect_stdout(io.StringIO()):
                    F.do_run(a, [F.pack_of(T19.VAM, T19.INP)], set(), client=Boom(), con=con)
            finally:
                con.close()
            got = F.stored(d, "kuru")
            self.assertNotIn("error", got)
            self.assertEqual(got["findings"][0]["status"], "approved")


class TheV3(unittest.TestCase):
    def test_a_generation_counts_its_texts(self):
        ids = {"g:3": {"kind": "text", "works": ["bndp2", "vip4"]}}
        f = {"text": "The Brahmanda and the Visnu agree.", "cites": ["g:3"]}
        self.assertEqual(F.warnings(f, ids), [])
        self.assertEqual(F.warnings(f), ["names the visnu but cites none of its verses",
                                         "names the brahmanda but cites none of its verses"], "without the pack's ids: as before")

    def test_the_desk_words(self):
        w = F.warnings({"text": "The desk aligns them as one generation (g:4), a slot of the pack.", "cites": ["pi:1"]})
        self.assertEqual(w, ["speaks of the desk (the pack, a slot, the desk, the alignment, an id in the words): a reader "
                             "has not seen it"])
        self.assertEqual(F.warnings({"text": "In generation 12 the texts part.", "cites": ["pi:1"]}),
                         ["speaks of the desk (a generation's number (the numbers change when the texts are aligned "
                          "again; name the king)): a reader has not seen it"])
        self.assertEqual(F.warnings({"text": "Kunti's son is Samksheya in one text, Sahajit in another.",
                                     "cites": ["v:bndp2:BndP 2,69.5"]}), [])
        fs = F.checked([{"kind": "agreement", "text": "The pack has Kunti and the Index has Kunti too, as one person.",
                         "cites": ["g:0", "pi:1"]}], {"g:0": {"kind": "text"}, "pi:1": {"kind": "index"}}, set())
        self.assertEqual(fs[0]["status"], "proposed", "a warning, not a refusal")

    def test_the_rule_and_v2_stays_read(self):
        self.assertEqual(F.PROMPT_VERSION, "vamsa-findings-v3")
        self.assertIn("do not speak of the pack, its ids, its alignment or the desk", F.SYSTEM)
        self.assertIn("not number the generations in your words", F.SYSTEM)
        self.assertNotIn("the desk's alignment", F.pack_of({"key": "k", "rows": []}, {})["text"])
        with tempfile.TemporaryDirectory() as d:
            F.store(d, "kuru", {"prompt_version": "vamsa-findings-v2"})
            F.store(d, "puru", {"prompt_version": "vamsa-findings-v1"})
            self.assertTrue(F.done(d, "kuru"))
            self.assertFalse(F.done(d, "puru"))


class ThePatcher(unittest.TestCase):
    def test_replays_once(self):
        # each file as it is now, the patcher's edits taken back, gives a file without the mark; the edits again, now
        pat = REPO / "scripts" / "patch_vamsa_findings_pin_2026_12_11.py"
        if not pat.exists():
            self.skipTest("the patch is not here")
        ns = {}
        exec(pat.read_text(encoding="ascii").split("\ndef nl_of")[0], ns)
        self.assertEqual(ns["FILES"], ["scripts/vamsa_findings.py", "scripts/index_sync.py",
                                       "tests/test_vamsa_findings_2026_11_19.py"])
        for rel in ns["FILES"]:
            now = (REPO / rel).read_text(encoding="utf-8").replace("\r\n", "\n")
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
    def test_ascii_and_marks(self):
        for f, marks in ((REPO / "scripts" / "vamsa_findings.py", (MARK, V3)), (REPO / "scripts" / "index_sync.py", (MARK,)),
                         (Path(__file__), (MARK, V3))):
            b = f.read_bytes()
            self.assertTrue(all(x < 128 for x in b), f.name)
            for m in marks:
                self.assertIn(m.encode(), b, (f.name, m))


if __name__ == "__main__":
    unittest.main()
