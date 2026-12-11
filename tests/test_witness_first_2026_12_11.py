# -*- coding: ascii -*-
"""WITNESS_FIRST_2026_12_11: scripts/witness_first.py (each e-text witness against its scan, for the translation) and
the desk's /witness-first page. Tiny fixtures in temp folders: a SQLite with the real schema's columns, page files
for vision and Tesseract, data/witnesses.jsonl. Each classification (same, spelling, matters, unsure), the owner's
rule, the outputs (JSON with its as_of, the table), the confirmations (--confirm, --unconfirm, effective()), ASCII and
the marker; the route and its confirm POST when flask and the patched dashboard are here. Nothing is called."""
import contextlib, importlib.util, io, json, os, random, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
MARK = "WITNESS_FIRST_2026_12_11"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


WF = load("witness_first_t", SCRIPTS / "witness_first.py")
DASH = (SCRIPTS / "dashboard.py").read_bytes()
APPLIED = MARK.encode() in DASH
try:
    import flask  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False

DANDA, DDANDA = "\u0964", "\u0965"
CONS = [chr(c) for c in (0x0915, 0x0917, 0x091a, 0x091c, 0x0924, 0x0926, 0x0928, 0x092a, 0x092e, 0x092f, 0x0932,
                         0x0935, 0x0938, 0x091f, 0x0921, 0x0936, 0x0937, 0x092d, 0x0925, 0x0927)]
SIGNS = ["", "\u093e", "\u093f", "\u0940", "\u0941", "\u0947"]
SUVACA, SUBACA = "\u0938\u0941\u0935\u093e\u091a\u093e", "\u0938\u0941\u092c\u093e\u091a\u093e"   # suvaca, subaca
KAMALA, JALADA = "\u0915\u092e\u0932\u093e", "\u091c\u0932\u0926\u093e"                         # kamala, jalada
PATUTA, GAJAPA = "\u092a\u091f\u0941\u0924\u093e", "\u0917\u091c\u092a\u093e"
SUMATI, TATHE = "\u0938\u0941\u092e\u0924\u093f", "\u0925\u0947\u0927\u0941"
NAVA = "\u0928\u0935\u093e"
HEAD = "\u0928\u0935\u092a\u091f\u0932\u0903 \u096b"                                           # a running head, 5
LABEL = "\u092f\u091c\u094d\u091e\u094d"                                                      # yajn: the e-text's label


def word(rng, n):
    return "".join(rng.choice(CONS) + rng.choice(SIGNS) for _ in range(n))


def verses():
    rng = random.Random(1211)
    out = []
    for k in range(48):
        out.append([word(rng, rng.choice((3, 4))) for _ in range(8)])
    out[2][1] = SUVACA            # verse 3: b for v in the scan: spelling
    out[4][3] = KAMALA            # verse 5: another word in both readings: matters
    out[6][2] = KAMALA            # verse 7: vision misreads, Tesseract has the witness's word: unsure (sided: same)
    out[8][5] = SUMATI            # verse 9: the two readings disagree: unsure
    out[45][4] = SUMATI           # verse 46, page 12 (no vision): one reading: unsure
    return out


SCHEMA = ("CREATE TABLE docs(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE, category TEXT, src_path TEXT, "
          "glossary TEXT, created_at TEXT);"
          "CREATE TABLE passages(id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INTEGER NOT NULL, page_no INTEGER NOT NULL, "
          "idx INTEGER NOT NULL, text TEXT, translation TEXT, iast TEXT, verse_ref TEXT, chapter TEXT, text_type TEXT, "
          "chandas TEXT, padas INTEGER, quality_score REAL, translation_score REAL, engine TEXT, norm TEXT, sandhi TEXT, "
          "morph TEXT, ents TEXT, source TEXT, mt_prompt_version TEXT, translated_at TEXT, translation_qa REAL, "
          "ocr_engine TEXT, ocr_variants TEXT, UNIQUE(doc_id,page_no,idx));")


