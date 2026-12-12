# -*- coding: ascii -*-
"""WITNESS_BATCH_2026_12_11: scripts/witness_batch.py, the e-text witnesses' English by Claude Sonnet through the
Message Batches API. A temp repository root (data/witnesses.jsonl, the register, the decisions, the confirmations) and
a temp database (db_utils' schema); a fake anthropic module (messages.batches.create, retrieve, results); no key, no
network, no paid call. The plan is free and writes nothing; the gate; the refusals (--usd, the credit's room, an open
batch); the requests (infer_mt's English prompt, the cache block, the custom_id); the split; --collect (the writers,
the backup's command, the write as translate_passages.py makes it, the meter at the batch price with the 1-hour cache
write, errored and cut-off requests left, no double meter on a second run); --status."""
import contextlib, hashlib, io, json, os, shutil, sqlite3, subprocess, sys, tempfile, types, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

import witness_batch as wb      # noqa: E402
import claude_engine as ce      # noqa: E402
import infer_mt as mt           # noqa: E402
import repair_text as rt        # noqa: E402
import db_utils, cost_tracker   # noqa: E402
from normalize_text import normalize_sanskrit   # noqa: E402
from text_filters import clean_for_mt           # noqa: E402

A = ("\u0927\u0930\u094d\u092e\u0915\u094d\u0937\u0947\u0924\u094d\u0930\u0947 \u0915\u0941\u0930\u0941\u0915\u094d"
     "\u0937\u0947\u0924\u094d\u0930\u0947 \u0938\u092e\u0935\u0947\u0924\u093e \u092f\u0941\u092f\u0941\u0924\u094d"
     "\u0938\u0935\u0903 \u0965")
B = ("\u092e\u093e\u092e\u0915\u093e\u0903 \u092a\u093e\u0923\u094d\u0921\u0935\u093e\u0936\u094d\u091a\u0948\u0935 "
     "\u0915\u093f\u092e\u0915\u0941\u0930\u094d\u0935\u0924 \u0938\u091e\u094d\u091c\u092f \u0965")
C = ("\u0926\u0943\u0937\u094d\u091f\u094d\u0935\u093e \u0924\u0941 \u092a\u093e\u0923\u094d\u0921\u0935\u093e\u0928"
     "\u0940\u0915\u0902 \u0935\u094d\u092f\u0942\u0922\u0902 \u0926\u0941\u0930\u094d\u092f\u094b\u0927\u0928\u0938"
     "\u094d\u0924\u0926\u093e \u0965")
W = "gita__w_gretil"
ENG = "anthropic:claude-sonnet-5-5"
ANS = "Assembled on the field of dharma, at Kuruksetra, eager to fight. //"
PRE = "Here is the translation of the verse, adhering to your specified principles:\n\n" + ANS

ENV = {"SA_CLAUDE_CREDIT_USD": "190", "SA_CLAUDE_CREDIT_SINCE": "2026-10-15", "SA_CLAUDE_CREDIT_EXPIRES": "2027-01-08",
       "ANTHROPIC_API_KEY": "test-key-not-real", "SA_NO_DOTENV": "1", "PYTHONDONTWRITEBYTECODE": "1",
       "SA_TEST_TODAY": "2026-10-20",   # as tests/__init__.py: the tests' own day
       "SA_INCLUDE_ELSEWHERE": "1"}     # TRANSLATED_ELSEWHERE_2026_12_11 came after: these tests are of the text-level rule


# ---------------------------------------------------------------- the fake SDK (no network)
class FakeBatches:
    def __init__(self, s):
        self.s = s

    def create(self, requests):
        import datetime
        bid = "msgbatch_test%d" % (len(self.s["created"]) + 1)
        self.s["created"].append((bid, list(requests)))
        self.s["made"][bid] = datetime.datetime.now(datetime.timezone.utc)
        f, self.s["fail"] = self.s.get("fail"), None
        if f is not None:
            if not getattr(f, "made", True):
                self.s["created"].pop()
            raise f
        return types.SimpleNamespace(id=bid, processing_status="in_progress")

    def one(self, b, n):
        return types.SimpleNamespace(id=b, processing_status=self.s["status"].get(b, "in_progress"),
                                     created_at=self.s["made"][b], request_counts=types.SimpleNamespace(
                                         processing=n, succeeded=0, errored=0, canceled=0, expired=0))

    def list(self, limit=20):   # newest first; iterating pages on to the end, as the SDK's page does
        self.s["listed"] = limit
        every = [(b, len(r)) for b, r in self.s["created"]] + [(b, n) for b, n in self.s["extra"]]
        every.sort(key=lambda x: self.s["made"][x[0]], reverse=True)
        return iter([self.one(b, n) for b, n in every])

    def retrieve(self, bid):
        if bid in dict(self.s["extra"]):
            return self.one(bid, dict(self.s["extra"])[bid])
        n = len(dict(self.s["created"])[bid])
        st = self.s["status"].get(bid, "in_progress")
        return types.SimpleNamespace(id=bid, processing_status=st, created_at=self.s["made"][bid],
                                     request_counts=types.SimpleNamespace(
            processing=0 if st == "ended" else n, succeeded=n if st == "ended" else 0, errored=0, canceled=0, expired=0))

    def results(self, bid):
        self.s["results"] += 1
        if bid in self.s.get("boom", {}):
            raise self.s["boom"].pop(bid)
        return iter([self.s["answer"](r) for r in dict(self.s["created"])[bid]])


STORE = {}


class FakeAnthropic:
    def __init__(self, **kw):
        STORE["kw"] = kw
        self.messages = types.SimpleNamespace(batches=FakeBatches(STORE))

    def with_options(self, **kw):
        STORE["with_options"] = kw
        return self


class Timeout(Exception):
    made = True          # no answer, but the batch was made


class Refused(Exception):
    made = False
    status_code = 400
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "cache_control.ttl"}}


class RateLimited(Exception):
    made = False
    status_code = 429
    body = {"type": "error", "error": {"type": "rate_limit_error", "message": "slow down"}}


FAKE = types.SimpleNamespace(Anthropic=FakeAnthropic)


