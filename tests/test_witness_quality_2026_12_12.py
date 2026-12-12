# -*- coding: ascii -*-
"""WITNESS_QUALITY_2026_12_12: scripts/witness_quality.py, the free quality gate for the English witness_batch.py
wrote for the e-text witnesses. A temp repository root (data/witness_batches.jsonl and its .done files, the register,
data/translate_outcomes.jsonl) and a temp SQLite database with the minimal schema (docs, passages with the columns
witness_batch.write_english sets, usage_log, mt_reviews); no key, no network, no paid call. Read-only (the database
unchanged, nothing written but exports/witness_quality_<date>.md; --no-write: nothing); which passages are the batch's
(the .done ids, the engine, the time; the columns without a .done file); each check (qa bands, echo, the verse quoted in
IAST, chatter, Devanagari, truncation, duplicates, empties: filtered, parked, unexplained); the verdicts (pass: the
release command; fail: the fix; an open batch; a database older than the collect; released already: the hold); the
release rule against repair_text.py --release itself; the judge's command and its price. The coordinator's review
(12 Dec): every re-ask names anthropic:claude-sonnet-5-5@high (mt_cache is keyed by the engine), a clearing step is
followed at once by its re-ask, a released witness is held first and released last, the release rule short by the
passages left out as translated elsewhere gives the owner's two choices, an empty refused on 2 batches is listed apart,
a ledger record of the wrong types is left out with a note, the parked are matched by id and Sanskrit, the fallback
without a .done file reads the engine, the time and the prompt only."""
import contextlib, hashlib, io, json, math, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

import witness_quality as wq     # noqa: E402
import repair_text as rt         # noqa: E402
import text_filters as tf        # noqa: E402
from normalize_text import normalize_sanskrit   # noqa: E402

A = ("\u0927\u0930\u094d\u092e\u0915\u094d\u0937\u0947\u0924\u094d\u0930\u0947 \u0915\u0941\u0930\u0941\u0915\u094d"
     "\u0937\u0947\u0924\u094d\u0930\u0947 \u0938\u092e\u0935\u0947\u0924\u093e \u092f\u0941\u092f\u0941\u0924\u094d"
     "\u0938\u0935\u0903")
B = ("\u092e\u093e\u092e\u0915\u093e\u0903 \u092a\u093e\u0923\u094d\u0921\u0935\u093e\u0936\u094d\u091a\u0948\u0935 "
     "\u0915\u093f\u092e\u0915\u0941\u0930\u094d\u0935\u0924 \u0938\u091e\u094d\u091c\u092f")
C = ("\u0926\u0943\u0937\u094d\u091f\u094d\u0935\u093e \u0924\u0941 \u092a\u093e\u0923\u094d\u0921\u0935\u093e\u0928"
     "\u0940\u0915\u0902 \u0935\u094d\u092f\u0942\u0922\u0902 \u0926\u0941\u0930\u094d\u092f\u094b\u0927\u0928\u0938"
     "\u094d\u0924\u0926\u093e")
SYL = ["\u0915", "\u0916", "\u0917", "\u0918", "\u091a", "\u091b", "\u091c", "\u091d", "\u091f", "\u0920", "\u0921",
       "\u0922", "\u0924", "\u0925", "\u0926", "\u0927", "\u0928", "\u092a", "\u092b", "\u092c"]
W = "gita__w_gretil"
ENG = "anthropic:claude-sonnet-5-5"
VER = "v3-2026-09-27"
AT_UTC = "2026-12-12T01:26:13+00:00"
WROTE = "2026-12-12T02:34:48.575168+00:00"
BEFORE = "2026-11-01T00:00:00+00:00"
IAST = "dharmaksetre kuruksetre samaveta yuyutsavah mamakah pandavas caiva kim akurvata sanjaya"


