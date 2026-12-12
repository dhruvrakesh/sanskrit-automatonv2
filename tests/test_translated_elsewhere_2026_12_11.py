# -*- coding: ascii -*-
"""TRANSLATED_ELSEWHERE_2026_12_11: one translation per passage, as far as it can be found. scripts/elsewhere.py finds
a text's passages without English that are in a full English elsewhere on the desk (another text, its own scan, the
passed scholarly English), and those inside a span so translated; witness_batch.py leaves them out of the plan and its
costs and sends the rest without the text-level rule unless that rule still holds (elsewhere.text_level);
translate_passages.py skips them in a whole-text English run and says "nothing to translate" when that is all it has
left, which repair_auto.py takes as done for the day; bench_mitra.py's arms include them; --include-elsewhere (or
SA_INCLUDE_ELSEWHERE=1) restores the text-level rule as it was. A temp database (db_utils' schema), text made up of
Devanagari letters (an OCR's slips put into the copies); the echo engine; no key, no network, no paid call."""
import contextlib, glob, hashlib, io, json, os, random, shutil, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import elsewhere as el          # noqa: E402
import witness_batch as wb      # noqa: E402
import db_utils, cost_tracker   # noqa: E402

MARK = "TRANSLATED_ELSEWHERE_2026_12_11"
CONS = [chr(c) for c in range(0x0915, 0x093A) if c not in (0x0919, 0x091E, 0x0933, 0x0934)]
SIGNS = ["", "", "\u093e", "\u093f", "\u0941", "\u0947", "\u094b", "\u0948"]
ENV = {"SA_CLAUDE_CREDIT_USD": "190", "SA_CLAUDE_CREDIT_SINCE": "2026-10-15", "SA_CLAUDE_CREDIT_EXPIRES": "2027-01-08",
       "SA_NO_DOTENV": "1", "PYTHONDONTWRITEBYTECODE": "1", "SA_TEST_TODAY": "2026-10-20"}
U = "U__w_gretil"


def verse(rnd, n=44) -> str:
    """A made-up verse: n aksharas in words of 2 to 4, a double danda at the end."""
    out, k = [], 0
    while k < n:
        w = rnd.randint(2, 4)
        out.append("".join(rnd.choice(CONS) + rnd.choice(SIGNS) for _ in range(w)))
        k += w
    return " ".join(out) + " \u0965"


def slips(rnd, text, every=15) -> str:
    """The same verse as an OCR reads it: one consonant in about every `every` misread."""
    t = list(text)
    pos = [i for i, ch in enumerate(t) if ch in CONS]
    for i in pos[rnd.randint(0, every - 1)::every]:
        t[i] = rnd.choice([c for c in CONS if c != t[i]])
    return "".join(t)


def english(i) -> str:
    return ("The English of verse %d, as full as a verse's English is. " % i) * 5 + "//"


def build(db, rows, scholar=(), healed=()):
    con = sqlite3.connect(db)
    db_utils.ensure_schema(con)
    db_utils.migrate_schema(con)
    cost_tracker.ensure_usage_schema(con)
    con.execute("CREATE TABLE IF NOT EXISTS scholar_translations(id INTEGER PRIMARY KEY AUTOINCREMENT, passage_id "
                "INTEGER NOT NULL, doc_code TEXT NOT NULL, page_no INTEGER, idx INTEGER, version INTEGER, status TEXT, "
                "translation TEXT)")
    ids = {}
    for code, page, idx, text, en, tt in rows:
        if not con.execute("SELECT 1 FROM docs WHERE code = ?", (code,)).fetchone():
            con.execute("INSERT INTO docs(code, category) VALUES (?, 'veda')", (code,))
        did = con.execute("SELECT id FROM docs WHERE code = ?", (code,)).fetchone()[0]
        con.execute("INSERT INTO passages(doc_id, page_no, idx, text, translation, text_type, quality_score, iast, "
                    "verse_ref, chapter) VALUES (?, ?, ?, ?, ?, ?, 0.9, 'iast', ?, ?)",
                    (did, page, idx, text, en, tt, "%d.%d" % (page, idx), str(page)))
        ids[(code, page, idx)] = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    for (code, page, idx), status in scholar:
        con.execute("INSERT INTO scholar_translations(passage_id, doc_code, page_no, idx, version, status, translation) "
                    "VALUES (?, ?, ?, ?, 1, ?, ?)", (ids[(code, page, idx)], code, page, idx, status, english(99)))
    for key in healed:
        con.execute("INSERT INTO translation_history(passage_id, translation, reason) VALUES (?, 'old', 'heal')",
                    (ids[key],))
    con.commit()
    con.close()
    return ids