def usage(i=900, o=120, w1h=0):
    return types.SimpleNamespace(input_tokens=i, output_tokens=o, cache_creation_input_tokens=w1h,
                                 cache_read_input_tokens=0,
                                 cache_creation=types.SimpleNamespace(ephemeral_1h_input_tokens=w1h,
                                                                      ephemeral_5m_input_tokens=0))


def ok_entry(cid, text, stop="end_turn", u=None):
    msg = types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=text)], stop_reason=stop,
                                usage=u or usage())
    return types.SimpleNamespace(custom_id=cid, result=types.SimpleNamespace(type="succeeded", message=msg))


def bad_entry(cid, typ="errored"):
    err = {"type": "error", "error": {"type": "invalid_request_error", "message": "a test error"}}
    return types.SimpleNamespace(custom_id=cid, result=types.SimpleNamespace(type=typ, error=err if typ == "errored"
                                                                             else None))


class Base(unittest.TestCase):
    def setUp(self):
        self.env = {k: os.environ.get(k) for k in list(ENV) + ["SA_SOURCE_VERDICTS", "SA_WITNESS_DECISIONS",
                                                               "SA_WITNESS_CONFIRMED"]}
        self.tmp = Path(tempfile.mkdtemp(prefix="wbatch_"))
        self.root = self.tmp / "repo"
        (self.root / "data").mkdir(parents=True)
        d = self.root / "data"
        os.environ.update(ENV)
        os.environ["SA_SOURCE_VERDICTS"] = str(d / "source_verdicts.jsonl")
        os.environ["SA_WITNESS_DECISIONS"] = str(d / "witness_decisions.json")
        os.environ["SA_WITNESS_CONFIRMED"] = str(d / "witness_confirmed.jsonl")
        self.write("witnesses.jsonl", [{"doc": "gita", "witness": W, "site": "gretil"},
                                       {"doc": "veda", "witness": "veda__w_gretil", "site": "gretil"},
                                       {"doc": "law1926", "witness": "law1926__w_x", "site": "x"}])
        self.write("source_verdicts.jsonl", [{"doc": W, "status": "witness"}, {"doc": "veda__w_gretil",
                                                                                 "status": "witness"}])
        self.write("witness_confirmed.jsonl", [{"doc": "gita", "witness": W, "key": "adopt", "by": "owner"}])
        self.db = str(self.tmp / "context.db")
        con = sqlite3.connect(self.db)
        db_utils.ensure_schema(con); db_utils.migrate_schema(con); cost_tracker.ensure_usage_schema(con)
        self.ids = {}
        for code, cat in (("gita", "epic"), (W, "epic"), ("veda", "veda"), ("veda__w_gretil", "veda"), ("par", "epic")):
            con.execute("INSERT INTO docs(code, category) VALUES (?, ?)", (code, cat))
        rows = [("gita", 1, A, "", "mula", 0.9), ("gita", 2, B, "", "mula", 0.9),
                (W, 1, A, "", "mula", 0.9), (W, 2, B, "", "mula", 0.9), (W, 3, C, "", "mula", 0.9),
                (W, 4, A, "", "noise", 0.9), (W, 5, B, "", "mula", 0.2), (W, 6, C, "The old English. //", "mula", 0.9),
                ("veda", 1, A, "Veda English. //", "mula", 0.9), ("veda__w_gretil", 1, B, "", "mula", 0.9),
                ("par", 1, A, "", "mula", 0.9)]
        for code, idx, text, en, tt, q in rows:
            did = con.execute("SELECT id FROM docs WHERE code=?", (code,)).fetchone()[0]
            con.execute("INSERT INTO passages(doc_id, page_no, idx, text, translation, text_type, quality_score, iast, "
                        "verse_ref, chapter) VALUES (?, 1, ?, ?, ?, ?, ?, 'iast', ?, '1')",
                        (did, idx, text, en, tt, q, "1.%d" % idx))
            self.ids[(code, idx)] = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.commit(); con.close()
        STORE.clear()
        STORE.update(created=[], status={}, results=0, boom={}, fail=None, made={}, extra=[],
                     answer=lambda r: ok_entry(r["custom_id"], ANS))
        self.saved = (wb.SDK, wb.MAX_REQUESTS, dict(wb.CACHE_MIN_TOKENS), rt.dashboard_jobs, wb.LIST_MAX,
                      wb.take_lock)
        wb.SDK = FAKE
        rt.dashboard_jobs = lambda: []   # the dashboard: idle (never asked over the network here)

    def tearDown(self):
        wb.SDK, wb.MAX_REQUESTS = self.saved[0], self.saved[1]
        wb.CACHE_MIN_TOKENS.clear(); wb.CACHE_MIN_TOKENS.update(self.saved[2])
        rt.dashboard_jobs = self.saved[3]
        wb.LIST_MAX, wb.take_lock = self.saved[4], self.saved[5]
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, rows):
        p = self.root / "data" / name
        if name.endswith(".json"):
            p.write_text(json.dumps(rows), encoding="utf-8")
        else:
            p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    def run_wb(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = wb.main(["--db", self.db, "--root", str(self.root)] + list(args))
        return rc, buf.getvalue()

    def q(self, sql, *a):
        con = sqlite3.connect(self.db)
        try:
            return con.execute(sql, a).fetchall()
        finally:
            con.close()

    def ledger(self, event=None):
        return [r for r in wb._jsonl(self.root / "data" / "witness_batches.jsonl") if event in (None, r.get("event"))]


class ThePlan(Base):
    def test_the_plan_is_free_and_counts_as_translate_passages(self):
        before = hashlib.sha256(Path(self.db).read_bytes()).hexdigest()
        rc, out = self.run_wb("--doc", W)
        self.assertEqual(rc, 0, out)
        self.assertIn("send      3", out)   # A, B, C: not the noise, not the low quality, not the one with English
        self.assertIn("quality 1", out)
        self.assertIn("VERDICT: 1 of 1 witness(es) may be sent: 3 passages without English", out)
        self.assertIn("Nothing was sent.", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --doc %s --submit --usd 1" % W, out)
        self.assertIn("FALLBACK_TOKENS", out)
        self.assertEqual(STORE["created"], [])
        self.assertFalse((self.root / "data" / "witness_batches.jsonl").exists())
        self.assertEqual(hashlib.sha256(Path(self.db).read_bytes()).hexdigest(), before)
        self.assertEqual(out.strip().splitlines()[-1][:6], "ALSO: ")

    def test_the_estimate_is_fitted_on_usage_log(self):
        con = sqlite3.connect(self.db)
        for k, (code, L, n, i, o) in enumerate((("t1", 100, 30, 2000, 300), ("t2", 200, 30, 2400, 500),
                                                ("t3", 400, 30, 3200, 900))):
            con.execute("INSERT INTO docs(code) VALUES (?)", (code,))
            did = con.execute("SELECT id FROM docs WHERE code=?", (code,)).fetchone()[0]
            con.execute("INSERT INTO passages(doc_id, page_no, idx, text, engine) VALUES (?, 1, 1, ?, ?)",
                        (did, "x" * L, ENG))
            for _ in range(n):
                con.execute("INSERT INTO usage_log(kind, doc, engine, in_tokens, out_tokens, cost_usd, ok) VALUES "
                            "('translation', ?, ?, ?, ?, 0.01, 1)", (code, ENG, i, o))
        con.commit()
        f = wb.fit(con, "claude-sonnet-5-5")
        con.close()
        self.assertEqual(f["texts"], 3)
        self.assertAlmostEqual(f["a"], 1600.0, places=3); self.assertAlmostEqual(f["b"], 4.0, places=3)
        self.assertAlmostEqual(f["c"], 100.0, places=3); self.assertAlmostEqual(f["d"], 2.0, places=3)
        it = [{"text": "x" * 100}]
        self.assertAlmostEqual(wb.cost_of(it, f, "claude-sonnet-5-5", batch=False), (2000 * 2.0 + 300 * 10.0) / 1e6)
        self.assertAlmostEqual(wb.cost_of(it, f, "claude-sonnet-5-5"), (2000 * 2.0 + 300 * 10.0) / 2e6)
        S = wb.fixed_tokens()
        self.assertAlmostEqual(wb.cost_of(it, f, "claude-sonnet-5-5", "1h", 1.0),
                               ((2000 - S) * 2.0 + S * 2.0 * 0.1 + 300 * 10.0) / 2e6)
        self.assertAlmostEqual(wb.break_even("1h"), 1.0 / 1.9)


class TheGate(Base):
    def gate(self, wit, **kw):
        a = types.SimpleNamespace(both=False, force_undecided=False, doc="")
        a.__dict__.update(kw)
        con = sqlite3.connect(self.db)
        try:
            d = self.root / "data"
            return wb.gate(con, wit, wb.witnesses(self.root), wb.decisions(d / "witness_decisions.json"),
                           wb.confirmed(d / "witness_confirmed.jsonl"), a)
        finally:
            con.close()

    def test_confirmed_adopt(self):
        g = self.gate(W)
        self.assertTrue(g["ok"], g); self.assertEqual(g["why"], "confirmed by you: adopt")

    def test_a_text_of_its_own_is_not_enough(self):
        self.write("witness_confirmed.jsonl", [])
        g = self.gate(W)   # the register says "witness" (every ingested witness) and its scan has no English
        self.assertFalse(g["ok"], g)
        self.assertIn("not confirmed by you; not measured yet: python scripts\\witness_first.py --doc %s" % W, g["why"])
        self.assertIn("--doc %s --force-undecided" % W, g["why"])

    def test_measured_none_waits_for_the_owner(self):
        self.write("witness_confirmed.jsonl", [])
        self.write("witness_decisions.json", {"texts": [{"doc": "gita", "witness": W, "key": "none"}]})
        g = self.gate(W)
        self.assertFalse(g["ok"])
        self.assertIn("measured: nothing to compare (no scan); to send it: python scripts\\witness_first.py --confirm "
                      "%s --as adopt" % W, g["why"])
        rc, out = self.run_wb("--doc", W)
        self.assertIn("REFUSED", out); self.assertIn("VERDICT: 0 of 1 witness(es) may be sent", out)

    def test_released_by_the_owner(self):
        self.write("witness_confirmed.jsonl", [])
        self.write("source_verdicts.jsonl", [{"doc": W, "status": "witness"}, {"doc": W, "status": "released"}])
        g = self.gate(W)
        self.assertTrue(g["ok"], g); self.assertIn("released by you", g["why"])

    def test_force_undecided_only_with_doc(self):
        self.write("witness_confirmed.jsonl", [])
        self.assertFalse(self.gate(W, force_undecided=True)["ok"], "not this witness's --doc")
        g = self.gate(W, force_undecided=True, doc=W)
        self.assertTrue(g["ok"]); self.assertIn("WARNING: --force-undecided", g["warn"])
        rc, out = self.run_wb("--doc", W, "--force-undecided")
        self.assertEqual(rc, 0); self.assertIn("WARNING: --force-undecided", out)
        self.assertIn("--doc %s --force-undecided --submit --usd 1" % W, out)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            self.run_wb("--all-adopted", "--force-undecided")
        self.assertEqual(cm.exception.code, 2); self.assertIn("never with --all-adopted", err.getvalue())

    def test_not_a_witness_and_b_c_law(self):
        self.assertIn("not an e-text witness", self.gate("gita")["why"])
        self.assertIn("B. C. Law", self.gate("law1926__w_x", force_undecided=True, both=True, doc="law1926__w_x")["why"])

    def test_the_register_holds_it(self):
        self.write("source_verdicts.jsonl", [{"doc": W, "status": "witness"}, {"doc": W, "status": "withdrawn"}])
        g = self.gate(W, force_undecided=True, doc=W)
        self.assertFalse(g["ok"]); self.assertIn("the register holds it: withdrawn", g["why"])

    def test_one_translation_per_text_and_the_latest_line(self):
        g = self.gate("veda__w_gretil")
        self.assertFalse(g["ok"]); self.assertIn("one translation per text", g["why"])
        self.assertFalse(self.gate("veda__w_gretil", force_undecided=True, doc="veda__w_gretil")["ok"], "scan English")
        self.write("witness_decisions.json", {"texts": [{"doc": "veda", "witness": "veda__w_gretil", "key": "adopt"}]})
        self.assertFalse(self.gate("veda__w_gretil")["ok"], "a measure is not your decision")
        self.write("witness_confirmed.jsonl", [{"doc": "veda", "witness": "veda__w_gretil", "key": "adopt", "by": "owner"},
                                               {"doc": "veda", "witness": "veda__w_gretil", "key": None, "by": "owner"}])
        self.assertFalse(self.gate("veda__w_gretil")["ok"], "the latest line wins: null is unconfirmed")
        self.write("witness_confirmed.jsonl", [{"doc": "veda", "witness": "veda__w_other", "key": "adopt", "by": "owner"}])
        self.assertFalse(self.gate("veda__w_gretil")["ok"], "the line names another witness")
        self.write("witness_confirmed.jsonl", [{"doc": "veda", "witness": "veda__w_gretil", "key": "adopt", "by": "owner"}])
        self.assertTrue(self.gate("veda__w_gretil")["ok"])

    def test_no_force_hint_when_the_scan_is_not_in_the_database(self):
        self.write("witnesses.jsonl", [{"doc": "gita", "witness": W}, {"doc": "sat", "witness": "sat__w_gretil"}])
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO docs(code) VALUES ('sat__w_gretil')")
        did = con.execute("SELECT id FROM docs WHERE code='sat__w_gretil'").fetchone()[0]
        con.execute("INSERT INTO passages(doc_id, page_no, idx, text) VALUES (?, 1, 1, ?)", (did, A))
        con.commit(); con.close()
        self.write("source_verdicts.jsonl", [{"doc": "sat__w_gretil", "status": "witness"}])
        g = self.gate("sat__w_gretil")
        self.assertFalse(g["ok"])
        self.assertIn("its scan sat is not in the database; to send it: python scripts\\witness_first.py --confirm "
                      "sat__w_gretil --as adopt", g["why"])
        self.assertNotIn("--force-undecided", g["why"])

    def test_confirmed_scan_is_never_sent(self):
        self.write("witness_confirmed.jsonl", [{"doc": "gita", "witness": W, "key": "scan", "by": "owner"}])
        g = self.gate(W, force_undecided=True, doc=W)
        self.assertFalse(g["ok"]); self.assertIn("confirmed by you: the scan gita stays the base", g["why"])


class TheSubmit(Base):
    def test_refusals_send_nothing(self):
        rc, out = self.run_wb("--doc", W, "--submit", "--yes")
        self.assertEqual(rc, 1); self.assertIn("say the ceiling of this run: --usd", out)
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "0.001", "--yes")
        self.assertEqual(rc, 1); self.assertIn("is over --usd", out)
        os.environ["SA_CLAUDE_CREDIT_USD"] = "15.005"
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 1); self.assertIn("over the room in the credit", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --doc %s --limit 1 --submit --usd 1" % W, out)
        os.environ["SA_CLAUDE_CREDIT_USD"] = "190"
        os.environ["SA_CLAUDE_CREDIT_EXPIRES"] = "2026-10-01"
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 1); self.assertIn("expired", out)
        os.environ["SA_CLAUDE_CREDIT_EXPIRES"] = "2026-10-21"   # the tests' day is 2026-10-20 (tests/__init__.py)
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 1); self.assertIn("a batch may take 24 hours", out)
        os.environ["SA_CLAUDE_CREDIT_EXPIRES"] = "2027-01-08"
        rc, out = self.run_wb("--doc", "veda__w_gretil", "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 1); self.assertIn("one translation per text", out)
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes", "--engine", "anthropic:claude-opus-5-5")
        self.assertEqual(rc, 2); self.assertIn("Claude Sonnet", out)
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5")
        self.assertEqual(rc, 0); self.assertIn("Nothing was sent.", out); self.assertIn("--usd 5 --yes", out)
        self.assertEqual(STORE["created"], [])
        self.assertEqual(self.ledger(), [])

    def test_the_requests(self):
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(STORE["created"]), 1)
        bid, reqs = STORE["created"][0]
        self.assertEqual(len(reqs), 3)
        con = sqlite3.connect(self.db)
        for r, (k, text) in zip(reqs, ((1, A), (2, B), (3, C))):
            cleaned = clean_for_mt(normalize_sanskrit(text))
            pid = self.ids[(W, k)]
            self.assertEqual(r["custom_id"], "p%d_%s" % (pid, hashlib.sha256(text.encode()).hexdigest()[:10]))
            self.assertEqual(wb.parse_cid(r["custom_id"])[0], pid)
            p = r["params"]
            self.assertEqual((p["model"], p["max_tokens"]), ("claude-sonnet-5-5", mt.ANTHROPIC_MAX_TOKENS))
            self.assertNotIn("output_config", p)
            want = mt._build_system_prompt(doc_code=W, category="epic", chapter="1", verse_ref="1.%d" % k,
                                           chandas=None, text_type="mula", tgt="en")
            sysb = p["system"]
            self.assertEqual(sysb[0], {"type": "text", "text": mt._SYSTEM_PROMPT_BASE,
                                       "cache_control": {"type": "ephemeral", "ttl": "1h"}})
            self.assertEqual(sysb[0]["text"] + "\n\n" + sysb[1]["text"], want)
            self.assertNotIn("cache_control", sysb[1])
            self.assertEqual(p["messages"], [{"role": "user",
                                              "content": mt._build_user_message(cleaned, "iast", None, None).strip()}])
            self.assertNotIn("\u0939\u093f\u0928\u094d\u0926\u0940", json.dumps(p, ensure_ascii=False))   # no Hindi
        con.close()
        rec = self.ledger("submitted")[0]
        for k in ("batch_id", "doc", "n", "est_usd", "submitted_at", "model"):
            self.assertIn(k, rec)
        self.assertEqual((rec["batch_id"], rec["doc"], rec["n"], rec["model"], rec["cache"]),
                         (bid, W, 3, "claude-sonnet-5-5", "1h"))
        S = wb.fixed_tokens()   # the budget's figure with the cache on: no hit at all
        self.assertAlmostEqual(rec["est_usd"], round(3 * ((1565 - S) * 2.0 + S * 2.0 * 2.0 + 218 * 10.0) / 2e6, 4))
        self.assertGreater(rec["est_usd"], 3 * (1565 * 2.0 + 218 * 10.0) / 2e6)
        self.assertEqual(STORE["with_options"], {"max_retries": 0})
        self.assertEqual([r["event"] for r in self.ledger()], ["submitting", "submitted"])
        self.assertEqual(self.ledger("submitting")[0]["set"], rec["set"])
        self.assertEqual(rec["set"], wb.set_hash(reqs))
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 1); self.assertIn("collect it first", out)
        self.assertEqual(len(STORE["created"]), 1)

    def test_no_cache_when_too_short_or_off_and_the_context(self):
        con = sqlite3.connect(self.db)
        con.execute("UPDATE passages SET translation='The kings. //' WHERE id=?", (self.ids[(W, 1)],))
        con.commit(); con.close()
        wb.CACHE_MIN_TOKENS["claude-sonnet-5-5"] = 100000
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertIn("is under the 100000", out)
        reqs = STORE["created"][0][1]
        self.assertEqual(len(reqs), 2)
        self.assertEqual(reqs[0]["params"]["system"], mt._build_system_prompt(
            doc_code=W, category="epic", chapter="1", verse_ref="1.2", chandas=None, text_type="mula", tgt="en"))
        self.assertIn("=== Preceding verses (for context only", reqs[0]["params"]["messages"][0]["content"])
        self.assertIn("The kings. //", reqs[0]["params"]["messages"][0]["content"])

    def test_more_than_the_maximum_is_split(self):
        wb.MAX_REQUESTS = 2
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes", "--cache", "off")
        self.assertEqual(rc, 0, out)
        self.assertEqual([len(r) for _b, r in STORE["created"]], [2, 1])
        self.assertEqual([r["n"] for r in self.ledger("submitted")], [2, 1])
        self.assertIsInstance(STORE["created"][0][1][0]["params"]["system"], str)