def scan_pages(vs, reading):
    """{page: text} of the scan as one reading has it: the planted differences, a running head on page 5."""
    vv = [list(v) for v in vs]
    vv[2][1] = SUBACA
    vv[4][3] = JALADA
    if reading == "vision":
        vv[6][2] = JALADA
        vv[8][5] = PATUTA
    else:
        vv[8][5] = GAJAPA
    vv[10] = vv[10][:3] + vv[10][4:]                     # verse 11: a word missing in both
    vv[12] = vv[12][:4] + [NAVA] + vv[12][4:]           # verse 13: a word added in both
    vv[45][4] = TATHE                                     # verse 46: another word, Tesseract alone
    lines = [" ".join(v[:4]) + " " + DANDA + " " + " ".join(v[4:]) + " " + DDANDA + " %d " % (k + 1) + DDANDA
             for k, v in enumerate(vv)]
    pages = {}
    for k, ln in enumerate(lines):
        pages.setdefault(k // 4 + 1, []).append(ln)
    v16 = pages[4][-1].split(" " + DANDA + " ")            # verse 16 across pages 4 and 5, a running head between
    pages[4][-1] = v16[0] + " " + DANDA
    pages[5] = [HEAD, v16[1]] + pages[5]
    return {p: "\n".join(v) for p, v in pages.items()}


COMMENT = " ".join(word(random.Random(7), 3) for _ in range(9))   # the scan's own note on page 12


def build(root: Path, vision_pages=range(1, 12), latin=False):
    vs = verses()
    (root / "data" / "raw").mkdir(parents=True)
    (root / "data" / "raw_vision").mkdir(parents=True)
    for name, folder, eng in (("tesseract", "raw", "tesseract"), ("vision", "raw_vision", "gemini-vision:gemini-2.5-flash")):
        pages = scan_pages(vs, name)
        for p, t in pages.items():
            if name == "vision" and p not in vision_pages:
                continue
            if latin:
                t = t + "\n" + " ".join(["Tesseract read the Devanagari as Latin letters"] * 12)
            (root / "data" / folder / ("toytext_%04d.jsonl" % p)).write_text(
                json.dumps({"text": t, "engine": eng, "page_no": p}, ensure_ascii=False) + "\n", encoding="utf-8")
    (root / "data" / "witnesses.jsonl").write_text(json.dumps(
        {"doc": "toytext", "witness": "toytext__w_gretil", "site": "gretil", "opinion": "the same work, in the same order",
         "at": "2026-12-11T10:00:00"}) + "\n", encoding="utf-8")
    db = root / "data" / "context.db"
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA)
    con.execute("INSERT INTO docs(code, category) VALUES ('toytext', 'smriti'), ('toytext__w_gretil', 'smriti')")
    for p, t in scan_pages(vs, "vision").items():
        con.execute("INSERT INTO passages(doc_id, page_no, idx, text, text_type) VALUES (1, ?, 1, ?, 'mula')", (p, t))
    con.execute("INSERT INTO passages(doc_id, page_no, idx, text, text_type) VALUES (1, 12, 2, ?, 'mula')", (COMMENT,))
    con.execute("INSERT INTO passages(doc_id, page_no, idx, text, text_type) VALUES (2, 1, 0, 'GRETIL', 'frontmatter')")
    for k, v in enumerate(vs):
        t = " ".join(v[:4]) + " " + DANDA + " " + " ".join(v[4:]) + " " + DDANDA + " %d " % (k + 1) + DDANDA + " " + LABEL
        con.execute("INSERT INTO passages(doc_id, page_no, idx, verse_ref, text, text_type) VALUES (2, ?, ?, ?, ?, 'mula')",
                    (k // 6 + 1, k + 1, "1.%d" % (k + 1), t))
    con.commit()
    con.close()
    return db


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = WF.main(argv)
    return rc, buf.getvalue()


class TheWords(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(WF.classify_word(KAMALA, KAMALA)[0], WF.SAME)
        self.assertEqual(WF.classify_word(SUVACA, SUBACA), (WF.SPELLING, "spelling"), "b for v")
        dharmma, dharma = "\u0927\u0930\u094d\u092e\u094d\u092e", "\u0927\u0930\u094d\u092e"
        self.assertEqual(WF.classify_word(dharmma, dharma)[0], WF.SPELLING, "a consonant doubled after r")
        self.assertEqual(WF.classify_word(KAMALA, JALADA), (WF.MATTERS, "different"))
        self.assertEqual(WF.classify_word(KAMALA, ""), (WF.MATTERS, "missing"))
        long_w = "\u092a\u094d\u0930\u0915\u093e\u0936\u092f\u0924\u093f\u0938\u094d\u092e"   # prakashayatism (6)
        one_off = long_w.replace("\u0936", "\u0937")
        self.assertEqual(WF.classify_word(long_w, one_off), (WF.MATTERS, "different"),
                         "a near miss is no spelling: the two readings decide")
        for w, r in (("\u0928\u0930\u094b\u0924\u094d\u0924\u092e\u0903", "\u0928\u0930\u093e\u0927\u092e\u0903"),   # narottamah, naradhamah
                     ("\u0930\u093e\u091c\u092a\u0941\u0924\u094d\u0930\u0903", "\u0930\u093e\u091c\u092e\u093f\u0924\u094d\u0930\u0903"),   # rajaputrah, rajamitrah
                     ("\u092a\u094d\u0930\u0935\u0926\u0928\u094d\u0924\u093f", "\u092a\u094d\u0930\u0935\u0939\u0928\u094d\u0924\u093f")):   # pravadanti, pravahanti
            self.assertEqual(WF.classify_word(WF.sf.norm(w), WF.sf.norm(r))[0], WF.MATTERS, "another word")
        sutra, sutra_short = "\u0938\u0942\u0924\u094d\u0930\u0902", "\u0938\u0941\u0924\u094d\u0930\u0902"
        self.assertEqual(WF.classify_word(sutra, sutra_short)[0], WF.SPELLING, "a long or short u inside the word")
        self.assertEqual(WF.classify_word("\u0928\u0926\u0940", "\u0928\u0926\u093f")[0], WF.MATTERS,
                         "nadi, nadi: the length of the ending is the ending")
        rama_m, rama_h = "\u0930\u093e\u092e\u0902", "\u0930\u093e\u092e\u0903"
        self.assertEqual(WF.classify_word(rama_m, rama_h)[0], WF.MATTERS, "another ending")
        self.assertEqual(WF.classify_word(rama_h, "\u0930\u093e\u092e")[0], WF.SPELLING, "a final visarga (sandhi)")
        self.assertEqual(WF.classify_word("\u0927\u0930\u094d\u092e\u0902", "\u0927\u0930\u094d\u092e"),
                         (WF.MATTERS, "mark"), "an anusvara both OCRs may miss: matters, marked")

    def test_witness_words_and_apparatus(self):
        t = KAMALA + " (" + JALADA + " B) " + SUMATI + " [= x_1 . 2] " + DDANDA + " \u0967\u0968 " + DDANDA + " " + LABEL
        u, spans = WF.witness_words(t, labels={LABEL})
        aks = WF.sf.aksharas(u)
        self.assertEqual(["".join(aks[a:b]) for a, b in spans], [KAMALA, SUMATI])
        self.assertEqual(WF.end_labels([KAMALA + " " + DDANDA + " " + LABEL] * 4 + [SUMATI]), {LABEL})
        pada = " ".join(KAMALA + " " + DANDA for _ in range(60))
        self.assertTrue(WF.is_padapatha([pada]))
        self.assertFalse(WF.is_padapatha([" ".join([KAMALA] * 60)]))

    def test_sandhi_spacing_folded_alike(self):
        tan, me = "\u0924\u0928\u094d", "\u092e\u0947"
        self.assertEqual(WF.sf.norm(WF.flat(tan + " " + me)), WF.sf.norm(WF.flat(tan + me)), "tan me: tanme")
        ucca, avaca = "\u0909\u091a\u094d\u091a", "\u0905\u0935\u091a"
        self.assertEqual(WF.flat(ucca + " " + avaca), "\u0909\u091a\u094d\u091a\u093e\u0935\u091a", "ucca avaca")
        iti, api = "\u0907\u0924\u093f", "\u0905\u092a\u093f"
        self.assertEqual(WF.flat(iti + " " + api), "\u0907\u0924\u094d\u092f\u092a\u093f", "iti api: ityapi")
        self.assertTrue(WF.edge_join("\u0905", "\u092e", first=True), "a passage's a joined to the m before it")
        self.assertTrue(WF.edge_join("\u0924\u094d", "\u0924\u094d\u0915\u0943", first=False), "vakca")


class TheRule(unittest.TestCase):
    class A:
        min_pairs, min_coverage, max_matters, coverage_by = 30, 0.90, 0.05, "passages"

    def row(self, cov=0.95, n=100):
        return {"paired": n, "coverage": {"passages": cov}, "vision_pages": [{"page": 3, "unsure": 2, "has_vision": False}]}

    def test_the_verdicts(self):
        a = self.A()
        self.assertEqual(WF.judge(self.row(), 0.02, 0.02, a)["key"], "adopt")
        self.assertEqual(WF.judge(self.row(), 0.05, 0.0, a)["key"], "scan", "5% is not under 5%")
        self.assertEqual(WF.judge(self.row(cov=0.89), 0.0, 0.0, a)["key"], "scan")
        v = WF.judge(self.row(), 0.02, 0.04, a)
        self.assertEqual((v["key"], v["verdict"]), ("unsure", "unsure: read 1 pages by vision"))
        self.assertEqual(WF.judge(self.row(n=12), 0.0, 0.0, a)["key"], "unsure", "too few")
        self.assertEqual(WF.judge(self.row(cov=0.5, n=12), 0.0, 0.0, a)["key"], "scan", "the coverage before the pairs")
        u = dict(self.row(), coverage={"passages": None, "unreadable": True, "readable_pages": 3, "scan_pages": 253})
        self.assertEqual((WF.judge(u, 0.0, 0.9, a)["verdict"], WF.judge(u, 0.0, 0.9, a)["key"]), (WF.UNREADABLE_V, "unsure"))
        self.assertIn("reads only 3 of its 253 pages", WF.judge_words(u, 0, 0.4, None, None, 5, 100, a, 0.03, [])["why"])
        row = dict(self.row(), doc="x", readings={"pages_without_vision": 208})
        jw = lambda m, u, r, est, decided=90, one=10, cov=None: WF.judge_words(
            dict(row, coverage={"passages": cov}) if cov is not None else row, m, u, r, est, decided, one, a, 0.03, [],
            (30, 270))
        w = jw(0.01, 0.08, 0.1, 0.018)
        self.assertEqual(w["key"], "adopt", "the unsure words at the rate r: about 1.8%, under 3%")
        self.assertIn("r = 10.0%: of the 300 words the first reading flags and the second reading also read, the second "
                      "agreed with the first against the witness 30 times and had the witness's word 270 times", w["why"])
        self.assertIn("about 1.8% are estimated to matter: 3% or less", w["why"])
        self.assertIn("--doc x --show 20 before you confirm", w["why"])
        self.assertEqual(jw(0.031, 0.0, 0.031, 0.031)["key"], "scan", "m alone over 3%")
        self.assertEqual(jw(0.025, 0.3, 0.035, 0.0355)["key"], "scan", "the estimate over 3%")
        self.assertEqual(jw(0.01, 0.0, 0.01, 0.01, cov=0.5)["key"], "scan", "coverage first")
        self.assertEqual(jw(0.01, 0.0, 0.01, 0.01, decided=20)["key"], "unsure", "too few decided")
        w = jw(0.0, 0.24, 0.0, 0.0, one=60)
        self.assertEqual(w["key"], "unsure")
        self.assertIn("60 of the 100 paired passages have one reading only", w["why"])
        self.assertIn("vision of its 208 pages without it, about $0.80", w["why"])
        self.assertEqual(WF.pick_pages({5: 1, 7: 3, 2: 3}, {7: "x", 2: "x"}, [], False),
                         [{"page": 2, "unsure": 3, "has_vision": True}, {"page": 5, "unsure": 1, "has_vision": False},
                          {"page": 7, "unsure": 3, "has_vision": True}], "the pages vision has not read first")


class TheRun(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp())
        self.db = build(self.td)
        self.out = self.td / "out"

    def tearDown(self):
        shutil.rmtree(str(self.td), ignore_errors=True)

    def measure(self, *more):
        return run(["--root", str(self.td), "--db", str(self.db), "--out-dir", str(self.out)] + list(more))

    def row(self):
        return json.loads((self.out / "witness_decisions.json").read_text(encoding="utf-8"))["texts"][0]

    def test_each_class_and_the_outputs(self):
        rc, out = self.measure()
        self.assertEqual(rc, 0, out)
        res = json.loads((self.out / "witness_decisions.json").read_text(encoding="utf-8"))
        self.assertEqual(res["mark"], MARK)
        self.assertTrue(res["as_of"][:4].isdigit())
        r = res["texts"][0]
        self.assertTrue(r["as_of"])
        self.assertEqual(r["paired"], 48)
        self.assertEqual(r["counts"], {"same": 41, "spelling": 1, "matters": 3, "unsure": 3}, r["examples"])
        self.assertEqual(r["matters_why"]["missing"], 1)
        self.assertEqual(r["matters_why"]["added"], 1)
        self.assertEqual(r["matters_why"]["different"], 1)
        self.assertEqual(r["unsure_why"], {"one_reading": 1, "readings_disagree": 1, "second_sides_with_witness": 1,
                                           "small_mark": 0})
        self.assertEqual(r["other_rule"]["rule"], "sided")
        self.assertEqual(r["other_rule"]["counts"], {"same": 42, "spelling": 1, "matters": 3, "unsure": 2})
        self.assertEqual(r["labels"], [LABEL])
        self.assertAlmostEqual(r["coverage"]["passages"], 12 / 13.0, places=3)
        self.assertEqual(r["coverage"]["pages"], 1.0)
        self.assertEqual((r["key"], r["verdict"]), ("scan", WF.SCAN_BASE), "6.25% matter")
        self.assertIsNone(r["confirmed"])
        md = (self.out / "witness_first.md").read_text(encoding="utf-8")
        self.assertIn("| toytext | gretil | 48 | 92% |", md)
        self.assertIn(WF.SCAN_BASE, md)
        self.assertTrue(all(ord(c) < 128 for c in md), "the table is plain ASCII")
        self.assertIn("VERDICT: 1 witness(es) read against their scans: your rule (whole passages): adopt 0, the scan "
                      "stays the base 1, unsure 0; by words (proposed): adopt 1, the scan stays the base 0, unsure 0", out)
        ro, rw = r["rule_owner"], r["rule_words"]
        self.assertEqual((ro["key"], ro["by"], ro["max"]), ("scan", "passages", 0.05))
        self.assertEqual((rw["key"], rw["by"], rw["max"], rw["words"]), ("adopt", "words", 0.03, 384))
        self.assertAlmostEqual(rw["matters"], 3 / 384.0, places=4)
        self.assertAlmostEqual(rw["unsure"], 2 / 384.0, places=4, msg="the refuted word is no longer unsure")
        self.assertEqual((rw["decided_words"], rw["decided_pairs"], rw["one_reading_pairs"]), (382, 46, 4))
        self.assertEqual((rw["r_confirmed"], rw["r_refuted"], rw["unsure_two"], rw["unsure_one"]), (3, 1, 1, 1))
        self.assertEqual(rw["r"], 0.75, "of the 4 flagged words read twice, 3 confirmed (verses 5, 11, 13), 1 refuted (7)")
        self.assertAlmostEqual(rw["est"], 3 / 384.0 + 2 / 384.0 * 0.75, places=3)
        self.assertEqual((r["vision_pages"], ro["vision_pages"]), ([], []), "no pages to read where the scan stays")
        self.assertEqual(rw["flags"], {"unsure_rule": "sided", "marks": "unsure", "one_reading": "unsure"})
        self.assertIn("of the witness's words matter", rw["why"])
        self.assertEqual((r["key"], r["matters_by"]), (ro["key"], "passages"), "your rule decides by default")
        self.assertIn("| 0.8% | 0.5% | 1.2% (r 75.0%) | scan stays the base; witness is its check | adopt the witness | no |", md)
        self.assertIn("Your rule (whole passages): scan stays the base", md)
        self.assertIn("NEXT: open /witness-first", out)
        self.assertFalse((self.td / "data" / "witness_decisions.json").exists(), "--out-dir: nothing in data")

    def test_adopt_unsure_and_the_pages(self):
        rc, out = self.measure("--max-matters", "0.2")
        self.assertEqual(self.row()["key"], "adopt")
        self.assertIn("ALSO: python scripts\\witness_first.py --doc toytext --show 20", out)
        self.measure("--max-matters", "0.1")
        r = self.row()
        self.assertEqual(r["key"], "unsure")
        self.assertEqual([(p["page"], p["has_vision"]) for p in r["vision_pages"]], [(2, True), (3, True), (12, False)])
        self.assertEqual(r["verdict"], "unsure: read 3 pages by vision")
        self.assertEqual((r["vision_command"], r["vision_no_pdf"]), ("", [12]), "no page PDF in inbox: no command")
        (self.td / "inbox").mkdir()
        (self.td / "inbox" / "toytext_0012.pdf").write_bytes(b"%PDF-1.4")
        self.measure("--max-matters", "0.1")
        r = self.row()
        self.assertEqual(r["vision_command"], 'python scripts\\ocr_vision.py --pdf "inbox\\toytext_0012.pdf" --out '
                                              '"data\\raw_vision\\toytext_0012.jsonl" --doc toytext --yes; python '
                                              'scripts\\witness_first.py --doc toytext')
        self.assertEqual(r["vision_usd"], 0.004)
        self.measure("--max-matters", "0.1", "--unsure-rule", "sided")
        self.assertEqual(self.row()["counts"]["unsure"], 2)
        self.measure("--one-reading", "matters")
        self.assertEqual(self.row()["counts"]["matters"], 4)

    def test_matters_by(self):
        self.measure("--matters-by", "words")
        r = self.row()
        self.assertEqual((r["key"], r["verdict"], r["matters_by"]), ("adopt", WF.ADOPT, "words"))
        self.assertEqual(r["rule_owner"]["key"], "scan", "both verdicts kept")
        rc, out = self.measure("--matters-by", "words", "--max-matters", "0.005")
        self.assertEqual(self.row()["key"], "scan", "0.8% of words is over 0.5%")
        self.assertIn("by words (proposed): adopt 0, the scan stays the base 1", out)
        self.measure("--matters-by", "two_words")
        r = self.row()
        self.assertEqual((r["rule_two_words"]["matters"], r["key"]), (0.0, "unsure"), "no passage with two words")
        self.assertIn("rule_words", r)

    def test_an_unreadable_scan(self):
        shutil.rmtree(str(self.td / "data"))
        self.db = build(self.td, vision_pages=(), latin=True)
        self.measure()
        r = self.row()
        self.assertTrue(r["coverage"]["unreadable"])
        self.assertIsNone(r["coverage"]["passages"])
        for rr in (r["rule_owner"], r["rule_words"]):
            self.assertEqual((rr["verdict"], rr["key"]), (WF.UNREADABLE_V, "unsure"))
        self.assertIn("the scan reads only 0 of its 12 pages", r["why"])

    def test_one_reading_on_most_pairs(self):
        shutil.rmtree(str(self.td / "data"))
        self.db = build(self.td, vision_pages=range(1, 3))
        self.measure()
        rw = self.row()["rule_words"]
        self.assertEqual((rw["key"], rw["one_reading_pairs"]), ("unsure", 40))
        self.assertIn("40 of the 48 paired passages have one reading only", rw["why"])
        self.assertIn("vision of its 10 pages without it, about $0.04", rw["why"])

    def test_show_and_no_write(self):
        rc, out = self.measure("--doc", "toytext__w_gretil", "--no-write", "--show", "3")
        self.assertEqual(rc, 0)
        self.assertIn("matters  1.5", out)
        self.assertIn("unsure   1.9", out)
        self.assertFalse(self.out.exists())

    def test_confirmations(self):
        cf = self.out / "witness_confirmed.jsonl"
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--confirm", "toytext"])
        self.assertEqual(rc, 1)
        self.assertIn("REFUSE: toytext has no measured line", out)
        self.measure("--max-matters", "0.2")
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--unconfirm", "toytext"])
        self.assertEqual(rc, 0)
        self.assertIn("nothing confirmed to undo (nothing written)", out)
        self.assertFalse(cf.exists())
        for bad in (["--unconfirm", "toytext", "--as", "scan"], ["--confirm", "-h"]):
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stderr(io.StringIO()):
                    run(["--root", str(self.td), "--out-dir", str(self.out)] + bad)
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--confirm", "toytext\n"])
        self.assertEqual(rc, 2, "a code with a newline is no code")
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--confirm", "toytext__w_gretil"])
        self.assertEqual(rc, 0, out)
        self.assertIn("VERDICT: toytext: confirmed adopt the witness", out)
        rec = json.loads(cf.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual({k: rec[k] for k in ("doc", "witness", "key", "measured_key", "measured_owner_key",
                                              "measured_words_key", "by", "mark")},
                         {"doc": "toytext", "witness": "toytext__w_gretil", "key": "adopt", "measured_key": "adopt",
                          "measured_owner_key": "adopt", "measured_words_key": "adopt", "by": "owner", "mark": MARK})
        self.assertTrue(rec["as_of"] and rec["at"])
        self.assertEqual(WF.effective(self.td, cf), {"toytext": "adopt"})
        self.assertEqual(self.row()["confirmed"], "adopt")
        self.assertIn("| adopt (", (self.out / "witness_first.md").read_text(encoding="utf-8"))
        self.measure("--max-matters", "0.1")   # measured again: unsure; the confirmation stays and is shown
        r = self.row()
        self.assertEqual((r["key"], r["confirmed"], r["confirmed_measured_key"]), ("unsure", "adopt", "adopt"))
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--unconfirm", "toytext"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(WF.effective(self.td, cf), {})
        self.assertIsNone(self.row()["confirmed"])
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--confirm", "toytext"])
        self.assertEqual(rc, 1)
        self.assertIn("confirm it with --as adopt or --as scan", out)
        rc, out = run(["--root", str(self.td), "--out-dir", str(self.out), "--confirm", "toytext", "--as", "scan"])
        self.assertEqual(rc, 0, out)
        self.assertIn("(the measure said unsure)", out)
        self.assertEqual(WF.effective(self.td, cf), {"toytext": "scan"})
        self.assertEqual(len(cf.read_text(encoding="utf-8").splitlines()), 3, "appended, the latest wins")
        (self.td / "data" / "witness_confirmed.jsonl").write_text('{"doc": "x", "key": "adopt"}\nnot json\n'
                                                                 '{"doc": "y", "key": "scan"}\n{"doc": "x", "key": null}\n')
        self.assertEqual(WF.effective(self.td), {"y": "scan"}, "the default file under data, a bad line skipped")
        with self.assertRaises(SystemExit):
            with contextlib.redirect_stderr(io.StringIO()):
                run(["--root", str(self.td), "--as", "scan"])


class TheFiles(unittest.TestCase):
    def test_ascii_and_marker(self):
        for p in (SCRIPTS / "witness_first.py", Path(__file__)):
            b = p.read_bytes()
            self.assertTrue(all(x < 128 for x in b), p.name)
            self.assertIn(MARK.encode(), b)
        src = (SCRIPTS / "witness_first.py").read_text(encoding="ascii")
        for k in ("MIN_COVERAGE = 0.90", "MAX_MATTERS = 0.05", "--min-coverage", "--max-matters", "def effective("):
            self.assertIn(k, src)


@unittest.skipUnless(APPLIED and HAVE_FLASK, "the dashboard without WITNESS_FIRST_2026_12_11, or no flask")
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load("dashboard_wf", SCRIPTS / "dashboard.py")

    def test_the_page(self):
        d = self.d
        td = Path(tempfile.mkdtemp())
        old = d.WITNESS_FIRST_FILE
        try:
            build(td)
            run(["--root", str(td), "--db", str(td / "data" / "context.db"), "--out-dir", str(td / "out"),
                 "--max-matters", "0.1"])
            d.WITNESS_FIRST_FILE = td / "none.json"
            h = d.app.test_client().get("/witness-first").get_data(as_text=True)
            self.assertIn("Not measured yet", h)
            d.WITNESS_FIRST_FILE = td / "out" / "witness_decisions.json"
            h = d.app.test_client().get("/witness-first").get_data(as_text=True)
        finally:
            d.WITNESS_FIRST_FILE = old
            shutil.rmtree(str(td), ignore_errors=True)
        self.assertIn("<title>The e-text first</title>", h)
        self.assertIn('href="/repair/toytext"', h)
        self.assertIn("unsure: read 3 pages by vision", h)
        self.assertIn("Pages to read: 2 (has vision), 3 (has vision), 12", h)
        self.assertIn("matters 6.2%", h)
        self.assertIn("repairStep(this.dataset.doc,&#39;witness_first&#39;,this)", h)
        self.assertIn("wfConfirm(this.dataset.doc,&#39;scan&#39;,0,this)\">Confirm scan", h)
        self.assertIn("wfConfirm(this.dataset.doc,&#39;adopt&#39;,0,this)\">Confirm adopt", h)
        self.assertIn("Your rule (whole passages) &middot; decides", h)
        self.assertIn("By words (proposed)</span>", h)
        self.assertIn("words: <b>matter 0.8%</b> &middot; unsure 0.5% &middot; <b>estimated 1.2%</b> (r 75.0%; of 384)", h)
        self.assertIn("<b>Spelling only</b> means only these folds", h)
        self.assertIn("python scripts\\witness_first.py --confirm toytext --as scan", h)
        self.assertIn("not yet", h)
        self.assertIn('href="/witness-first"', d.app.test_client().get("/sources").get_data(as_text=True))

    def test_a_bad_file_is_said_not_raised(self):
        d = self.d
        td = Path(tempfile.mkdtemp())
        old = d.WITNESS_FIRST_FILE
        try:
            d.WITNESS_FIRST_FILE = td / "wd.json"
            good = {"as_of": "x", "rule": {}, "texts": [{"doc": "a", "shares": {"same": "abc"}, "paired": 3,
                                                          "coverage": {"passages": 1}}]}
            for bad in ("[1,2]", '{"texts": [null]}', '{"texts": {"a": 1}}', '{"texts": [], "rule": 3}', json.dumps(good)):
                d.WITNESS_FIRST_FILE.write_text(bad, encoding="utf-8")
                r = d.app.test_client().get("/witness-first")
                self.assertEqual(r.status_code, 200, bad)
                self.assertIn("cannot be read: measure again", r.get_data(as_text=True), bad)
        finally:
            d.WITNESS_FIRST_FILE = old
            shutil.rmtree(str(td), ignore_errors=True)

    def test_the_library_says_the_refusal(self):
        src = DASH.decode("utf-8")
        i = src.index("function _jobVerdict(j){{")
        fn = src[i:src.index("async function _watchJob", i)].replace("{{", "{").replace("}}", "}")
        self.assertIn("compare and confirm on /witness-first", fn)
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        js = fn + (";var out=[];"
                   "out.push(_jobVerdict({ok:false, out:'REFUSING (GRETIL_FIRST_P0_2026_12_11): one translation per text (the owner)'}));"
                   "out.push(_jobVerdict({ok:false, out:'Traceback: boom'}));"
                   "out.push(_jobVerdict({ok:false, out:'GRETIL_FIRST_P0_2026_12_11 something else'}));"
                   "out.push(_jobVerdict({ok:true, out:'Done. 3/4 translated | 1 quality-skipped'}));"
                   "console.log(JSON.stringify(out));")
        r = subprocess.run([node, "-e", js], capture_output=True, text=True)
        got = json.loads(r.stdout)
        self.assertEqual(got[0], {"word": "refused", "text": "Refused: one translation per text - compare and confirm "
                                  "on /witness-first", "link": "/witness-first"})
        self.assertEqual(got[1]["word"], "failed")
        self.assertEqual(got[2]["word"], "failed", "the marker alone is not the refusal")
        self.assertEqual(got[3]["word"], "done: 3 of 4")
        self.assertIn("if(v.link && btn.parentNode && !btn.parentNode.querySelector('a.wflink'))", src)

    def test_the_steps_and_the_confirm_route(self):
        d, got = self.d, []
        orig = d.launch
        d.launch = lambda kind, doc, argv, then=None, mode="": (got.append((kind, doc, argv, mode)) or "j")
        c = d.app.test_client()
        try:
            self.assertEqual(c.post("/api/repair", json={"doc": "corpus", "step": "witness_first"}).status_code, 200)
            self.assertEqual(got[-1][1], "corpus")
            self.assertTrue(str(got[-1][2][-2]).endswith("witness_first.py") and got[-1][2][-1] == "--from-dashboard")
            r = c.post("/api/witness-first/confirm", json={"doc": "toytext", "as": "scan"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(got[-1][2][-5:], ["--confirm", "toytext", "--from-dashboard", "--as", "scan"])
            self.assertEqual(got[-1][3], "witness_confirm")
            c.post("/api/witness-first/confirm", json={"doc": "toytext", "undo": 1})
            self.assertEqual(got[-1][2][-3:], ["--unconfirm", "toytext", "--from-dashboard"])
            c.post("/api/witness-first/confirm", json={"doc": "toytext", "undo": "false"})
            self.assertEqual(got[-1][2][-3:], ["--confirm", "toytext", "--from-dashboard"], 'undo "false" is false')
            r = c.post("/api/witness-first/confirm", json={"doc": "toytext"}, base_url="http://127.0.0.1:5057",
                       environ_base={"SERVER_PORT": "5057"})
            self.assertEqual(r.status_code, 200, "the desk's own address")
            n = len(got)
            self.assertEqual(c.post("/api/witness-first/confirm", data="doc=toytext",
                                    content_type="application/x-www-form-urlencoded").status_code, 403, "a form")
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"},
                                    headers={"Origin": "http://elsewhere.example"}).status_code, 403, "another site")
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"},
                                    headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"},
                                    environ_base={"REMOTE_ADDR": "10.0.0.5"}).status_code, 403, "local only")
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext", "as": "x"}).status_code, 400)
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "../x"}).status_code, 400)
            for bad in ("toytext\n", "-h", "--as", ["a"], 7):
                self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": bad}).status_code, 400, repr(bad))
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext", "as": 1}).status_code, 400)
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"},
                                    headers={"Host": "evil.example:5057", "Origin": "http://evil.example:5057",
                                             "Sec-Fetch-Site": "same-origin"}).status_code, 403, "DNS rebinding")
            self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"},
                                    headers={"Host": "127.0.0.1:5057"}).status_code, 403, "another port than its own")
            job = d.Job(id="wf-busy", kind="repair", doc="corpus", cmd=[], mode="witness_first")
            with d.JOBS_LOCK:
                d.JOBS[job.id] = job
            try:
                self.assertEqual(c.post("/api/witness-first/confirm", json={"doc": "toytext"}).status_code, 409)
            finally:
                with d.JOBS_LOCK:
                    d.JOBS.pop(job.id, None)
            self.assertEqual(len(got), n, "nothing launched when refused")
        finally:
            d.launch = orig
        self.assertIn("witness_first", d._REPAIR_STEPS)


if __name__ == "__main__":
    unittest.main()