class Desk(unittest.TestCase):
    """T has English; U (an e-text witness whose scan is not in the database) has none. U's page 1 is T's page 1
    again (with an OCR's slips; its 1.4 too damaged to find: inside a translated span; 1.5 is not T's: in the span,
    not aligned there), and page 8 is T's page 5; 3.2 is T's 3.2 alone among
    U's own verses; page 5 is T's 2.2-2.4 (5.2 cleared by a heal); 6.1 has a passed scholarly English, 6.2 a flagged
    one. G (4 passages, English) has a witness of 9: 4 of G and 5 of its own; H (5) has a witness of 5: 4 of H and one
    more."""

    def setUp(self):
        self.env = {k: os.environ.get(k) for k in list(ENV) + ["SA_INCLUDE_ELSEWHERE", "SA_SOURCE_VERDICTS",
                                                               "SA_WITNESS_DECISIONS", "SA_WITNESS_CONFIRMED",
                                                               "ANTHROPIC_API_KEY"]}
        os.environ.update(ENV)
        os.environ.pop("SA_INCLUDE_ELSEWHERE", None)
        self.tmp = Path(tempfile.mkdtemp(prefix="elsewhere_"))
        self.root = self.tmp / "repo"
        d = self.root / "data"
        d.mkdir(parents=True)
        for name, rows in (("witnesses.jsonl", [{"doc": "U", "witness": U, "site": "gretil"},
                                                {"doc": "G", "witness": "G__w_gretil", "site": "gretil"},
                                                {"doc": "H", "witness": "H__w_gretil", "site": "gretil"}]),
                           ("source_verdicts.jsonl", []), ("witness_confirmed.jsonl", [])):
            (d / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        os.environ["SA_SOURCE_VERDICTS"] = str(d / "source_verdicts.jsonl")
        os.environ["SA_WITNESS_DECISIONS"] = str(d / "witness_decisions.json")
        os.environ["SA_WITNESS_CONFIRMED"] = str(d / "witness_confirmed.jsonl")
        rnd = random.Random(1211)
        P = [verse(rnd) for _ in range(19)]
        R = [verse(rnd) for _ in range(17)]
        Q = [verse(rnd) for _ in range(5)]
        rows = [("T", 1, i + 1, P[i], english(i), "mula") for i in range(6)]
        rows += [("T", 2, i - 5, P[i], english(i), "mula") for i in range(6, 10)]
        rows += [("T", 3, 1, P[10], english(10), "noise"), ("T", 3, 2, P[11], english(11), "mula"),
                 ("T", 4, 1, P[12], "[ILLEGIBLE]", "mula"), ("T", 4, 2, P[13], "[ILLEGIBLE]", "mula")]
        rows += [("T", 5, i - 15, P[i], english(i), "mula") for i in range(16, 19)]
        rows += [(U, 1, 1, slips(rnd, P[0]), "", "mula"), (U, 1, 2, slips(rnd, P[1]), "", "mula"),
                 (U, 1, 3, slips(rnd, P[2]), "", "mula"), (U, 1, 4, slips(rnd, P[3], 4), "", "mula"),
                 (U, 1, 5, R[16], "", "mula"),                                   # not in T: in a span, not aligned
                 (U, 1, 6, slips(rnd, P[4]), "", "mula"), (U, 1, 7, slips(rnd, P[5]), "", "mula"),
                 (U, 2, 1, R[0], "", "mula"), (U, 2, 2, R[1], "", "mula"), (U, 2, 3, R[2], "", "mula"),
                 (U, 2, 4, P[10], "", "mula"),                                   # T's noise: not English
                 (U, 3, 1, R[3], "", "mula"), (U, 3, 2, P[11], "", "mula"),     # alone: no neighbour agrees
                 (U, 3, 3, R[4], "", "mula"),
                 (U, 4, 1, P[12], "", "mula"), (U, 4, 2, P[13], "", "mula"),   # T's lacuna token: not English
                 (U, 4, 3, P[6], "", "noise"),                                   # noise here: not a candidate
                 (U, 5, 1, slips(rnd, P[7]), "", "mula"), (U, 5, 2, slips(rnd, P[8]), "", "mula"),
                 (U, 5, 3, slips(rnd, P[9]), "", "mula"),
                 (U, 6, 1, R[5], "", "mula"), (U, 6, 2, R[6], "", "mula"),     # scholarly: passed, flagged
                 (U, 7, 1, R[7], english(77), "mula"), (U, 7, 2, R[7], "", "mula"),
                 (U, 7, 3, R[7], "", "mula")]                                    # the text itself never counts
        rows += [(U, 8, i - 15, slips(rnd, P[i]), "", "mula") for i in range(16, 19)]
        g = [P[14], P[15], R[8], R[9]]
        rows += [("G", 1, i + 1, g[i], english(20 + i), "mula") for i in range(4)]
        rows += [("G__w_gretil", 1, i + 1, slips(rnd, g[i]), "", "mula") for i in range(4)]
        rows += [("G__w_gretil", 2, i + 1, R[10 + i], "", "mula") for i in range(5)]
        rows += [("H", 1, i + 1, Q[i], english(30 + i), "mula") for i in range(5)]
        rows += [("H__w_gretil", 1, i + 1, slips(rnd, Q[i]), "", "mula") for i in range(4)]
        rows += [("H__w_gretil", 2, 1, R[15], "", "mula")]
        self.db = str(self.tmp / "context.db")
        self.ids = build(self.db, rows, scholar=[((U, 6, 1), "passed"), ((U, 6, 2), "flagged")], healed=[(U, 5, 2)])

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def con(self):
        return sqlite3.connect("file:%s?mode=ro" % Path(self.db).as_posix(), uri=True)

    def found(self, doc=U, **kw):
        con = self.con()
        try:
            return el.find(con, doc, **kw)
        finally:
            con.close()

    def write(self, sql, *a):
        con = sqlite3.connect(self.db)
        con.execute(sql, a)
        con.commit()
        con.close()


class TheFinding(Desk):
    def test_found_spans_scholar_and_what_is_left_in(self):
        r = self.found()
        want = {self.ids[(U, 1, i)]: ("T", 1, j, "found") for i, j in ((1, 1), (2, 2), (3, 3), (6, 5), (7, 6))}
        want[self.ids[(U, 1, 4)]] = ("T", 1, None, "span")
        want.update({self.ids[(U, 5, 1)]: ("T", 2, 2, "found"), self.ids[(U, 5, 3)]: ("T", 2, 4, "found")})
        want.update({self.ids[(U, 8, i)]: ("T", 5, i, "found") for i in (1, 2, 3)})
        want[self.ids[(U, 6, 1)]] = ("scholar_translations:" + U, 6, 1, "scholar")
        self.assertEqual(r["map"], want)
        self.assertEqual((r["found"], r["span"], r["scholar"], r["left_out"]), (10, 1, 1, 12))
        self.assertEqual((r["candidates"], r["healed"], r["lone"], r["span_unaligned"]), (26, 1, 1, 1))
        self.assertEqual(r["counts"]["T"]["n"], 11)
        self.assertEqual(r["counts"]["T"]["span"], 1)
        self.assertEqual(r["counts"]["T"]["pages"], [1, 5])
        for k in ((U, 1, 5), (U, 2, 4), (U, 3, 2), (U, 4, 1), (U, 5, 2), (U, 6, 2), (U, 7, 2), (U, 2, 1)):
            self.assertNotIn(self.ids[k], r["map"], k)

    def test_the_rules_are_flags(self):
        self.assertNotIn(self.ids[(U, 1, 4)], self.found(span_gap=0)["map"], "no spans")
        self.assertEqual(self.found(neighbour=0)["found"], 0, "no neighbour can agree")
        self.assertEqual(self.found(min_anchors=1000)["left_out"], 1, "only the scholarly English")
        self.assertEqual(self.found(en_factor=100.0)["short"], 11, "the 10 and the lone one")
        self.assertIn(self.ids[(U, 1, 5)], self.found(span_aligned=0.0)["map"], "no alignment of a span passage")

    def test_partial_english_is_not_english(self):
        for i in (2, 3, 4):
            self.write("UPDATE passages SET translation = 'One short sentence. //' WHERE rowid = ?", self.ids[("T", 2, i)])
        r = self.found()
        self.assertNotIn(self.ids[(U, 5, 1)], r["map"], "one sentence of English for a verse is not its translation")
        self.assertNotIn(self.ids[(U, 5, 3)], r["map"])
        self.write("UPDATE passages SET translation = ? WHERE rowid = ?", "An English. " * 3, self.ids[("T", 5, 1)])
        r = self.found()
        self.assertNotIn(self.ids[(U, 8, 1)], r["map"], "shorter than its own Sanskrit: not a full English")
        self.assertIn(self.ids[(U, 8, 1)], self.found(en_raw=0.0, en_factor=0.0)["map"])
        self.write("UPDATE passages SET translation_qa = 0.6 WHERE rowid IN (?, ?, ?)", *[self.ids[("T", 1, i)]
                                                                                          for i in (1, 2, 3)])
        r = self.found()
        self.assertNotIn(self.ids[(U, 1, 1)], r["map"], "translation_qa 0.6: partial")
        self.assertIn(self.ids[(U, 1, 6)], r["map"])
        self.assertIn(self.ids[(U, 1, 1)], self.found(qa_full=0.0)["map"])

    def test_include_from_lets_one_source_back_in(self):
        r = self.found(exclude={U: ["T"]})
        self.assertEqual(r["left_out"], 1)

    def test_letters_fold_alike(self):
        a = "\u0927\u0930\u094d\u092e\u094d\u092e\u0903 \u0938\u0924\u094d\u0924\u094d\u0935\u0902 \u0915\u0940"
        b = "\u0927\u0930\u094d\u092e \u0938\u0924\u094d\u0935 \u0915\u093f"
        self.assertEqual(el.letters(a), el.letters(b))
        self.assertTrue(el.bare(" [ILLEGIBLE] . "))
        self.assertFalse(el.bare("The verse. [ILLEGIBLE]"))
        self.assertEqual(len(el.anchors("\u0915\u093e " * 6)), 0, "fewer than 7 aksharas: no anchor")

    def test_the_text_level_rule(self):
        con = self.con()
        try:
            h = el.text_level(con, "H__w_gretil", el.find(con, "H__w_gretil"))
            self.assertIn("its own scan H has English on 5 of its 5 passages", h)
            self.assertEqual(el.text_level(con, "G__w_gretil", el.find(con, "G__w_gretil")), "",
                             "G could not hold all of its witness: the passage rule answers")
            self.assertEqual(el.text_level(con, U, el.find(con, U)), "", "no scan of U in the database")
        finally:
            con.close()

    def test_the_map_is_kept_while_the_stamp_is_the_same(self):
        cache = self.tmp / "kept"
        con = self.con()
        try:
            r1 = el.for_docs(con, self.db, [U], cache_dir=cache)[U]
            self.assertFalse(r1["kept"])
            body = json.loads((cache / (U + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(body["mark"], MARK)
            self.assertEqual(body["db_stamp"], el.db_stamp(self.db))
            r2 = el.for_docs(con, self.db, [U], cache_dir=cache)[U]
            self.assertTrue(r2["kept"])
            self.assertEqual(r2["map"], r1["map"])
            self.assertFalse(el.for_docs(con, self.db, [U], cache_dir=cache, fresh=True)[U]["kept"])
            self.assertFalse(el.for_docs(con, self.db, [U], cache_dir=cache, share=0.5)[U]["kept"], "other rules")
            el.for_docs(con, self.db, [U], cache_dir=cache)
            t = os.path.getmtime(self.db) - 50
            os.utime(self.db, (t, t))
            self.assertFalse(el.for_docs(con, self.db, [U], cache_dir=cache)[U]["kept"], "an older time differs too")
            Path(self.db + "-wal").write_bytes(b"")
            self.assertFalse(el.for_docs(con, self.db, [U], cache_dir=cache)[U]["kept"], "a -wal file appeared")
            self.assertTrue(el.for_docs(con, self.db, [U], cache_dir=cache)[U]["kept"])
            n = len(list(cache.iterdir()))
            el.for_docs(con, self.db, ["T"], cache_dir=cache, write=False)
            self.assertEqual(len(list(cache.iterdir())), n, "write=False keeps nothing")
        finally:
            con.close()

    def test_the_command_and_its_list(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = el.main(["--doc", U, "--db", self.db, "--root", str(self.root), "--chapters", "--list"])
        out = buf.getvalue()
        self.assertEqual(rc, 0, out)
        self.assertIn("left out: 12 (found 10, inside translated spans 1, scholarly 1", out)
        self.assertIn("      11 in T (another work), its pages 1-5; here pages 1-8, chapters 1-8; 1 of them inside "
                      "translated spans", out)
        self.assertIn("1 more inside a span but not aligned", out)
        self.assertIn("1 more found alone", out)
        self.assertIn("1 more with translation_history", out)
        self.assertIn("1.4 -> T p1 (inside a translated span) (span; another work)", out)
        self.assertIn("1.1 -> T 1.1 (found; another work)", out)
        self.assertIn("6.1 -> itself (scholar; its scholarly English)", out)
        self.assertIn("VERDICT: 12 of 26 passage(s) without English", out)
        self.assertTrue((self.root / "data" / "elsewhere" / (U + ".json")).exists())
        with contextlib.redirect_stdout(io.StringIO()) as b2:
            el.main(["--doc", U, "--db", self.db, "--root", str(self.root), "--immutable", "--fresh",
                     "--include-from", "T"])
        self.assertIn("left out: 1 (found 0", b2.getvalue())
        self.assertIn("no map was kept (a backup)", b2.getvalue())


class TheBatch(Desk):
    def run_wb(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wb.main(["--db", self.db, "--root", str(self.root)] + list(args))
        return rc, buf.getvalue()

    def test_the_plan_leaves_them_out_and_sends_the_rest(self):
        rc, out = self.run_wb("--doc", U)
        self.assertEqual(rc, 0, out)
        self.assertIn("one translation per passage", out)
        self.assertIn("11 already in English in T (pages 1-5): left out (1 of them inside translated spans)", out)
        self.assertIn("1 already in English in scholar_translations:%s (page 6): left out" % U, out)
        self.assertIn("WARNING: %s is not confirmed by you (measured: not measured)" % U, out)
        self.assertRegex(out, r"%s\s+send\s+14 " % U)
        self.assertIn("ALSO: 12 passage(s) already in English elsewhere on the desk were left out", out)
        self.assertTrue((self.root / "data" / "elsewhere" / (U + ".json")).exists(), "kept for the next run")

    def test_include_elsewhere_is_the_text_level_rule_as_it_was(self):
        rc, out = self.run_wb("--doc", U, "--include-elsewhere")
        self.assertIn("REFUSED", out)
        self.assertIn("not confirmed by you", out)
        rc, out = self.run_wb("--doc", U, "--include-elsewhere", "--force-undecided")
        self.assertRegex(out, r"%s\s+send\s+26 " % U)
        self.assertIn("--force-undecided --include-elsewhere --submit", out)
        os.environ["SA_INCLUDE_ELSEWHERE"] = "1"
        rc, out = self.run_wb("--doc", U)
        self.assertIn("REFUSED", out)

    def test_a_witness_whose_scan_has_english(self):
        rc, out = self.run_wb("--doc", "G__w_gretil")
        self.assertNotIn("REFUSED", out)
        self.assertIn("its scan G's 4 passages among it", out)
        self.assertIn("4 already in English in G (page 1): left out", out)
        self.assertRegex(out, r"G__w_gretil\s+send\s+5 ")
        rc, out = self.run_wb("--doc", "G__w_gretil", "--both")
        self.assertRegex(out, r"G__w_gretil\s+send\s+9 ", "--both: its own scan does not count")
        rc, out = self.run_wb("--doc", "G__w_gretil", "--include-elsewhere")
        self.assertIn("REFUSED  one translation per text: its scan G has English on 4 passages", out)
        rc, out = self.run_wb("--doc", "H__w_gretil")
        self.assertIn("REFUSED  one translation per text: its own scan H has English on 5 of its 5 passages", out)

    def test_all_adopted_is_as_it_was(self):
        rc, out = self.run_wb("--all-adopted")
        self.assertIn("REFUSED", out)
        self.assertNotIn("one translation per passage", out)

    def test_the_ledger_says_it_was_not_confirmed(self):
        import test_witness_batch_2026_12_11 as TWB
        saved = wb.SDK
        TWB.STORE.clear()
        TWB.STORE.update(created=[], status={}, results=0, boom={}, fail=None, made={}, extra=[],
                         answer=lambda r: TWB.ok_entry(r["custom_id"], TWB.ANS))
        wb.SDK = TWB.FAKE
        os.environ["ANTHROPIC_API_KEY"] = "test-key-not-real"
        try:
            rc, out = self.run_wb("--doc", U, "--submit", "--usd", "5", "--yes")
        finally:
            wb.SDK = saved
        self.assertEqual(rc, 0, out)
        recs = [json.loads(x) for x in (self.root / "data" / "witness_batches.jsonl").read_text().splitlines() if x]
        sub = [r for r in recs if r.get("event") == "submitted"][0]
        self.assertEqual((sub["confirmed"], sub["measured"], sub["elsewhere"], sub["n"]), (False, "not measured", 12, 14))

    def test_a_map_that_cannot_be_made_refuses_the_submit(self):
        orig = el.for_docs
        el.for_docs = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no map"))
        try:
            rc, out = self.run_wb("--doc", U)
            self.assertIn("WARNING: the passages already in English elsewhere were not found (RuntimeError: no map)", out)
            rc, out = self.run_wb("--doc", U, "--submit", "--usd", "5")
            self.assertEqual(rc, 1, out)
            self.assertIn("REFUSE: the passages of %s already in English elsewhere could not be found" % U, out)
        finally:
            el.for_docs = orig


class TheTranslator(Desk):
    def tp(self, *extra, env=None):
        t = self.tmp
        argv = [sys.executable, str(SCRIPTS / "translate_passages.py"), "--db", self.db, "--progress", str(t / "p.json"),
                "--config", str(t / "c.json"), "--engine", "echo", "--sleep", "0", "--allow-debris"] + list(extra)
        e = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", SA_DASHBOARD_URL="http://127.0.0.1:9",
                 SA_INBOX_DIR=str(t / "inbox"))
        e.pop("SA_INCLUDE_ELSEWHERE", None)
        e.update(env or {})
        (t / "inbox").mkdir(exist_ok=True)
        r = subprocess.run(argv, cwd=str(t), capture_output=True, text=True, encoding="utf-8", env=e, timeout=180)
        return r.returncode, r.stdout + r.stderr

    def test_a_whole_text_run_skips_them_and_says_nothing_is_left(self):
        rc, out = self.tp("--doc", U, "--until-page", "1")
        self.assertEqual(rc, 0, out)
        self.assertIn("[ELSEWHERE] one translation per passage (TRANSLATED_ELSEWHERE_2026_12_11): 12 of this text's 26", out)
        self.assertIn("[ELSEWHERE] 6 verse(s) skipped: already in English in T (page 1); 1 of them inside translated "
                      "spans", out)
        self.assertIn("todo=1 verses", out, "1.5, not T's")
        rc, out = self.tp("--doc", U, "--since-page", "8", "--until-page", "8")
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing to translate: 3 left out (elsewhere), 0 inside translated spans", out)
        self.assertTrue((self.tmp / "elsewhere" / (U + ".json")).exists(), "kept beside the database")
        rc, out = self.tp("--doc", U, "--since-page", "5", "--until-page", "6")
        self.assertIn("[ELSEWHERE] 2 verse(s) skipped: already in English in T (page 2)", out)
        self.assertIn("[ELSEWHERE] 1 verse(s) skipped: already in English in scholar_translations:%s (page 6)" % U, out)
        self.assertIn("todo=2 verses", out, "the one cleared by a heal and the flagged scholarly one")
        self.assertIn("its map of", out, "the second run reads the kept map")

    def test_the_flags_and_one_page_restore_it(self):
        for extra, env in ((["--include-elsewhere"], None), ([], {"SA_INCLUDE_ELSEWHERE": "1"}),
                           (["--only-page", "1"], None)):
            rc, out = self.tp("--doc", U, "--until-page", "1", *extra, env=env)
            self.assertEqual(rc, 0, out)
            self.assertNotIn("[ELSEWHERE]", out, extra or env)
            self.assertIn("todo=7 verses", out, extra or env)
        rc, out = self.tp("--doc", U, "--until-page", "1", "--include-from", "T")
        self.assertIn("todo=7 verses", out)

    def test_the_text_level_refusal_gives_way_or_holds(self):
        rc, out = self.tp("--doc", "G__w_gretil")
        self.assertEqual(rc, 0, out)
        self.assertIn("GRETIL_FIRST_P0_2026_12_11 would refuse this text", out)
        self.assertIn("[ELSEWHERE] 4 verse(s) skipped: already in English in G (page 1)", out)
        self.assertIn("todo=5 verses", out)
        rc, out = self.tp("--doc", "G__w_gretil", "--include-elsewhere")
        self.assertEqual(rc, 4, out)
        self.assertIn("REFUSING (GRETIL_FIRST_P0_2026_12_11)", out)
        rc, out = self.tp("--doc", "H__w_gretil")
        self.assertEqual(rc, 4, out)
        self.assertIn("REFUSING (GRETIL_FIRST_P0_2026_12_11)", out)
        self.assertIn("[ELSEWHERE] the text-level rule holds: its own scan H has English on 5 of its 5", out)

    def test_both_does_not_count_its_own_copies(self):
        rc, out = self.tp("--doc", "G__w_gretil", "--both", "--limit", "1")
        self.assertEqual(rc, 0, out)
        self.assertIn("(TRANSLATED_ELSEWHERE_2026_12_11): 0 of this text's 9", out)
        self.assertIn("todo=1 verses", out)


try:
    import test_auto_translate_2026_10_25 as AT
except Exception:   # its harness is not here
    AT = None
FAKE_DONE = r'''
import json, os, sqlite3, sys
a = sys.argv[1:]
with open(os.environ["FAKE_CALLS"], "a", encoding="utf-8") as f:
    f.write(json.dumps(["translate"] + a) + "\n")
doc = a[a.index("--doc") + 1]
if "--lang" not in a:
    print("[NOTHING] doc %r: nothing to translate: %s left out (elsewhere), 0 inside translated spans; "
          "--include-elsewhere translates them as well" % (doc, os.environ.get("FAKE_LEFT", "2")))
    sys.exit(0)
con = sqlite3.connect(os.environ["FAKE_DB"])
did = con.execute("SELECT id FROM docs WHERE code = ?", (doc,)).fetchone()[0]
ids = [r[0] for r in con.execute("SELECT p.id FROM passages p WHERE p.doc_id = ? AND p.translation <> '' AND NOT "
                                 "EXISTS (SELECT 1 FROM translations_l10n l WHERE l.passage_id = p.id)", (did,))]
con.executemany("INSERT INTO translations_l10n (passage_id, lang, translation) VALUES (?, 'hi', 'the Hindi')",
                [(i,) for i in ids])
con.execute("UPDATE budget_state SET spent_usd = spent_usd + 0.004 WHERE id = 1")
con.commit(); con.close()
print("translated %d passage(s) of %s (hi)" % (len(ids), doc))
'''


@unittest.skipUnless(AT is not None and getattr(AT, "APPLIED", False) and
                     MARK.encode() in (SCRIPTS / "repair_auto.py").read_bytes(), "repair_auto.py's harness or mark")
class TheRounds(AT.TheTranslations if AT is not None else unittest.TestCase):
    def setUp(self):
        super().setUp()
        (self.fake / "translate_passages.py").write_text(FAKE_DONE, encoding="utf-8")
        con = sqlite3.connect(str(self.db))   # Y: three with English (their Hindi to make), two in English elsewhere
        did = con.execute("SELECT id FROM docs WHERE code = 'Y'").fetchone()[0]
        self.y = [r[0] for r in con.execute("SELECT id FROM passages WHERE doc_id = ? AND text_type = 'mula' ORDER BY id",
                                            (did,))]
        con.executemany("UPDATE passages SET translation = 'the English' WHERE id = ?", [(i,) for i in self.y[:3]])
        con.commit(); con.close()

    def langs(self):
        return [("hi" if "--lang" in c else "en") for c in self.tr_calls() if "Y" in c]

    def released(self):
        return [x for x in self.state()["asks"] if "is translated (English and Hindi)" in x.get("say", "")]

    def test_its_english_all_elsewhere_its_hindi_goes_on(self):
        self.auto("--allow-translate", "Y", "--usd", "1.00")
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"], "its English said nothing to translate: its Hindi in the same round")
        st = self.state()
        self.assertEqual(((st.get("seen") or {}).get("elsewhere") or {}).get("Y", {}).get("left"), 2)
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"], "nothing left to make: not asked again")
        self.assertTrue(self.released(), "done: its release is yours")

    def test_what_it_did_not_say_is_left_is_not_done(self):
        self.env["FAKE_LEFT"] = "1"   # of its 2 without English, 1 in English elsewhere; the other parked, say
        self.auto("--allow-translate", "Y", "--usd", "1.00")
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"])
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"], "not asked again today")
        self.assertFalse(self.released(), "one passage still needs its English: not done")

    def kept(self):
        res = {"doc": "Y", "mark": el.MARK, "rules": el.rules(), "map": {i: ("T", 1, 1, "found") for i in self.y[3:]}}
        el.keep(self.db.parent / "elsewhere", res, self.db, el.db_stamp(self.db))

    def test_its_kept_map_says_its_english_is_elsewhere(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("ra_elsewhere", str(SCRIPTS / "repair_auto.py"))
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        self.assertEqual(ra.elsewhere_left(self.db, "Y", {}), 0, "no map")
        self.kept()
        self.assertEqual(ra.elsewhere_left(self.db, "Y", {}), 2, "the kept map: its 2 without English")
        self.assertEqual(ra.elsewhere_left(self.db, "Y", {"seen": {"elsewhere": {"Y": {"left": 1}}}}), 1,
                         "what its run said today")
        t = os.path.getmtime(str(self.db)) - 100
        os.utime(str(self.db), (t, t))
        self.assertEqual(ra.elsewhere_left(self.db, "Y", {}), 0, "stale: nothing")

    def test_a_stale_or_bare_map_counts_nothing(self):
        self.auto("--allow-translate", "Y", "--usd", "1.00")
        self.kept()
        t = os.path.getmtime(str(self.db)) - 100
        os.utime(str(self.db), (t, t))   # the database is not the one the map was made of
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"], "a stale map is not read: its English run first")

    def test_a_bare_map_counts_nothing(self):
        (self.db.parent / "elsewhere").mkdir(exist_ok=True)
        (self.db.parent / "elsewhere" / "Y.json").write_text(json.dumps({"map": {str(i): ["T", 1, 1, "found"]
                                                                                 for i in self.y[3:]}}), encoding="utf-8")
        self.auto("--allow-translate", "Y", "--usd", "1.00")
        self.auto("--round")
        self.assertEqual(self.langs(), ["en", "hi"], "not a kept map: nothing counted as elsewhere")


if AT is not None:   # its own tests are run from its own file
    for _name in dir(AT.TheTranslations):
        if _name.startswith("test") and _name not in ("test_its_english_all_elsewhere_its_hindi_goes_on",
                                                         "test_what_it_did_not_say_is_left_is_not_done",
                                                         "test_its_kept_map_says_its_english_is_elsewhere",
                                                         "test_a_stale_or_bare_map_counts_nothing",
                                                         "test_a_bare_map_counts_nothing"):
            setattr(TheRounds, _name, None)


class TheBench(unittest.TestCase):
    def test_every_arm_translates_the_same_passages(self):
        import bench_mitra as B
        arm = next(k for k in B.ARM if k != "scholar")
        argv = B.arm_cmd(arm, {"code": "x", "title": "x"}, Path("b.db"), Path("w"), Path("l"), 1.0, 5)
        self.assertIn("--include-elsewhere", argv)


class TheFiles(unittest.TestCase):
    def test_ascii_and_marks(self):
        for p in (SCRIPTS / "elsewhere.py", SCRIPTS / "witness_batch.py", SCRIPTS / "repair_auto.py",
                  SCRIPTS / "bench_mitra.py", Path(__file__)):
            b = p.read_bytes()
            self.assertTrue(all(x < 128 for x in b), p.name)
            self.assertIn(MARK.encode(), b, p.name)
        for p in (SCRIPTS / "elsewhere.py", SCRIPTS / "witness_batch.py", Path(__file__)):
            self.assertNotIn(b"\r\n", p.read_bytes(), p.name)
        b = (SCRIPTS / "translate_passages.py").read_bytes()
        self.assertIn(MARK.encode(), b)
        self.assertEqual(b.count(b"\r\n"), b.count(b"\n"), "translate_passages.py keeps its CRLF")
        for line in b.decode("utf-8").splitlines():
            if MARK in line or "elsewhere" in line.lower():
                self.assertTrue(all(ord(c) < 128 for c in line), line)


class ThePatcher(unittest.TestCase):
    def patcher(self):
        for p in (SCRIPTS / "patch_translated_elsewhere_2026_12_11.py",
                  REPO / "patches" / "patch_translated_elsewhere_2026_12_11.py"):
            if p.exists():
                return p
        self.skipTest("the patcher is not in scripts\\ or patches\\")

    def test_ascii_md5_and_replay(self):
        pat = self.patcher()
        self.assertTrue(pat.read_bytes().isascii())
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            run = lambda *a: subprocess.run([sys.executable, str(pat)] + list(a), cwd=td, capture_output=True, text=True)
            import importlib.util
            spec = importlib.util.spec_from_file_location("p_elsewhere", str(pat))
            P = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(P)
            self.assertEqual(hashlib.md5((SCRIPTS / "elsewhere.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                             P.ELSEWHERE_MD5, "the patcher names this elsewhere.py")
            for f in P.FILES + list(P.REQUIRES):
                (t / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO / f, t / f)
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("Nothing to do", r.stdout)
            baks = {f: sorted(glob.glob(str(REPO / f) + ".bak_%s_*" % P.TAG)) for f in P.FILES}
            if not all(baks.values()):
                return   # applied by hand, or not yet: the replay above is the test
            for f in P.FILES:
                shutil.copy2(baks[f][0], t / f)
            e = t / "scripts" / "elsewhere.py"
            good = e.read_bytes()
            e.write_bytes(good + b"# another\n")
            r = run("--check")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("is not the one this patch was made with", r.stdout)
            e.write_bytes(good.replace(b"\n", b"\r\n"))
            r = run("--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CHECK OK", r.stdout)
            self.assertEqual(run().returncode, 0)
            for f in P.FILES:
                later = [b for b in sorted(glob.glob(str(REPO / f) + ".bak_*")) if MARK.encode() in Path(b).read_bytes()]
                self.assertEqual((t / f).read_bytes(), Path(later[0] if later else REPO / f).read_bytes(), f)
            self.assertIn("Nothing to do", run().stdout)


if __name__ == "__main__":
    unittest.main()