class TheCollect(Base):
    def submit(self):
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 0, out)
        bid, reqs = STORE["created"][0]
        cid = {wb.parse_cid(r["custom_id"])[0]: r["custom_id"] for r in reqs}
        a, b, c = (cid[self.ids[(W, k)]] for k in (1, 2, 3))

        def answer(r):
            if r["custom_id"] == a:
                return ok_entry(a, PRE, u=usage(900, 120, 640))
            if r["custom_id"] == b:
                return ok_entry(b, "Assembled on the", stop="max_tokens", u=usage(900, 8192))
            return bad_entry(c)
        STORE["answer"] = answer
        return bid

    def test_not_ended_then_no_yes_then_writers_then_written_once(self):
        bid = self.submit()
        rc, out = self.run_wb("--collect")
        self.assertIn("none has ended yet", out)
        STORE["status"][bid] = "ended"
        rc, out = self.run_wb("--collect")
        self.assertEqual(rc, 0)
        self.assertIn('NEXT: python scripts\\db_backup.py "%s" "' % self.db, out)   # the --db given
        self.assertIn("context_pre_witnessbatch_", out)
        self.assertIn("ALSO: python scripts\\witness_batch.py --collect --yes", out)
        self.assertEqual(STORE["results"], 0)
        rt.dashboard_jobs = lambda: [{"kind": "translate", "doc": "x", "state": "running"}]
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 1); self.assertIn("another writer runs: the dashboard's job translate x", out)
        rt.dashboard_jobs = lambda: [{"kind": "ocr", "doc": "x", "state": "running"}]
        import datetime
        pr = {"status": "running", "doc": "y", "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
        (self.root / "data" / "translation_progress.json").write_text(json.dumps(pr), encoding="utf-8")
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 1); self.assertIn("translate_passages.py on y", out)
        pr["updated_at"] = "2026-01-01T00:00:00+00:00"
        (self.root / "data" / "translation_progress.json").write_text(json.dumps(pr), encoding="utf-8")
        self.assertEqual(STORE["results"], 0)
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertIn("[UNCHATTER]", out)
        en = dict(self.q("SELECT id, translation FROM passages"))
        self.assertEqual(en[self.ids[(W, 1)]], ANS)
        self.assertEqual(en[self.ids[(W, 2)]], "", "cut off: no English")
        self.assertEqual(en[self.ids[(W, 3)]], "", "errored: no English")
        row = self.q("SELECT mt_prompt_version, engine, translation_qa IS NOT NULL, translated_at IS NOT NULL FROM "
                     "passages WHERE id=?", self.ids[(W, 1)])[0]
        self.assertEqual(row, (mt.PROMPT_VERSIONS["en"], ENG, 1, 1))
        self.assertEqual(self.q("SELECT translation FROM passages_fts WHERE rowid=?", self.ids[(W, 1)])[0][0], ANS)
        self.assertEqual(self.q("SELECT COUNT(*) FROM translations_l10n")[0][0], 0, "never Hindi")
        u = self.q("SELECT kind, doc, engine, in_tokens, out_tokens, cost_usd FROM usage_log ORDER BY id")
        self.assertEqual([r[:3] for r in u], [("translation", W, ENG)] * 2)
        self.assertEqual(u[0][3:5], (1540.0, 120.0))
        self.assertAlmostEqual(u[0][5], (900 * 2.0 + 120 * 10.0 + 640 * 2.5) / 2e6 + 640 * (4.0 - 2.5) / 2e6)
        self.assertAlmostEqual(u[1][5], (900 * 2.0 + 8192 * 10.0) / 2e6)
        self.assertIs(ce.price.__name__, "price"); self.assertFalse(getattr(ce.price, "_wb_1h", False), "restored")
        col = self.ledger("collected")[0]
        self.assertEqual(col["counts"], {"written": 1, "cut_off": 1, "empty": 1, "errored": 1})
        self.assertEqual(col["failed"], 2)
        outcomes = wb._jsonl(self.root / "data" / "translate_outcomes.jsonl")
        self.assertEqual(sorted(r["cause"] for r in outcomes), ["model-empty", "salvaged"])   # as translate_passages
        rc, out = self.run_wb("--collect", "--yes")
        self.assertIn("no batch is open", out)
        # an interrupted collect, run again: nothing is metered or written twice
        lp = self.root / "data" / "witness_batches.jsonl"
        lp.write_text("".join(json.dumps(r) + "\n" for r in self.ledger() if r["event"] != "collected"),
                      encoding="utf-8")
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.q("SELECT COUNT(*) FROM usage_log")[0][0], 2)
        rc, out = self.run_wb("--status")
        self.assertIn("1 collected ($0.00 metered, 0 passages written)", out)   # the second run: nothing again
        self.assertIn("the Claude credit: $0.04 spent", out)

    def test_a_passage_that_has_english_by_then_keeps_it(self):
        bid = self.submit()
        STORE["status"][bid] = "ended"
        STORE["answer"] = lambda r: ok_entry(r["custom_id"], ANS)
        con = sqlite3.connect(self.db)
        con.execute("UPDATE passages SET translation='Made meanwhile. //' WHERE id=?", (self.ids[(W, 2)],))
        con.execute("UPDATE passages SET text=? WHERE id=?", (A + " " + A, self.ids[(W, 3)]))
        con.commit(); con.close()
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out)
        en = dict(self.q("SELECT id, translation FROM passages"))
        self.assertEqual(en[self.ids[(W, 2)]], "Made meanwhile. //")
        self.assertEqual(en[self.ids[(W, 3)]], "", "its Sanskrit changed since it was sent")
        col = self.ledger("collected")[0]
        self.assertEqual(col["counts"], {"written": 1, "kept": 1, "changed": 1})
        self.assertEqual(self.q("SELECT COUNT(*) FROM usage_log")[0][0], 3, "every answer is metered")
        self.assertEqual(self.q("SELECT COUNT(*) FROM mt_cache WHERE engine=?", ENG)[0][0], 2, "a paid answer is kept")
        self.assertEqual(self.q("SELECT COUNT(*) FROM translation_history")[0][0], 0)

    def test_status(self):
        self.submit()
        rc, out = self.run_wb("--status")
        self.assertEqual(rc, 0, out)
        self.assertIn("open msgbatch_test1", out); self.assertIn("in_progress", out)
        self.assertIn("1 batch(es) open (3 requests", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --collect", out)


class TheWriteIsTranslatePassagesOwn(Base):
    def test_the_same_columns_as_translate_passages(self):
        cleaned = clean_for_mt(normalize_sanskrit(A))
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO mt_cache(engine, lang_in, lang_out, text_hash, text, output) VALUES (?,?,?,?,?,?)",
                    (ENG, "sa", "en", mt._hash(cleaned, "en"), cleaned, PRE))
        con.commit(); con.close()
        args = [sys.executable, str(SCRIPTS / "translate_passages.py"), "--db", self.db, "--doc", "par", "--only-page",
                "1", "--only-idx", "1", "--min-quality", "0", "--sleep", "0", "--engine", ENG,
                "--progress", str(self.tmp / "p.json"), "--config", str(self.tmp / "c.json")]
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=str(self.tmp),
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        con = sqlite3.connect(self.db)
        _d, it = wb.item_of(con, self.ids[(W, 1)])
        self.assertEqual(wb.write_english(con, it, PRE, ENG, mt.PROMPT_VERSIONS["en"], W), "written")
        con.close()
        cols = "translation, mt_prompt_version, translation_qa, translation_score, engine"
        theirs = self.q("SELECT %s FROM passages WHERE id=?" % cols, self.ids[("par", 1)])[0]
        mine = self.q("SELECT %s FROM passages WHERE id=?" % cols, self.ids[(W, 1)])[0]
        self.assertEqual(theirs[0], ANS)
        self.assertEqual(mine, theirs)
        fts = lambda i: self.q("SELECT text, iast, translation FROM passages_fts WHERE rowid=?", i)[0]
        self.assertEqual(fts(self.ids[(W, 1)]), fts(self.ids[("par", 1)]))