def src(i):
    """A distinct Sanskrit line for passage i (a verse and a word of its own)."""
    return "%s %s%s\u093e \u0965 %d \u0965" % ((A, B, C)[i % 3], SYL[i % len(SYL)], SYL[(i // len(SYL)) % len(SYL)],
                                               i + 1)


def good(i):
    return "Assembled on the field of dharma, at Kuruksetra, eager to fight, the sons of Pandu (%d) stood. //" % i


def qa_of(text, en):
    return tf.score_translation_quality(tf.clean_for_mt(normalize_sanskrit(text)), en, lang="en")


class Base(unittest.TestCase):
    N_GOOD = 30

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wquality_"))
        self.root = self.tmp / "repo"
        self.data = self.root / "data"
        (self.data / "witness_batches").mkdir(parents=True)
        self.db = str(self.tmp / "context.db")
        self.saved_env = os.environ.get("SA_SOURCE_VERDICTS")
        os.environ.pop("SA_SOURCE_VERDICTS", None)
        con = sqlite3.connect(self.db)
        con.executescript("""
            CREATE TABLE docs(id INTEGER PRIMARY KEY, code TEXT UNIQUE, category TEXT);
            CREATE TABLE passages(id INTEGER PRIMARY KEY, doc_id INTEGER, page_no INTEGER, idx INTEGER, text TEXT,
                translation TEXT, iast TEXT, verse_ref TEXT, chapter TEXT, text_type TEXT, quality_score REAL,
                translation_score REAL, engine TEXT, mt_prompt_version TEXT, translated_at TEXT, translation_qa REAL);
            CREATE TABLE usage_log(id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, doc TEXT, engine TEXT, cost_usd REAL);
            CREATE TABLE mt_reviews(id INTEGER PRIMARY KEY, passage_id INTEGER, lang TEXT, engine TEXT,
                prompt_version TEXT, score_fidelity INTEGER, score_fluency INTEGER, comment TEXT, created_at TEXT);
        """)
        con.execute("INSERT INTO docs(id, code, category) VALUES (1, ?, 'epic')", (W,))
        con.execute("INSERT INTO docs(id, code, category) VALUES (2, 'gita', 'epic')")
        con.commit()
        con.close()
        self.ids = []
        self.k = 0
        for i in range(self.N_GOOD):
            self.add(good(i))
        self.register([{"doc": W, "status": "witness", "of": "gita", "site": "gretil"}])

    def tearDown(self):
        if self.saved_env is not None:
            os.environ["SA_SOURCE_VERDICTS"] = self.saved_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- the fixtures
    def add(self, en, text=None, engine=ENG, at=WROTE, qa="auto", iast="iast", tt="mula", doc_id=1, batch=True):
        """A passage; batch: its id goes into the batch's .done file."""
        i = self.k
        self.k += 1
        text = text if text is not None else src(i)
        q = qa_of(text, en) if (qa == "auto" and en) else (None if qa == "auto" else qa)
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO passages(doc_id, page_no, idx, text, translation, iast, verse_ref, text_type, "
                    "quality_score, engine, mt_prompt_version, translated_at, translation_qa) VALUES "
                    "(?, ?, ?, ?, ?, ?, ?, ?, 0.95, ?, ?, ?, ?)",
                    (doc_id, 1 + i // 10, i % 10 + 1, text, en, iast, "1.%d" % (i + 1), tt,
                     engine if en else None, VER if en else None, at if en else None, q))
        pid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit()
        con.close()
        if batch:
            self.ids.append((pid, text))
        return pid

    def register(self, rows):
        (self.data / "source_verdicts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def ledger(self, collected=True, open_batch=False, done=True, written=None, elsewhere=4, extra=(), first_id=None):
        recs, n = [], len(self.ids)
        base = {"doc": W, "n": n, "est_usd": round(0.005 * n, 4), "set": "s1", "model": "claude-sonnet-5-5",
                "engine": ENG, "prompt_version": VER, "first_id": first_id or min(p for p, _ in self.ids),
                "last_id": max(p for p, _ in self.ids), "mark": wq.BATCH_MARK, "elsewhere": elsewhere}
        recs.append(dict(base, event="submitting", at="2026-12-12T06:56:44", at_utc=AT_UTC))
        recs.append(dict(base, event="submitted", batch_id="msgbatch_t1", submitted_at="2026-12-12T06:56:51"))
        if collected:
            recs.append({"event": "collected", "batch_id": "msgbatch_t1", "doc": W, "set": "s1",
                         "at": "2026-12-12T08:04:02", "counts": {"written": n if written is None else written},
                         "spent_usd": round(0.002 * n, 4), "mark": wq.BATCH_MARK})
        if open_batch:
            recs.append(dict(base, n=2, set="s2", event="submitting", at="2026-12-12T08:06:06",
                             at_utc="2026-12-12T02:36:06+00:00"))
            recs.append(dict(base, n=2, set="s2", event="submitted", batch_id="msgbatch_t2"))
        recs += list(extra)
        (self.data / "witness_batches.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs),
                                                          encoding="utf-8")
        if done:
            lines = []
            for j, (pid, text) in enumerate(self.ids):
                lines.append(("c%d" % pid) if j == 0 else "p%d_%s" % (pid, hashlib.sha256(text.encode("utf-8"))
                                                                      .hexdigest()[:10]))
            (self.data / "witness_batches" / "msgbatch_t1.done").write_text("\n".join(lines) + "\n", encoding="ascii")

    def outcomes(self, rows):
        (self.data / "translate_outcomes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows),
                                                             encoding="utf-8")

    def run_wq(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wq.main(["--db", self.db, "--root", str(self.root)] + list(args))
        return rc, buf.getvalue()

    def line(self, out, head):
        got = [x for x in out.splitlines() if x.startswith(head)]
        self.assertTrue(got, "no %s line in:\n%s" % (head, out))
        return got[0]


class ReadOnly(Base):
    def test_the_database_is_unchanged_and_only_the_md_is_written(self):
        self.ledger()
        before = hashlib.sha256(Path(self.db).read_bytes()).hexdigest()
        files = sorted(str(p) for p in self.root.rglob("*"))
        rc, out = self.run_wq("--batches")
        self.assertEqual(rc, 0, out)
        self.assertEqual(hashlib.sha256(Path(self.db).read_bytes()).hexdigest(), before)
        new = sorted(set(str(p) for p in self.root.rglob("*")) - set(files))
        self.assertEqual([Path(p).name for p in new if Path(p).is_file()],
                         ["witness_quality_%s.md" % __import__("datetime").date.today().isoformat()])
        md = Path(new[-1]).read_text(encoding="utf-8")
        self.assertIn(wq.MARK, md)
        self.assertIn("VERDICT:", md)
        self.assertIn("### To read", md)

    def test_no_write_writes_nothing_and_immutable_opens(self):
        self.ledger()
        files = sorted(str(p) for p in self.root.rglob("*"))
        rc, out = self.run_wq("--batches", "--no-write", "--immutable")
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(str(p) for p in self.root.rglob("*")), files)
        self.assertIn("the database is a backup", out)

    def test_the_uri_is_read_only(self):
        self.assertTrue(wq._uri(self.db, False).endswith("?mode=ro"))
        self.assertTrue(wq._uri(self.db, True).endswith("?mode=ro&immutable=1"))

    def test_the_script_is_ascii(self):
        (SCRIPTS / "witness_quality.py").read_bytes().decode("ascii")
        Path(__file__).read_bytes().decode("ascii")

    def test_a_missing_database_is_refused(self):
        rc, out = self.run_wq("--batches", "--db", str(self.tmp / "none.db"))
        self.assertEqual(rc, 1)
        self.assertIn("REFUSE:", out)


class Verdicts(Base):
    def test_a_clean_witness_passes_with_the_release_command(self):
        self.ledger()
        rc, out = self.run_wq("--doc", W)
        self.assertEqual(rc, 0, out)
        self.assertIn("GATE: PASS", out)
        self.assertIn("VERDICT: %s: 1 witness(es) read: pass 1 (%s)" % (wq.MARK, W), out)
        self.assertEqual(self.line(out, "NEXT:"), "NEXT: python scripts\\repair_text.py --doc %s --release" % W)
        self.assertIn("qa: < 0.2 0 | 0.2-0.5 0 | 0.5-0.7 0 | 0.7-0.85 0 | 0.85-1.0 0 | 1.0 30", out)
        self.assertIn("not sent, in English elsewhere: 4", out)
        self.assertIn("English 30 >= 0.95 x 27 (int(0.9 x 30)) = 25.6: yes", out)

    def test_an_open_batch_waits_for_the_collect(self):
        self.ledger(open_batch=True)
        rc, out = self.run_wq("--doc", W)
        self.assertIn("1 batch(es) open (2 requests)", out)
        self.assertTrue(self.line(out, "NEXT:").startswith("NEXT: 1) python scripts\\witness_batch.py --status"))
        self.assertIn("; 2) python scripts\\witness_quality.py --doc %s   (read again" % W, out)

    def test_a_database_older_than_the_collect_is_said(self):
        self.ids = []
        con = sqlite3.connect(self.db)
        con.execute("DELETE FROM passages")
        con.commit()
        con.close()
        for i in range(5):
            self.add("")
        self.ledger(written=5)
        rc, out = self.run_wq("--batches")
        self.assertIn("this database predates the collect", out)
        self.assertIn("GATE: not read", out)
        self.assertEqual(self.line(out, "NEXT:"), "NEXT: python scripts\\witness_quality.py --batches   (on "
                         "data\\context.db, as it is after the collect)")

    def test_no_batch_in_the_ledger(self):
        rc, out = self.run_wq("--doc", W)
        self.assertIn("no batch of witness_batch.py for it in the ledger", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --doc %s   (its plan; free)" % W, out)
        rc, out = self.run_wq("--doc", W, "--scope", "all")
        self.assertIn("GATE: PASS", out)

    def test_released_already_and_failing_prints_the_hold(self):
        self.add("Assembled on the field of dharma, at Kuruksetra, eager to fight, the sons and the sons of")
        self.ledger()
        self.register([{"doc": W, "status": "witness"}, {"doc": W, "status": "released", "at": "2026-10-19T11:03"}])
        rc, out = self.run_wq("--doc", W, "--max-trunc-pct", "0")
        self.assertIn("the register says released", out)
        nxt = self.line(out, "NEXT:")
        self.assertTrue(nxt.startswith('NEXT: 1) python scripts\\repair_text.py --doc %s --hold "witness quality gate"'
                                       % W), nxt)
        self.assertIn(" ; 2) python scripts\\retranslate.py --doc %s --below-qa 0.7   (a dry run" % W, nxt)
        steps = nxt.split(" ; ")
        self.assertTrue(steps[-1].startswith("6) python scripts\\repair_text.py --doc %s --release   (once the gate "
                                             "passes" % W), steps[-1])
        self.assertIn("--yes   (archived to translation_history and cleared)", steps[3])
        self.assertIn("--engine anthropic:claude-sonnet-5-5@high --submit --usd 1", steps[4])   # the re-ask, at once

    def test_released_and_an_open_batch_holds_first(self):
        self.ledger(open_batch=True)
        self.register([{"doc": W, "status": "released", "at": "2026-10-19T11:03"}])
        rc, out = self.run_wq("--doc", W)
        nxt = self.line(out, "NEXT:")
        self.assertTrue(nxt.startswith('NEXT: 1) python scripts\\repair_text.py --doc %s --hold' % W), nxt)
        self.assertIn("2) python scripts\\witness_batch.py --status", nxt)


class Checks(Base):
    def test_each_fault_is_counted_and_the_fix_is_the_desks(self):
        pe = self.add(A)                                                            # the source echoed
        pc = self.add("Let me give a cleaner rendering:\n" + good(900))             # the model's words
        pd = self.add("Dharma (%s) is the field where they assembled, eager to fight, all of them. //" % A[:11])
        pt = self.add("Assembled on the field of dharma, at Kuruksetra, eager to fight, the sons and the sons of")
        pq = self.add('The text reads "dharmaksetre kuruksetre samaveta yuyutsavah mamakah pandavas". //', iast=IAST)
        d1 = self.add(good(901))
        d2 = self.add(good(901))                                                    # the same English, other Sanskrit
        s1 = self.add(good(902), text=src(1000))
        s2 = self.add(good(902), text=src(1000))                                    # the same verse repeated: no fault
        self.ledger()
        rc, out = self.run_wq("--doc", W, "--show")
        self.assertEqual(rc, 0, out)
        self.assertIn("echo 1;", out)
        self.assertIn("the verse quoted in IAST 1;", out)
        self.assertIn("chatter 1;", out)
        self.assertIn("(over 5%: 1)", out)
        self.assertIn("truncated 1;", out)
        self.assertIn("duplicates of different Sanskrit 2 (1 group(s)), of the same Sanskrit 2", out)
        self.assertIn("GATE: FAIL:", out)
        nxt = self.line(out, "NEXT:")
        self.assertTrue(nxt.startswith("NEXT: 1) python scripts\\retranslate.py --doc %s --below-qa 0.7   (a dry run: "
                                       "about 2 passage(s) under 0.7)" % W), nxt)   # the echo and the truncated
        steps = nxt.split(" ; ")
        self.assertTrue(steps[1].startswith("2) python scripts\\db_backup.py"), steps[1])
        self.assertTrue(steps[2].startswith("3) python scripts\\retranslate.py --doc %s --below-qa 0.7 --yes" % W))
        self.assertTrue(steps[3].startswith("4) python scripts\\witness_batch.py --doc %s --engine "
                                            "anthropic:claude-sonnet-5-5@high --submit --usd 1" % W), steps[3])
        self.assertIn("re-asks cost about $0.0020 a passage", steps[3])
        self.assertEqual(len(steps), 5)   # then what the qa floor does not clear (chatter, the quote, ...), one by one
        self.assertTrue(steps[4].startswith("5) python scripts\\translate_passages.py --doc %s --only-page" % W), steps[4])
        self.assertIn("--retranslate --engine anthropic:claude-sonnet-5-5@high --both", steps[4])
        self.assertIn("the 5 flagged are listed", steps[4])   # chatter, Devanagari, the quote, the 2 duplicates
        self.assertNotIn("full price", out)
        r = self.measure()
        flags = {f["id"]: set(f["flags"]) for f in r["B"]}
        self.assertEqual(flags[pe], {"echo"})
        self.assertIn("chatter", flags[pc])
        self.assertIn("devanagari", flags[pd])
        self.assertIn("truncated", flags[pt])
        self.assertIn("iast-echo", flags[pq])
        self.assertIn("duplicate", flags[d1])
        self.assertIn("duplicate", flags[d2])
        self.assertNotIn("duplicate", flags[s1] | flags[s2])
        worst = r["B"] and sorted(r["B"], key=lambda f: f["qa"])[0]
        self.assertEqual(worst["id"], pe)

    def test_a_fault_the_qa_does_not_catch_gets_the_one_passage_command(self):
        pc = self.add("Let me give a cleaner rendering:\n" + good(900))
        self.ledger()
        rc, out = self.run_wq("--doc", W)
        page, idx = self.q("SELECT page_no, idx FROM passages WHERE id=?", pc)[0]
        self.assertIn("NEXT: python scripts\\translate_passages.py --doc %s --only-page %d --only-idx %d --retranslate "
                      "--engine anthropic:claude-sonnet-5-5@high --both   (one passage, synchronous: about $0.0040, "
                      "twice the batch rate" % (W, page, idx), out)

    def test_the_empties_filtered_parked_and_unexplained(self):
        pf = self.add("")
        pp = self.add("")
        pu = self.add("")
        ppt = [t for p, t in self.ids if p == pp][0]
        cleaned = tf.clean_for_mt(normalize_sanskrit(ppt))
        rec = lambda pid, cause, raw="", s="": {"doc": W, "lang": "en", "passage_id": pid, "cause": cause,
                                                "prompt": VER, "raw": raw, "source": s, "by": wq.BATCH_MARK}
        self.outcomes([rec(pf, "chatter-filter", "Let me refine"), rec(pp, "refusal-filter", "[ILLEGIBLE]", cleaned),
                       rec(pp, "refusal-filter", "[ILLEGIBLE] //", cleaned),
                       dict(rec(pu, "echo-filter"), by="someone else")])
        self.ledger()
        rc, out = self.run_wq("--doc", W)
        self.assertIn("empties 2 (filtered 1, maybe in an open batch 0, unexplained 1; parked 1, refused on 2 batches or "
                      "more 0 apart)", out)
        self.assertIn("chatter-filter 1 (English now 0), refusal-filter 2 (English now 0); parked 1", out)
        self.assertIn("empties 2 (<= 0)", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --doc %s --engine anthropic:claude-sonnet-5-5@high --submit "
                      "--usd 1   (asks the 2 passage(s) again in a batch" % W, out)

    def test_only_the_batchs_english_is_read(self):
        old = self.add(good(800), engine="gemini:gemini-2.5-flash", at=BEFORE)      # in the batch, kept from before
        out_of = self.add(good(801), engine="gemini:gemini-2.5-flash", at=BEFORE, batch=False)   # never sent
        self.ledger()
        r = self.measure()
        ids = {f["id"] for f in r["B"]}
        self.assertNotIn(old, ids)
        self.assertNotIn(out_of, ids)
        self.assertEqual((r["scope"], r["from_batch"], r["kept"]), (31, 30, 1))
        self.assertIn("custom_ids in data\\witness_batches\\<batch>.done", r["method"])
        r = self.measure(scope="all")
        self.assertEqual(r["from_batch"], 32)

    def test_without_a_done_file_the_columns_say_it(self):
        self.ledger(done=False, first_id=self.ids[5][0])   # no id range is used: the ids before first_id count too
        r = self.measure()
        self.assertTrue(r["method"].startswith("the columns (no .done file)"), r["method"])
        self.assertIn("the empties are not known", r["method"])
        self.assertEqual((r["scope"], r["from_batch"], r["empty_n"]), (30, 30, 0))
        rc, out = self.run_wq("--doc", W)
        self.assertIn("GATE: PASS", out)

    def test_a_qa_not_stored_is_scored_now_and_said(self):
        self.add(good(700), qa=None)
        self.ledger()
        r = self.measure()
        self.assertEqual(r["qa_unstored"], 1)
        self.assertEqual(r["qa_bands"][-1], 31)

    def test_the_bands(self):
        self.assertEqual([wq.qa_band(x) for x in (0.0, 0.19, 0.2, 0.69, 0.7, 0.84, 0.85, 0.99, 1.0)],
                         [0, 0, 1, 2, 3, 3, 4, 4, 5])
        self.assertEqual([wq.ratio_band(x) for x in (0.5, 0.6, 0.99, 1.0, 3.5, 3.51, 5.0, 5.01)],
                         [0, 1, 1, 2, 2, 3, 3, 4])
        self.assertFalse(wq.truncated("A complete verse that ends with its number, as many do. // 41"))
        self.assertTrue(wq.truncated("A verse that the model was cut off in the middle of, and the"))

    def test_a_reask_at_high_effort_is_the_batchs_english(self):
        p = self.add(good(600), engine="anthropic:claude-sonnet-5-5@high")
        g = self.add(good(601), engine="gemini:gemini-2.5-flash")   # in the batch's ids, another engine: kept
        self.ledger()
        r = self.measure()
        ids = {f["id"] for f in r["B"]}
        self.assertIn(p, ids)
        self.assertNotIn(g, ids)
        self.assertEqual(wq.REASK_ENGINE, "anthropic:claude-sonnet-5-5@high")

    def test_an_empty_refused_on_two_batches_is_listed_not_counted(self):
        pr = self.add("")
        rec = lambda cause: {"doc": W, "lang": "en", "passage_id": pr, "cause": cause, "prompt": VER, "raw": "x",
                             "source": "s", "by": wq.BATCH_MARK}
        self.outcomes([rec("chatter-filter"), rec("refusal-filter")])
        self.ledger()
        rc, out = self.run_wq("--doc", W)
        self.assertIn("parked 0, refused on 2 batches or more 1 apart", out)
        self.assertIn("GATE: PASS", out)
        md = next((self.root / "exports").glob("witness_quality_*.md")).read_text(encoding="utf-8")
        self.assertIn("empty, refused: 1: p", md)
        self.outcomes([rec("chatter-filter"), rec("salvaged")])   # not refused every time: counted
        rc, out = self.run_wq("--doc", W, "--no-write")
        self.assertIn("empties 1 (<= 0)", out)

    def test_the_parked_are_matched_by_id_and_sanskrit(self):
        pp = self.add("")
        text = [t for p, t in self.ids if p == pp][0]
        cleaned = tf.clean_for_mt(normalize_sanskrit(text))
        rec = lambda s: {"doc": W, "lang": "en", "passage_id": pp, "cause": "refusal-filter", "prompt": VER,
                         "raw": "[ILLEGIBLE]", "source": s, "by": "translate_passages"}
        self.outcomes([rec("another text"), rec("another text")])   # its id, but not its Sanskrit: not parked
        self.ledger()
        r = self.measure()
        self.assertEqual((len(r["empties"]["parked"]), r["empty_n"]), (0, 1))
        self.outcomes([rec(cleaned), rec(cleaned)])
        r = self.measure()
        self.assertEqual((len(r["empties"]["parked"]), r["empty_n"], r["parked_n"]), (1, 0, 1))

    def test_a_ledger_record_of_the_wrong_types_is_left_out_with_a_note(self):
        bad = [{"event": "submitted", "doc": W, "batch_id": "msgbatch_x", "n": "many"},
               {"event": "collected", "batch_id": "msgbatch_y", "doc": W, "counts": ["written", 3]},
               {"event": "submitted", "doc": W, "batch_id": 7},
               {"event": "submitted", "doc": W, "batch_id": "msgbatch_z", "cached": "1,2"}]
        self.ledger(extra=bad)
        rc, out = self.run_wq("--doc", W)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("NOTE: the ledger's record"), 4, out)
        self.assertIn("n is not a number", out)
        self.assertIn("counts is not a mapping of numbers", out)
        self.assertIn("batch_id is not text", out)
        self.assertIn("cached is not a list of ids", out)
        self.assertIn("GATE: PASS", out)

    def test_qa_scan_comes_first_where_the_qa_is_not_stored(self):
        self.add("Assembled on the field of dharma, at Kuruksetra, eager to fight, the sons and the sons of", qa=None)
        self.ledger()
        rc, out = self.run_wq("--doc", W)
        nxt = self.line(out, "NEXT:")
        self.assertTrue(nxt.startswith("NEXT: 1) python scripts\\qa_scan.py --doc %s --write   (first: 1 passage(s) "
                                       "have no stored translation_qa" % W), nxt)
        self.assertIn("2) python scripts\\retranslate.py --doc %s --below-qa 0.7   (a dry run: about 1 passage(s)" % W,
                      nxt)

    # helpers
    def measure(self, scope="batch"):
        a = wq.main.__globals__["argparse"].Namespace(
            scope=scope, qa_floor=wq.QA_FLOOR, qa_share=wq.QA_SHARE, max_empties=wq.MAX_EMPTIES,
            max_echo_pct=wq.MAX_ECHO_PCT, max_chatter=wq.MAX_CHATTER, max_dev_pct=wq.MAX_DEV_PCT,
            max_trunc_pct=wq.MAX_TRUNC_PCT, max_dup_pct=wq.MAX_DUP_PCT, iast_run=wq.IAST_RUN,
            max_iast_pct=wq.MAX_IAST_PCT, judge_engine=wq.JUDGE, judge_n=wq.JUDGE_N, batches=False,
            backup_dir="D:\\backups")
        ledger = self.data / "witness_batches.jsonl"
        out = self.data / "translate_outcomes.jsonl"
        jp, js = wq.judge_constants(SCRIPTS / "judge_sample.py")
        ctx = {"recs": wq._jsonl(ledger), "ledger": ledger, "register": wq.register(self.data / "source_verdicts.jsonl"),
               "outcomes": wq.outcomes_of(out), "parked": lambda p: tf.load_parked(out, "en", p, 2),
               "judge_prices": jp, "judge_since": js, "witnesses": {W: "gita"}, "confirmed": {}}
        con = sqlite3.connect(wq._uri(self.db, False), uri=True)
        try:
            return wq.measure(con, a, W, ctx)
        finally:
            con.close()

    def q(self, sql, *a):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql, a).fetchall()
        finally:
            con.close()


class ReleaseRule(Base):
    """The release rule as repair_text.py --release applies it (run here on the same database and register)."""
    N_GOOD = 0

    def release(self):
        d = self.tmp / "empty"
        d.mkdir(exist_ok=True)
        cwd = os.getcwd()
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                rc = rt.main(["--doc", W, "--db", self.db, "--verdicts", str(self.data / "source_verdicts.jsonl"),
                              "--inbox", str(d), "--raw", str(d), "--vision-dir", str(d), "--merged-dir", str(d),
                              "--work", str(d), "--judged-dir", str(d), "--release"])
        finally:
            os.chdir(cwd)
        return rc, buf.getvalue()

    def test_the_same_verdict_as_repair_text(self):
        for i in range(20):
            self.add(good(i) if i < 17 else "")
        n, en = 20, 17
        mine = wq.release_rule(n, en, {"status": "witness"})
        self.assertEqual((mine["t_en"], round(mine["need"], 2), mine["ok"]), (18, 17.1, False))
        rc, out = self.release()
        self.assertEqual(rc, 1, out)
        self.assertIn("REFUSE: not yet: English 17 of 20 passages", out)
        con = sqlite3.connect(self.db)
        pid = con.execute("SELECT id FROM passages WHERE TRIM(COALESCE(translation,''))='' LIMIT 1").fetchone()[0]
        con.execute("UPDATE passages SET translation=? WHERE id=?", (good(99), pid))
        con.commit()
        con.close()
        self.assertTrue(wq.release_rule(n, 18, {"status": "witness"})["ok"])
        self.register([{"doc": W, "status": "witness"}])
        rc, out = self.release()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("REFUSE", out)
        self.assertEqual(rt.verdicts(self.data / "source_verdicts.jsonl")[W]["status"], "released")

    def test_short_by_the_passages_left_out_gives_the_two_choices(self):
        for i in range(30):
            self.add(good(i))                  # sent and answered: 30
        for i in range(10):
            self.add("", batch=False)          # left out as translated elsewhere: 10 of 40
        self.ledger(elsewhere=10)
        (self.data / "witnesses.jsonl").write_text(json.dumps({"doc": "gita", "witness": W, "site": "gretil"}) + "\n",
                                                    encoding="utf-8")
        con = sqlite3.connect(self.db)   # its scan has English: the gate asks --both too
        con.execute("INSERT INTO passages(doc_id, page_no, idx, text, translation) VALUES (2, 1, 1, ?, 'English.')",
                    (A,))
        con.commit()
        con.close()
        rc, out = self.run_wq("--doc", W)
        self.assertIn("English 30 >= 0.95 x 36 (int(0.9 x 40)) = 34.2: NO, short by 5", out)
        self.assertIn("it needs 34.2 English, and at most 30 can be had while 10 passage(s) are left out", out)
        nxt = self.line(out, "NEXT:")
        self.assertEqual(nxt, "NEXT: (a) fill them for the site: python scripts\\witness_batch.py --doc %s "
                              "--include-elsewhere --both --force-undecided --submit --usd 1 --yes   (10 passage(s), "
                              "about $0.02 at this text's measured $0.0020 a passage; drop --yes to see its plan "
                              "first; --both --force-undecided: its gate asks for them with --include-elsewhere)" % W)
        self.assertIn("ALSO: (b) release with the gaps: python scripts\\repair_text.py --doc %s --release --force   "
                      "(the site then shows those 10 verses without English; free)" % W, out)
        md = next((self.root / "exports").glob("witness_quality_*.md")).read_text(encoding="utf-8")
        self.assertIn("short by 5: your choice, (a) or (b)", md)

    def test_en_before_and_the_other_states(self):
        self.assertEqual(wq.release_rule(100, 90, {"status": "in_repair", "en_before": 95})["ok"], False)
        self.assertEqual(wq.release_rule(100, 91, {"status": "in_repair", "en_before": 95})["ok"], True)
        r = wq.release_rule(100, 0, {"status": "released"})
        self.assertEqual((r["checks"], r["ok"]), (False, True))
        self.assertEqual(wq.release_rule(100, 0, {})["status"], "none")


class Judge(Base):
    def test_the_judge_command_and_its_price(self):
        self.ledger()
        con = sqlite3.connect(self.db)
        for i in range(25):
            con.execute("INSERT INTO usage_log(ts, kind, doc, engine, cost_usd) VALUES ('2026-11-01T00:00:00Z', "
                        "'judge', 'x', 'gemini:gemini-2.5-flash', 0.003)")
        con.commit()
        con.close()
        rc, out = self.run_wq("--doc", W, "--judge-n", "10")
        also = [x for x in out.splitlines() if x.startswith("ALSO: python scripts\\judge_sample.py")]
        self.assertEqual(len(also), 1, out)
        self.assertIn("--doc %s --sample-pct 33.334 --limit 10 --skip-judged --engine gemini:gemini-2.5-flash "
                      "--max-usd 0.05" % W, also[0])
        self.assertIn("about $0.030 (usage_log, 25 verdicts, $0.00300 a verdict)", also[0])
        self.assertIn("or --engine anthropic:claude-haiku-5-5: about $0.003", also[0])
        # judge_sample._candidates' sample for that --sample-pct is at least --limit
        n, sp = 30, 33.334
        self.assertGreaterEqual(min(max(3, math.ceil(n * sp / 100.0)), n), 10)

    def test_the_prices_are_read_from_judge_samples_source(self):
        prices, since = wq.judge_constants(SCRIPTS / "judge_sample.py")
        self.assertEqual(since, "2026-10-15")
        self.assertIn("anthropic:claude-haiku-5-5", prices)
        self.assertEqual(wq.judge_constants(self.tmp / "none.py"), (wq.JUDGE_PRICES, wq.METERED_SINCE))

    def test_verdicts_on_this_english_are_read(self):
        self.ledger()
        con = sqlite3.connect(self.db)
        pid = self.ids[3][0]
        con.execute("INSERT INTO mt_reviews(passage_id, lang, engine, prompt_version, score_fidelity, created_at) "
                    "VALUES (?, 'en', 'x', 'judge-v1', 2, '2026-12-12T09:00:00+00:00')", (pid,))
        con.execute("INSERT INTO mt_reviews(passage_id, lang, engine, prompt_version, score_fidelity, created_at) "
                    "VALUES (?, 'en', 'x', 'judge-v1', 1, '2026-11-01T00:00:00+00:00')", (self.ids[4][0],))
        con.commit()
        con.close()
        rc, out = self.run_wq("--doc", W)
        self.assertIn("judge-v1 verdicts on this English: 1, fidelity mean 2.00, 1 at 2 or less", out)
        self.assertIn("python scripts\\retranslate_marked.py --doc %s" % W, out)


if __name__ == "__main__":
    unittest.main()
