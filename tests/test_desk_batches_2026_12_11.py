# -*- coding: ascii -*-
"""DESK_BATCHES_2026_12_11: the desk's /batches page (the e-text witnesses' English by the Batch API, read only: the
Claude credit, the ledger data/witness_batches.jsonl, the last plan, each witness's next command to copy), its Plan again
route (witness_batch.py --all-adopted as a desk job, the confirm route's rules), the e-text chip on the dashboard's rows
(/api/status: "GRETIL copy: <key>" on a scan, "GRETIL e-text" on a witness, linked to /witness-first) and the two
links in the nav. Temp files only; no database of the PC, no network, nothing launched (launch is stubbed)."""
import contextlib, importlib.util, io, json, os, shutil, sqlite3, subprocess, sys, tempfile, types, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
MARK = "DESK_BATCHES_2026_12_11"
DASH = (SCRIPTS / "dashboard.py").read_bytes()
STATIC = (SCRIPTS / "dashboard_static.html").read_bytes()
APPLIED = MARK.encode() in DASH and MARK.encode() in STATIC
try:
    import flask  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


EVIL_W = 'x"><script>alert(1)</script>__w_gretil'
EVIL_S = "<img src=x onerror=alert(2)>"
WITS = [{"doc": "smriti_18yama_smriti", "witness": "smriti_18yama_smriti__w_gretil", "site": "gretil"},
        {"doc": "nirukta", "witness": "nirukta__w_gretil", "site": "gretil"},
        {"doc": "jyotish_surya_siddhanta", "witness": "jyotish_surya_siddhanta__w_etext", "site": "etext"},
        {"doc": "smriti_13parashara_smriti", "witness": "smriti_13parashara_smriti__w_gretil", "site": "gretil"},
        {"doc": EVIL_S, "witness": EVIL_W, "site": "gretil"},
        {"doc": "nirukta", "witness": "nirukta__w_gretil", "ingested": True}]   # a later line, no site
DECISIONS = {"as_of": "2026-12-11T19:00:00", "rule": {}, "texts": [
    {"doc": "smriti_18yama_smriti", "witness": "smriti_18yama_smriti__w_gretil", "key": "adopt"},
    {"doc": "nirukta", "witness": "nirukta__w_gretil", "key": "scan"},
    {"doc": "smriti_13parashara_smriti", "witness": "smriti_13parashara_smriti__w_gretil", "key": "adopt"}]}
CONFIRMED = [{"doc": "smriti_18yama_smriti", "witness": "smriti_18yama_smriti__w_gretil", "key": "adopt", "at": "x"},
             {"doc": "smriti_13parashara_smriti", "witness": "smriti_13parashara_smriti__w_gretil", "key": "adopt"},
             {"doc": "smriti_13parashara_smriti", "witness": "smriti_13parashara_smriti__w_gretil", "key": None}]