class TheLedger(Base):
    def submit(self, *extra):
        return self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes", *extra)

    def test_a_create_without_an_answer_is_never_sent_twice(self):
        STORE["fail"] = Timeout("the read timed out")
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("it may have been made", out)
        self.assertEqual([r["event"] for r in self.ledger()], ["submitting"])
        h = self.ledger("submitting")[0]["set"]
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("its batch id was not recorded", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --status", out)
        self.assertEqual(len(STORE["created"]), 1, "not sent again")
        rc, out = self.run_wb("--status")
        self.assertIn("PENDING %s" % W, out)
        self.assertIn("not in the ledger: msgbatch_test1", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --record msgbatch_test1 --set %s" % h, out)
        self.assertIn("1 pending", out)
        rc, out = self.run_wb("--record", "msgbatch_test1", "--set", h)
        self.assertEqual(rc, 0, out)
        self.assertEqual([r["batch_id"] for r in wb.open_batches(self.ledger())], ["msgbatch_test1"])
        self.assertEqual(wb.pending(self.ledger()), [])
        STORE["status"]["msgbatch_test1"] = "ended"
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out); self.assertIn("written 3", out)

    def test_a_refused_create_frees_the_witness(self):
        STORE["fail"] = Refused("invalid_request_error: ttl")
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("HTTP 400 invalid_request_error", out); self.assertIn("--cache off", out)
        self.assertEqual([r["event"] for r in self.ledger()], ["submitting", "failed"])
        STORE["fail"] = RateLimited("429")
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("rate limited (HTTP 429): try again later", out)
        self.assertNotIn("--cache off", out)
        rc, out = self.submit()
        self.assertEqual(rc, 0, out); self.assertEqual(len(STORE["created"]), 1)

    def test_the_match_is_by_size_and_time(self):
        import datetime
        STORE["fail"] = Timeout("connection reset")
        STORE["fail"].made = False
        self.submit()
        pend = self.ledger("submitting")[0]
        h, at = pend["set"], wb.pending_at(pend)
        STORE["extra"] = [("msgbatch_late", 3), ("msgbatch_other", 2), ("msgbatch_old", 3)]
        STORE["made"].update({"msgbatch_late": at + datetime.timedelta(minutes=20),
                              "msgbatch_other": at + datetime.timedelta(minutes=1),
                              "msgbatch_old": at - datetime.timedelta(hours=3)})
        rc, out = self.run_wb("--status")
        self.assertIn("not in the ledger: msgbatch_late", out); self.assertIn("not in the ledger: msgbatch_other", out)
        self.assertNotIn("msgbatch_old", out, "the listing stops at a batch made before the line")
        self.assertNotIn("it may be the pending submission", out)
        self.assertIn("NEXT: python scripts\\witness_batch.py --forget %s" % h, out)
        rc, out = self.run_wb("--record", "msgbatch_late", "--set", h)
        self.assertEqual(rc, 1); self.assertIn("not within 10 minutes after the submission", out)
        rc, out = self.run_wb("--record", "msgbatch_other", "--set", h)
        self.assertEqual(rc, 1); self.assertIn("it has 2 requests, the pending submission 3", out)
        wb.LIST_MAX = 1   # the listing does not reach the line: no --forget
        rc, out = self.run_wb("--status")
        self.assertNotIn("NEXT: python scripts\\witness_batch.py --forget", out)
        self.assertIn("the listing did not reach", out)
        wb.LIST_MAX = 2000
        STORE["extra"].append(("msgbatch_it", 3))
        STORE["made"]["msgbatch_it"] = at + datetime.timedelta(seconds=30)
        rc, out = self.run_wb("--status")
        self.assertIn("NEXT: python scripts\\witness_batch.py --record msgbatch_it --set %s" % h, out)
        rc, out = self.run_wb("--record", "msgbatch_it", "--set", h)
        self.assertEqual(rc, 0, out)

    def test_the_checks_again_under_the_lock(self):
        real = wb.take_lock

        def take(root, what):   # another run sends a batch of the witness just before this one takes the lock
            wb.ledger_add(self.root / "data" / "witness_batches.jsonl",
                          {"event": "submitted", "batch_id": "msgbatch_x", "doc": W, "n": 3, "est_usd": 0.01})
            return real(root, what)
        wb.take_lock = take
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("collect it first", out)
        self.assertEqual(STORE["created"], [])
        self.assertFalse((self.root / "data" / "witness_batch.lock").exists())

    def test_the_lock_by_its_file_time_and_a_lost_race(self):
        import time as _t
        lk = self.root / "data" / "witness_batch.lock"
        lk.write_text("", encoding="utf-8")   # empty: judged by the file's time
        self.assertIsNone(wb.take_lock(self.root, "x")[0])
        old = _t.time() - 7 * 3600
        os.utime(str(lk), (old, old))
        got = wb.take_lock(self.root, "x")[0]
        self.assertIsNotNone(got); wb.free_lock(got)
        lk.write_text("", encoding="utf-8"); os.utime(str(lk), (old, old))
        real_open = os.open

        def taken(*a, **k):   # another run makes it between the removal and this create
            raise FileExistsError(a[0])
        os.open = taken
        try:
            self.assertIsNone(wb.take_lock(self.root, "x")[0])
        finally:
            os.open = real_open

    def test_a_pending_submission_not_made_is_forgotten(self):
        STORE["fail"] = Timeout("connection reset")
        STORE["fail"].made = False
        self.submit()
        h = self.ledger("submitting")[0]["set"]
        rc, out = self.run_wb("--status")
        self.assertIn("NEXT: python scripts\\witness_batch.py --forget %s" % h, out)
        rc, out = self.run_wb("--forget", h)
        self.assertEqual(rc, 0, out); self.assertIn("may be sent again", out)
        rc, out = self.submit()
        self.assertEqual(rc, 0, out)

    def test_forget_frees_the_room_and_the_witness(self):
        self.submit()
        bid = self.ledger("submitted")[0]["batch_id"]
        est = self.ledger("submitted")[0]["est_usd"]
        con = sqlite3.connect(self.db)
        self.assertAlmostEqual(wb.credit_room(con, self.root / "data" / "witness_batches.jsonl", 15.0)[2], est)
        rc, out = self.run_wb("--forget", bid)
        self.assertEqual(rc, 0, out)
        self.assertIn("at most $%.2f of the credit's room is free again, and %s may be sent again" % (est, W), out)
        self.assertIn("it is not cancelled at Anthropic", out)
        self.assertEqual(wb.credit_room(con, self.root / "data" / "witness_batches.jsonl", 15.0)[2], 0.0)
        con.close()
        self.assertEqual(self.ledger("abandoned")[0]["batch_id"], bid)
        rc, out = self.run_wb("--forget", bid)
        self.assertEqual(rc, 1)
        rc, out = self.submit()
        self.assertEqual(rc, 0, out); self.assertEqual(len(STORE["created"]), 2)

    def test_the_lock(self):
        import datetime
        lk = self.root / "data" / "witness_batch.lock"
        lk.write_text(json.dumps({"pid": 1, "at": datetime.datetime.now().isoformat(timespec="seconds"),
                                  "what": "collect"}), encoding="utf-8")
        rc, out = self.submit()
        self.assertEqual(rc, 1); self.assertIn("holds data\\witness_batch.lock (collect", out)
        rc, out = self.run_wb("--collect", "--yes")
        self.assertIn("no batch is open", out)
        self.assertEqual(STORE["created"], [])
        old = datetime.datetime.now() - datetime.timedelta(hours=7)
        lk.write_text(json.dumps({"pid": 1, "at": old.isoformat(timespec="seconds"), "what": "collect"}),
                      encoding="utf-8")
        rc, out = self.submit()
        self.assertEqual(rc, 0, out)
        self.assertFalse(lk.exists(), "freed after the run")


class TheCollectGoesOn(Base):
    def test_one_batch_failing_does_not_stop_the_others(self):
        wb.MAX_REQUESTS = 2
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        self.assertEqual(rc, 0, out)
        b1, b2 = [b for b, _r in STORE["created"]]
        STORE["status"].update({b1: "ended", b2: "ended"})
        STORE["boom"][b1] = RuntimeError("the stream broke")
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 1)
        self.assertIn("FAILED %s" % b1, out); self.assertIn("collected %s" % b2, out)
        self.assertEqual([r["batch_id"] for r in wb.open_batches(self.ledger())], [b1])
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertEqual(wb.open_batches(self.ledger()), [])
        self.assertEqual(self.q("SELECT COUNT(*) FROM passages WHERE translation=?", ANS)[0][0], 3)
        self.assertEqual(self.q("SELECT COUNT(*) FROM usage_log")[0][0], 3)

    def test_a_resume_never_meters_twice(self):
        rc, out = self.run_wb("--doc", W, "--submit", "--usd", "5", "--yes")
        bid = STORE["created"][0][0]
        STORE["status"][bid] = "ended"
        real, calls = ce.meter, []

        def meter(*a, **k):   # the run stops at the first meter: after the write and the mark
            calls.append(1)
            if len(calls) == 1:
                raise KeyboardInterrupt
            return real(*a, **k)
        ce.meter = meter
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.run_wb("--collect", "--yes")
        finally:
            ce.meter = real
        self.assertTrue((self.root / "data" / "witness_batch.lock").exists() is False, "the lock is freed")
        self.assertEqual(self.q("SELECT COUNT(*) FROM passages WHERE translation=?", ANS)[0][0], 1)
        rc, out = self.run_wb("--collect", "--yes")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.q("SELECT COUNT(*) FROM usage_log")[0][0], 2, "the first answer is not metered again")
        self.assertEqual(self.q("SELECT COUNT(*) FROM passages WHERE translation=?", ANS)[0][0], 3)


class TheCredit(Base):
    def test_the_plan_says_nothing_may_be_sent(self):
        os.environ["SA_CLAUDE_CREDIT_EXPIRES"] = "2026-10-01"
        rc, out = self.run_wb("--doc", W)
        self.assertIn("VERDICT: nothing may be sent: the credit has expired (on 2026-10-01)", out)
        self.assertIn("NEXT: python scripts\\claude_engine.py --credit", out)
        os.environ["SA_CLAUDE_CREDIT_EXPIRES"] = "2027-01-08"
        os.environ["SA_CLAUDE_CREDIT_USD"] = "10"
        rc, out = self.run_wb("--doc", W)
        self.assertIn("VERDICT: nothing may be sent: the credit has no room", out)


PATCHER = SCRIPTS / "patch_witness_batch_2026_12_11.py"


@unittest.skipUnless(PATCHER.exists(), "patch_witness_batch_2026_12_11.py is not here")
class ThePatcher(unittest.TestCase):
    NEEDS = ("claude_engine.py", "infer_mt.py", "translate_passages.py", "repair_text.py", "text_filters.py")

    def test_it_writes_once_and_reads_crlf_as_the_same(self):
        self.assertTrue(PATCHER.read_bytes().isascii())
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "scripts").mkdir(); (t / "tests").mkdir()
            for f in self.NEEDS:
                shutil.copy2(SCRIPTS / f, t / "scripts" / f)
            run = lambda *a: subprocess.run([sys.executable, str(PATCHER)] + list(a), cwd=td, capture_output=True,
                                            text=True)
            self.assertIn("CHECK OK: 2 file(s)", run("--check").stdout)
            self.assertEqual(run().returncode, 0)
            later = sorted(SCRIPTS.glob("witness_batch.py.bak_elsewhere_*"))   # TRANSLATED_ELSEWHERE_2026_12_11 came after
            self.assertEqual((t / "scripts" / "witness_batch.py").read_bytes(),
                             (later[0] if later else SCRIPTS / "witness_batch.py").read_bytes())
            for rel in ("scripts/witness_batch.py", "tests/test_witness_batch_2026_12_11.py"):
                (t / rel).write_bytes((t / rel).read_bytes().replace(b"\n", b"\r\n"))   # as git may check it out
            self.assertIn("Nothing to do", run().stdout)