# the ledger as witness_batch.py writes it (submit, --collect, --forget, a refused create)
Y = "smriti_18yama_smriti__w_gretil"
P = "smriti_13parashara_smriti__w_gretil"
LEDGER = [
    {"event": "submitting", "doc": Y, "n": 50, "est_usd": 0.1834, "set": "s1", "at": "2026-12-12T09:00:00"},
    {"event": "submitted", "doc": Y, "n": 50, "est_usd": 0.1834, "set": "s1", "batch_id": "msgbatch_A",
     "submitted_at": "2026-12-12T09:00:02"},
    {"event": "collected", "batch_id": "msgbatch_A", "doc": Y, "set": "s1", "at": "2026-12-12T10:00:00",
     "counts": {"written": 49, "kept": 1}, "spent_usd": 0.0911, "tokens": {}},
    {"event": "submitting", "doc": Y, "n": 400, "est_usd": 1.5, "set": "s2", "at": "2026-12-12T11:00:00"},
    {"event": "submitted", "doc": Y, "n": 400, "est_usd": 1.5, "set": "s2", "batch_id": "msgbatch_B",
     "submitted_at": "2026-12-12T11:00:01"},
    {"event": "submitting", "doc": "<b>bold</b>__w_gretil", "n": 7, "est_usd": 2.25, "set": "s3",
     "at": "2026-12-12T12:00:00"},
    {"event": "submitting", "doc": "nirukta__w_gretil", "n": 9, "est_usd": 0.5, "set": "s4", "at": "2026-12-12T12:30:00"},
    {"event": "failed", "doc": "nirukta__w_gretil", "n": 9, "est_usd": 0.5, "set": "s4",
     "error": "<script>x</script> 400", "status": 400},
    {"event": "submitting", "doc": P, "n": 3, "est_usd": 0.4, "set": "s5", "at": "2026-12-12T13:00:00"},
    {"event": "submitted", "doc": P, "n": 3, "est_usd": 0.4, "set": "s5", "batch_id": "msgbatch_C",
     "submitted_at": "2026-12-12T13:00:01"},
    {"event": "abandoned", "batch_id": "msgbatch_C", "set": "s5", "doc": P, "n": 3, "frees_usd": 0.4},
]
# witness_batch.py's plan as it printed it on the backup of 11 Dec (--all-adopted, and one --doc with --force-undecided)
PLAN_OUT = "\n".join([
    "WITNESS_BATCH_2026_12_11: plan, English only, by anthropic:claude-sonnet-5-5; the Batch API (half price)",
    "  the cache: the fixed prompt, about 639 tokens (at least 512 are cached), one block with cache_control ttl 1h",
    "  smriti_18yama_smriti__w_gretil                 send    325  $   0.93 batch, at most $1.14 (sync $1.86; cache 90% "
    "hits $0.81; cache 50% hits $0.98)  English 6 of 331; left out: noise 2",
    "                                                        confirmed by you: adopt",
    "                                                        40 already in English in smriti_18yama_smriti (pages 3-9): left out"
    " (3 of them inside translated spans)",
    "                                                        2 already in English in smriti_18yama_smriti__w_x (page 4): left out",
    "  nirukta__w_gretil                              REFUSED  one translation per text: its scan nirukta has English on "
    "2031 passages; not confirmed by you; not measured yet: python scripts\\witness_first.py --doc nirukta__w_gretil",
    "  smriti_13parashara_smriti__w_gretil            REFUSED  not confirmed by you; not measured yet: python "
    "scripts\\witness_first.py --doc smriti_13parashara_smriti__w_gretil; or: python scripts\\witness_batch.py --doc "
    "smriti_13parashara_smriti__w_gretil --force-undecided",
    "  " + EVIL_W + "  send  10563  $  38.67 batch, at most $45.41 (sync $77.33; cache 90% hits $33.87; cache 50% hits "
    "$39.00)  English 0 of 10563",
    "                                                        not confirmed by you <i>",
    "                                                        WARNING: the passages already in English elsewhere were not "
    "found (OperationalError: <locked>): none left out; --submit refuses",
    "  WARNING: --force-undecided: " + EVIL_W + " is not confirmed by you; sent all the same",
    "REFUSE: <b>a test</b> refusal line",
    "  the Claude credit: $0.11 spent of $190.00 since 2026-12-11 (2 calls), $189.89 left; it expires on 2027-01-08",
    "VERDICT: 1 of 4 witness(es) may be sent: 325 passages without English. Nothing was sent.",
    "NEXT: python scripts\\witness_batch.py --all-adopted --submit --usd 2   (shows what would be sent; free)",
    "ALSO: python scripts\\witness_batch.py --status"])


@unittest.skipUnless(APPLIED and HAVE_FLASK, "the dashboard without DESK_BATCHES_2026_12_11, or no flask")
class TheBatchesPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load("dashboard_bt", SCRIPTS / "dashboard.py")

    def setUp(self):
        d = self.d
        self.td = Path(tempfile.mkdtemp())
        self.old = {k: getattr(d, k) for k in ("WITNESSES_LOG", "WITNESS_FIRST_FILE", "WITNESS_CONFIRMED_FILE",
                                                  "BATCH_LEDGER_FILE", "BATCH_PLAN_FILE", "DESK_DB", "PATH_FILE")}
        self.env = {k: os.environ.get(k) for k in ("SA_CLAUDE_CREDIT_USD", "SA_CLAUDE_CREDIT_SINCE",
                                                   "SA_CLAUDE_CREDIT_EXPIRES")}
        for k in ("WITNESSES_LOG", "WITNESS_FIRST_FILE", "WITNESS_CONFIRMED_FILE", "BATCH_LEDGER_FILE",
                  "BATCH_PLAN_FILE", "PATH_FILE"):
            setattr(d, k, self.td / ("missing_" + k.lower()))
        d.DESK_DB = str(self.td / "missing.db")
        d._BT_ETEXT.update(key=None, res={})

    def tearDown(self):
        for k, v in self.old.items():
            setattr(self.d, k, v)
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.d._BT_ETEXT.update(key=None, res={})
        shutil.rmtree(str(self.td), ignore_errors=True)

    def files(self, ledger=True, plan=True):
        d, td = self.d, self.td
        d.WITNESSES_LOG = td / "witnesses.jsonl"
        d.WITNESSES_LOG.write_text("".join(json.dumps(r) + "\n" for r in WITS), encoding="utf-8")
        d.WITNESS_FIRST_FILE = td / "witness_decisions.json"
        d.WITNESS_FIRST_FILE.write_text(json.dumps(DECISIONS), encoding="utf-8")
        d.WITNESS_CONFIRMED_FILE = td / "witness_confirmed.jsonl"
        d.WITNESS_CONFIRMED_FILE.write_text("".join(json.dumps(r) + "\n" for r in CONFIRMED), encoding="utf-8")
        if ledger:
            d.BATCH_LEDGER_FILE = td / "witness_batches.jsonl"
            d.BATCH_LEDGER_FILE.write_text("".join(json.dumps(r) + "\n" for r in LEDGER) + "not json\n[1, 2]\n\n",
                                           encoding="utf-8")
        if plan:
            d.BATCH_PLAN_FILE = td / "witness_batch_plan.json"
            d.BATCH_PLAN_FILE.write_text(json.dumps({"as_of": "2026-12-11T20:00:00", "rc": 0, "out": PLAN_OUT}),
                                         encoding="utf-8")
        db = td / "context.db"
        con = sqlite3.connect(str(db))
        con.execute("CREATE TABLE usage_log(id INTEGER PRIMARY KEY, ts TEXT, engine TEXT, kind TEXT, cost_usd REAL)")
        con.executemany("INSERT INTO usage_log(ts, engine, kind, cost_usd) VALUES (?, ?, ?, ?)",
                        [("2026-12-11T18:00:00", "anthropic:claude-sonnet-5-5", "translation", 0.06),
                         ("2026-12-11T18:01:00", "anthropic:claude-sonnet-5-5", "translation", 0.05),
                         ("2026-12-01T10:00:00", "anthropic:claude-sonnet-5-5", "translation", 50.0),
                         ("2026-12-11T18:02:00", "gemini:gemini-2.5-flash", "translation", 9.0)])
        con.commit()
        con.close()
        d.DESK_DB = str(db)
        os.environ.update(SA_CLAUDE_CREDIT_USD="190", SA_CLAUDE_CREDIT_SINCE="2026-12-11",
                          SA_CLAUDE_CREDIT_EXPIRES="2027-01-08")

    def get(self, path="/batches", **kw):
        r = self.d.app.test_client().get(path, **kw)
        return r.status_code, r.get_data(as_text=True)

    @staticmethod
    def row(h, w):
        a = h[h.index('href="/repair/%s"' % w):]
        return a[:a.index("</tr>")]

    def test_nothing_there_yet(self):
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("<title>Batches and the credit</title>", h)
        self.assertIn("The credit cannot be read here: the database is not here", h)
        self.assertIn("No batch sent yet: the ledger is not there", h)
        self.assertIn("Not planned here yet: press Plan again", h)
        self.assertIn("No e-text witness (data\\witnesses.jsonl lists none).", h)
        self.assertIn('onclick="btPlan(this)">Plan again (free)</button>', h)
        self.assertIn("Plan again calls no model and sends nothing; it writes the last plan (data\\witness_batch_plan.json) "
                      "and witness_batch.py may write its caches in data\\elsewhere\\", h)
        self.assertIn("<b>--all-adopted</b> sends only the witnesses you confirmed \"adopt\"", h)
        self.assertIn("it may send, without your \"adopt\", only its passages that have no English yet; those already in "
                      "English elsewhere on the desk, or inside a span already translated, are left out", h)
        self.assertIn('<span class="btcopy">python scripts\\witness_batch.py --all-adopted</span>', h)
        self.assertIn("python scripts\\witness_batch.py --collect --yes", h)
        self.assertIn('href="/witness-first"', h)

    def test_the_page_reads_all_of_it(self):
        self.files()
        st, h = self.get()
        self.assertEqual(st, 200)
        # the credit: anthropic rows since 2026-12-11 only ($0.11); open and pending at most $1.50 + $2.25
        self.assertIn("$0.11 spent of $190.00 since 2026-12-11 (2 calls), $189.89 left", h)
        self.assertIn("Sent and not collected (estimated, at most): <b>$3.75</b>; kept back: <b>$15.00</b>; room for a new "
                      "batch: <b class=\"btgood\">$171.14</b>", h)
        self.assertIn("the last submission by 2027-01-06", h)
        # the ledger: one of each state; the estimate beside the meter; the two bad lines said
        for s in ("pending", "open", "failed", "collected", "abandoned"):
            self.assertIn("<span>%s <b>1</b></span>" % s, h)
        self.assertIn("Collected: estimated at most <b>$0.18</b>, metered <b>$0.09</b> (49 passages written); the meter at "
                      "50% of the estimate.", h)
        self.assertIn("2 line(s) of the ledger could not be read", h)
        self.assertIn('<span class="btst" data-s="open">open</span>', h)
        # the plan, witness by witness, and each one's next command to copy
        self.assertIn("As of <b>2026-12-11 20:00:00</b>", h)
        self.assertIn("<b>send 325</b> passages: about $0.93, at most $1.14 (synchronous $1.86)", h)
        self.assertIn("English 6 of 331; left out: noise 2", h)
        self.assertIn('<div class="wfwhy">40 already in English in smriti_18yama_smriti (pages 3-9): left out (3 of them '
                      'inside translated spans)</div>', h)
        self.assertIn('<div class="wfwhy">2 already in English in smriti_18yama_smriti__w_x (page 4): left out</div>', h)
        # the whole text, open, its WARNING and REFUSE lines marked and escaped
        self.assertIn('<details class="wfex" open><summary>The last plan&#39;s whole text (3 line(s) with WARNING or '
                      'REFUSE, marked)</summary>', h)
        self.assertIn('<span class="btbad">REFUSE: &lt;b&gt;a test&lt;/b&gt; refusal line</span>', h)
        self.assertIn("<span class=\"btwarn\">                                                        WARNING: the passages "
                      "already in English elsewhere were not found (OperationalError: &lt;locked&gt;)", h)
        self.assertIn("WITNESS_BATCH_2026_12_11: plan, English only", h[h.index("whole text"):])
        yama = self.row(h, Y)
        self.assertIn("adopt</span>", yama)
        self.assertIn('<span class="btcopy">python scripts\\witness_batch.py --status</span>', yama, "an open batch first")
        self.assertIn("python scripts\\witness_batch.py --collect --yes", yama)
        self.assertIn("python scripts\\db_backup.py &quot;data\\context.db&quot; &quot;D:\\backups\\"
                      "context_pre_witnessbatch_", yama)
        nir = self.row(h, "nirukta__w_gretil")
        self.assertIn("refused", nir)
        self.assertIn('<span class="btcopy">python scripts\\witness_first.py --doc nirukta__w_gretil</span>', nir)
        self.assertIn('<span class="btcopy">python scripts\\witness_batch.py --doc nirukta__w_gretil</span><span '
                      'class="btnote">its plan alone (free)', nir)
        self.assertIn("failed", nir)
        par = self.row(h, P)
        self.assertIn("not confirmed", par, "its adopt was undone (key null)")
        self.assertIn('<span class="btcopy">python scripts\\witness_batch.py --doc %s --force-undecided</span>' % P, par)
        sur = self.row(h, "jyotish_surya_siddhanta__w_etext")
        self.assertIn("not in the last plan", sur)
        self.assertIn("python scripts\\witness_first.py --doc jyotish_surya_siddhanta --show 20", sur)
        self.assertIn("python scripts\\witness_first.py --confirm jyotish_surya_siddhanta__w_etext --as adopt", sur)
        self.assertIn("VERDICT: 1 of 4 witness(es) may be sent", h)
        self.assertIn("Measured on 2026-12-11 19:00:00", h)

    def test_a_sendable_witness_offers_its_preview_trial_and_send(self):
        d = self.d
        pr = d._bt_plan_rows(PLAN_OUT)[0][Y]
        got = d._bt_next(Y, "smriti_18yama_smriti", pr, [], "adopt", "adopt")
        self.assertEqual([c for c, _w in got], [
            "python scripts\\witness_batch.py --doc %s --submit --usd 2" % Y,
            "python scripts\\witness_batch.py --doc %s --limit 50 --submit --usd 1 --yes" % Y,
            "python scripts\\witness_batch.py --doc %s --submit --usd 2 --yes" % Y])
        self.assertIn("free", got[0][1])
        self.assertIn("paid: at most $1.14", got[2][1])
        pr = d._bt_plan_rows(PLAN_OUT)[0][EVIL_W]
        self.assertTrue(all("--force-undecided" in c for c, _w in d._bt_next(EVIL_W, EVIL_S, pr, [], "", "")))
        self.assertEqual(d._bt_next("a__w_gretil", "a", None, [{"state": "pending"}], "adopt", "")[0][0],
                         "python scripts\\witness_batch.py --status")
        self.assertEqual(d._bt_next("a__w_gretil", "a", None, [], "scan", "scan"), [])

    def test_everything_is_escaped(self):
        self.files()
        st, h = self.get()
        self.assertEqual(st, 200)
        for raw in ("<script>alert(1)", EVIL_S, "<b>bold</b>", "<script>x</script>", "not confirmed by you <i>"):
            self.assertNotIn(raw, h)
        self.assertIn("x&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;__w_gretil", h)
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", h)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt;__w_gretil", h)
        self.assertIn('href="/repair/x%22%3E%3Cscript%3Ealert%281%29%3C%2Fscript%3E__w_gretil"', h)
        body = h[h.index('<div class="bt">'):h.index("<script>\n")]
        self.assertNotIn("<script", body)

    def test_missing_and_malformed_files_never_fail_the_page(self):
        d = self.d
        self.files()
        bads = ["", "\x00\xff garbage", "[]", "null", '{"texts": 5}', '{"texts": [null, 3, {"witness": 7}]}',
                '{"out": 5}', '{"as_of": 7, "out": "x"}', '{"as_of": "not a time", "out": "VERDICT: ok"}',
                json.dumps({"event": "collected", "batch_id": "b", "counts": "x", "spent_usd": "abc", "n": "?"}),
                json.dumps({"event": "submitted", "set": None, "batch_id": None, "est_usd": "nan"}),
                '{"doc": 5, "witness": ["a"], "key": {}}']
        for name in ("WITNESSES_LOG", "WITNESS_FIRST_FILE", "WITNESS_CONFIRMED_FILE", "BATCH_LEDGER_FILE",
                     "BATCH_PLAN_FILE"):
            keep = getattr(d, name)
            for bad in bads:
                p = self.td / ("bad_" + name.lower())
                p.write_bytes(bad.encode("latin-1"))
                setattr(d, name, p)
                d._BT_ETEXT.update(key=None, res={})
                st, h = self.get()
                self.assertEqual(st, 200, (name, bad))
                self.assertNotIn("This page could not be drawn", h, (name, bad))
                self.assertIsInstance(d._status_decorate([{"doc": "nirukta"}], d.DESK_DB), list)
            setattr(d, name, keep)
        d.DESK_DB = str(self.td / "witnesses.jsonl")   # not a database
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("The credit cannot be read here", h)

    def test_local_only_by_its_own_name(self):
        self.assertEqual(self.get(environ_base={"REMOTE_ADDR": "10.0.0.5"})[0], 403)
        self.assertEqual(self.get(headers={"Host": "evil.example"})[0], 403, "DNS rebinding")
        self.assertEqual(self.get(base_url="http://127.0.0.1:5057", environ_base={"SERVER_PORT": "5057"})[0], 200)
        self.assertEqual(self.get(headers={"Host": "127.0.0.1:5057"})[0], 403, "another port than its own")
        self.assertEqual(self.get(headers={"Sec-Fetch-Site": "cross-site"})[0], 200, "a link from elsewhere opens it")

    def test_plan_again_is_a_desk_job_with_the_confirm_rules(self):
        d, got = self.d, []
        orig = d.launch
        d.launch = lambda kind, doc, argv, then=None, mode="": (got.append((kind, doc, argv, then, mode)) or "j1")
        c = d.app.test_client()
        try:
            r = c.post("/api/batches/plan", json={})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.get_json()["job"], "j1")
            kind, doc, argv, then, mode = got[-1]
            self.assertEqual((kind, doc, mode), ("repair", "corpus", "batch_plan"))
            self.assertTrue(str(argv[-2]).endswith("witness_batch.py") and argv[-1] == "--all-adopted", argv)
            self.assertFalse(any(a in argv for a in ("--submit", "--collect", "--yes", "--from-dashboard")))
            self.assertIs(then, d._bt_keep_plan)
            n = len(got)
            for kw in ({"data": "x=1", "content_type": "application/x-www-form-urlencoded"},
                       {"json": {}, "headers": {"Origin": "http://elsewhere.example"}},
                       {"json": {}, "headers": {"Sec-Fetch-Site": "cross-site"}},
                       {"json": {}, "environ_base": {"REMOTE_ADDR": "10.0.0.5"}},
                       {"json": {}, "headers": {"Host": "evil.example:5057", "Origin": "http://evil.example:5057",
                                                "Sec-Fetch-Site": "same-origin"}}):
                self.assertEqual(c.post("/api/batches/plan", **kw).status_code, 403, kw)
            job = d.Job(id="bt-busy", kind="repair", doc="corpus", cmd=[], mode="batch_plan")
            with d.JOBS_LOCK:
                d.JOBS[job.id] = job
            try:
                self.assertEqual(c.post("/api/batches/plan", json={}).status_code, 409)
            finally:
                with d.JOBS_LOCK:
                    d.JOBS.pop(job.id, None)
            self.assertEqual(len(got), n, "nothing launched when refused")
            self.assertEqual(c.get("/api/batches/plan").status_code, 405)
        finally:
            d.launch = orig

    def test_the_plan_is_kept_with_its_time(self):
        d = self.d
        d.BATCH_PLAN_FILE = self.td / "sub" / "witness_batch_plan.json"
        d._bt_keep_plan(types.SimpleNamespace(out=PLAN_OUT, rc=0))
        p = json.loads(d.BATCH_PLAN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(p["out"], PLAN_OUT)
        self.assertEqual(p["mark"], MARK)
        self.assertRegex(p["as_of"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertEqual(sorted(x.name for x in d.BATCH_PLAN_FILE.parent.iterdir()), ["witness_batch_plan.json"])
        st, h = self.get()
        self.assertIn("As of <b>%s</b> (0 h ago)" % p["as_of"].replace("T", " "), h)
        self.assertNotIn("Older than 12 hours", h)
        d._bt_keep_plan(None)   # never raises

    def test_a_malformed_amount_spoils_its_row_only(self):
        d = self.d
        self.files()
        bad = PLAN_OUT.replace("at most $1.14", "at most $1.2.3")
        d.BATCH_PLAN_FILE.write_text(json.dumps({"as_of": "2026-12-11T20:00:00", "rc": 0, "out": bad}), encoding="utf-8")
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertNotIn("This page could not be drawn", h)
        yama = self.row(h, Y)
        self.assertIn("its line in the plan could not be read", yama)
        self.assertIn("at most $1.2.3", yama)
        self.assertIn("python scripts\\witness_batch.py --status", yama, "its open batch still comes first")
        self.assertIn("refused", self.row(h, "nirukta__w_gretil"), "the other rows as they are")
        self.assertIn("<b>send 10563</b> passages", h)
        got = d._bt_plan_rows(bad)[0]
        self.assertEqual(set(got[Y]), {"unreadable"})
        self.assertEqual(d._bt_next(Y, "s", got[Y], [], "adopt", "")[0][0], "python scripts\\witness_batch.py --doc %s" % Y)
        orig = d._bt_led_row
        d._bt_led_row = lambda e, usd, r: (_ for _ in ()).throw(ValueError("1.2.3")) if r["state"] == "open" else orig(e, usd, r)
        try:
            st, h = self.get()
        finally:
            d._bt_led_row = orig
        self.assertEqual(st, 200)
        self.assertIn("A line of the ledger could not be shown: ValueError: 1.2.3", h)
        self.assertIn('<span class="btst" data-s="collected">collected</span>', h)
        orig = d._bt_row
        d._bt_row = lambda e, q, usd, w, *a: (_ for _ in ()).throw(KeyError("x")) if w == P else orig(e, q, usd, w, *a)
        try:
            st, h = self.get()
        finally:
            d._bt_row = orig
        self.assertEqual(st, 200)
        self.assertIn("This row could not be read: KeyError", h)
        self.assertIn('href="/repair/nirukta__w_gretil"', h)

    def test_the_parser_reads_witness_batch_as_it_prints(self):
        import witness_batch as wb
        rows = [{"doc": "a__w_gretil", "gate": {"ok": True, "why": "confirmed by you: adopt", "warn": "",
                                                "note": "WARNING: a__w_gretil is not confirmed by you (measured: adopt); "
                                                        "sent by the passage rule: what has no English elsewhere"},
                 "items": [{"id": k} for k in range(12)], "cached": [1], "skipped": {"noise": 3, "parked": 0},
                 "scope": (40, 28), "batch": 0.5, "worst": 0.61, "sync": 1.0, "cache": {0.9: 0.4, 0.5: 0.55},
                 "elsewhere": {"a": [7, 2, 5, 3], "z__w_etext": [1, 3, 3, 0]}, "elsewhere_n": 8, "elsewhere_err": "boom"},
                {"doc": "b-c.d__w_etext", "gate": {"ok": False, "why": "the register holds it: withdrawn (2026-12-01)",
                                                   "warn": ""}},
                {"doc": "e__w_gretil", "gate": {"ok": True, "why": "not confirmed by you",
                                                "warn": "WARNING: --force-undecided: e__w_gretil is not confirmed"},
                 "items": [], "cached": [], "skipped": {}, "scope": (5, 5), "batch": 0.0, "worst": 0.0, "sync": 0.0,
                 "cache": {}}]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            wb.print_plan(rows, "1h")
        got, tail = self.d._bt_plan_rows(buf.getvalue() + "VERDICT: v\nNEXT: n\n")
        a = got["a__w_gretil"]
        self.assertEqual((a["send"], a["batch"], a["worst"], a["sync"], a["have"], a["of"]), (12, 0.5, 0.61, 1.0, 28, 40))
        self.assertEqual(a["why"], "confirmed by you: adopt")
        self.assertIn("left out: noise 3", a["more"])
        self.assertEqual(got["b-c.d__w_etext"], {"refused": "the register holds it: withdrawn (2026-12-01)"})
        self.assertEqual(got["e__w_gretil"]["send"], 0)
        self.assertIn("--force-undecided", got["e__w_gretil"]["warn"])
        self.assertEqual(tail, ["VERDICT: v", "NEXT: n"])
        if hasattr(wb, "passage_rule"):   # TRANSLATED_ELSEWHERE_2026_12_11 applied: its lines under the row
            self.assertEqual(a["elsewhere"], ["7 already in English in a (pages 2-5): left out (3 of them inside "
                                              "translated spans)", "1 already in English in z__w_etext (page 3): left out"])
            self.assertIn("WARNING: the passages already in English elsewhere were not found (boom)", a["warn"])
            self.assertIn("WARNING: a__w_gretil is not confirmed by you (measured: adopt); sent by the passage rule",
                          a["warn"])
            self.assertEqual(a["why"], "confirmed by you: adopt")
        self.assertEqual(self.d._BT_RESERVE, wb.RESERVE_USD)
        self.assertEqual(self.d._BT_DAYS, wb.BATCH_DAYS)

    def test_the_ledger_reads_as_witness_batch_reads_it(self):
        import witness_batch as wb
        led = self.d._bt_ledger(LEDGER)
        self.assertEqual({r["batch_id"] for r in led if r["state"] == "open"},
                         {r["batch_id"] for r in wb.open_batches(LEDGER)})
        self.assertEqual({r["set"] for r in led if r["state"] == "pending"}, {r["set"] for r in wb.pending(LEDGER)})
        self.assertEqual([r["state"] for r in led], ["collected", "open", "pending", "failed", "abandoned"])
        recorded = LEDGER[5:6] + [dict(LEDGER[5], event="submitted", batch_id="msgbatch_R", recorded_at="y")]
        self.assertEqual([(r["state"], r["batch_id"]) for r in self.d._bt_ledger(recorded)], [("open", "msgbatch_R")])
        self.assertEqual(self.d._bt_ledger([{"event": "abandoned", "set": "zz", "frees_usd": 1}])[0]["state"],
                         "abandoned")

    def test_the_rows_carry_the_etext_chip(self):
        d = self.d
        self.files(ledger=False, plan=False)
        rows = [{"doc": "smriti_18yama_smriti"}, {"doc": "nirukta"}, {"doc": "smriti_13parashara_smriti"},
                {"doc": Y}, {"doc": "jyotish_surya_siddhanta"}, {"doc": "other"}]
        out = d._status_decorate(rows, d.DESK_DB)
        by = {r["doc"]: r.get("etext") for r in out}
        self.assertEqual(by["smriti_18yama_smriti"], {"role": "scan", "witness": Y, "site": "gretil",
                                                      "measured": "adopt", "confirmed": "adopt"})
        self.assertEqual((by["nirukta"]["measured"], by["nirukta"]["confirmed"]), ("scan", ""))
        self.assertEqual(by["smriti_13parashara_smriti"]["confirmed"], "", "undone")
        self.assertEqual(by[Y], {"role": "witness", "scan": "smriti_18yama_smriti", "site": "gretil"})
        self.assertEqual(by["jyotish_surya_siddhanta"]["site"], "etext")
        self.assertIsNone(by["other"])
        self.assertEqual([r["doc"] for r in out], [r["doc"] for r in rows])
        d.WITNESSES_LOG = self.td / "gone.jsonl"
        self.assertTrue(all("etext" not in r for r in d._status_decorate(rows, d.DESK_DB)), "read again on a change")

    def test_the_chip_on_the_library_rows(self):
        src = STATIC.decode("utf-8")
        i, j = src.index("function esc(s) {"), src.index("function fmtSize(b)")
        k = src.index("var HELD_LABEL")
        fn = src[i:j] + src[k:src.index("function renderPipeline(rows)", k)]
        self.assertIn("' copy: '", fn)
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        cases = [{"doc": "s", "etext": {"role": "scan", "witness": "s__w_gretil", "site": "gretil", "measured": "scan",
                                        "confirmed": "adopt"}},
                 {"doc": "s", "etext": {"role": "scan", "witness": "s__w_gretil", "site": "gretil", "measured": "unsure",
                                        "confirmed": ""}},
                 {"doc": "s", "etext": {"role": "scan", "witness": "s__w_etext", "site": "etext", "measured": "",
                                        "confirmed": ""}},
                 {"doc": 'q"<b>__w_gretil', "etext": {"role": "witness", "scan": 'q"<b>', "site": "gretil"}},
                 {"doc": "plain"},
                 {"doc": "s", "path": {"path": "done", "label": "done"}, "scholar": {"verses": 117, "passed": 84,
                                                                                   "flagged": 29},
                  "etext": {"role": "scan", "witness": "s__w_gretil", "site": "gretil", "measured": "adopt",
                            "confirmed": ""}}]
        js = fn + ";console.log(JSON.stringify(%s.map(docStateHtml)));" % json.dumps(cases)
        r = subprocess.run([node, "-e", js], capture_output=True, text=True)
        out = json.loads(r.stdout)
        self.assertIn('href="/witness-first"', out[0])
        self.assertIn(">GRETIL copy: adopt (confirmed)</a>", out[0])
        self.assertIn(">GRETIL copy: unsure (measured)</a>", out[1])
        self.assertIn(">e-text copy: not measured</a>", out[2])
        self.assertIn(">GRETIL e-text</a>", out[3])
        self.assertIn("q&quot;&lt;b&gt;", out[3])
        self.assertNotIn('q"<b>', out[3])
        self.assertEqual(out[4], "")
        self.assertIn("SC 117 &middot; 84 passed &middot; 29 flagged", out[5])
        self.assertIn("path: done", out[5])
        self.assertLess(out[5].index("path: done"), out[5].index("GRETIL copy: adopt (measured)"))

    def test_the_nav_and_the_links(self):
        src = STATIC.decode("utf-8")
        nav = src[src.index("NAV_MENUS_2026_10_18"):src.index("</nav>")]
        texts = nav[nav.index("&#128218; Texts</summary>"):nav.index("&#9889; Translate</summary>")]
        self.assertIn('<a href="/witness-first" target="_blank"', texts)
        trans = nav[nav.index("&#9889; Translate</summary>"):nav.index("&#128207; Check</summary>")]
        self.assertIn('<a href="/batches" target="_blank"', trans)
        st, h = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn('href="/witness-first"', h)
        self.assertIn('href="/batches"', h)
        self.assertIn('href="/batches"', self.get("/witness-first")[1])

    def test_ascii_and_the_marker(self):
        src = DASH.decode("utf-8").replace("\r\n", "\n")
        a = src.index("# DESK_BATCHES_2026_12_11 ---")
        b = src.index('REDEEM_FILE = ROOT / "data" / "redeem.json"', a)
        self.assertTrue(src[a:b].isascii())
        self.assertTrue(all(ln.isascii() for ln in src.splitlines() if MARK in ln))
        self.assertTrue(all(ln.isascii() for ln in STATIC.decode("utf-8").splitlines() if MARK in ln))
        self.assertTrue(Path(__file__).read_bytes().isascii())
        self.assertNotIn("--yes", src[src.index("def api_batches_plan"):b], "Plan again never sends")


if __name__ == "__main__":
    unittest.main()