class ThePrice(unittest.TestCase):
    def test_the_1h_write_is_priced_and_restored(self):
        u = usage(900, 120, 640)
        base = ce.price("claude-sonnet-5-5", u, True)
        with wb.priced_1h():
            self.assertAlmostEqual(ce.price("claude-sonnet-5-5", u, True), base + 640 * (2 * 2.0 - 2.5) / 2e6)
            self.assertAlmostEqual(ce.price("claude-sonnet-5-5", usage(900, 120, 0), True),
                                   ce.price.__wrapped__("claude-sonnet-5-5", usage(900, 120, 0), True)
                                   if hasattr(ce.price, "__wrapped__") else (900 * 2.0 + 120 * 10.0) / 2e6)
        self.assertAlmostEqual(ce.price("claude-sonnet-5-5", u, True), base)
        ce.CACHE_1H_WRITE = 2.0
        try:
            with wb.priced_1h():
                self.assertAlmostEqual(ce.price("claude-sonnet-5-5", u, True), base, msg="a claude_engine that prices it")
        finally:
            del ce.CACHE_1H_WRITE


class TheFile(unittest.TestCase):
    def test_ascii_lf_mark_and_never(self):
        raw = (SCRIPTS / "witness_batch.py").read_bytes()
        self.assertTrue(raw.isascii()); self.assertNotIn(b"\r\n", raw)
        self.assertIn(b"WITNESS_BATCH_2026_12_11", raw)
        self.assertNotIn(b"sk-ant", raw)
        self.assertEqual(wb.LANG, "en")
        import re
        self.assertIsNone(re.search(rb"environ\[[\"']MT_ENGINE[\"']\]\s*=", raw), "MT_ENGINE is never set")
        self.assertNotIn(b"_SYSTEM_PROMPT_HI", raw)
        self.assertTrue(Path(__file__).read_bytes().isascii())


if __name__ == "__main__":
    unittest.main()
