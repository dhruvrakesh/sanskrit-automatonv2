# -*- coding: ascii -*-
"""DESK_READ_2026_12_12: the desk's reading entry points. /read ("Read the texts", the first item under Texts): one row
a text, its kind and pair, its counts (from the snapshot data/desk_counts.json, scripts/desk_counts.py), its register
state, its editions (made; published, as the site's index has them) and its links (the reader, the scholarly English,
the edition, the published edition, the site's corpus page); the snapshot built by a desk job when it is missing or old,
or on Refresh counts (POST /api/read/counts: local, JSON, same origin); /library's totals from the snapshot on the
desk's own database (what it shows unchanged); the links on the dashboard's rows (/api/status "read" and the row
renderer, run in node), on /witness-first and on /batches; /desk/<doc>/edition serving the text's own edition only; the
two PowerShell scripts letting the counts' job through; the patcher. Temp files only; no database of the PC, no network, nothing launched (launch is stubbed)."""
import contextlib, importlib.util, io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
MARK = "DESK_READ_2026_12_12"
DASH = (SCRIPTS / "dashboard.py").read_bytes()
STATIC = (SCRIPTS / "dashboard_static.html").read_bytes()
APPLIED = MARK.encode() in DASH and MARK.encode() in STATIC
COUNTS = SCRIPTS / "desk_counts.py"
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


EVIL = '<b>evil</b>"x'
SCAN, WIT, GONE = "scan_a", "scan_a__w_gretil", "gone_text"


def h16(text):
    import scholar_translate as st
    return st.src_hash(text)


def make_db(path, tables=("docs", "passages", "translations_l10n", "scholar_translations")):
    con = sqlite3.connect(str(path))
    if "docs" in tables:
        con.execute("CREATE TABLE docs(id INTEGER PRIMARY KEY, code TEXT, category TEXT, src_path TEXT, glossary TEXT, "
                    "created_at TEXT)")
        con.executemany("INSERT INTO docs(id, code, category) VALUES (?, ?, ?)",
                        [(1, SCAN, "purana"), (2, WIT, "purana"), (3, GONE, None), (4, EVIL, "x<y>"),
                         (5, "old-RETIRED", None)])
    if "passages" in tables:
        con.execute("CREATE TABLE passages(id INTEGER PRIMARY KEY, doc_id INTEGER, page_no INTEGER, idx INTEGER, "
                    "text TEXT, translation TEXT, text_type TEXT, translation_qa REAL)")
        P = []
        for i, (tt, tr, qa) in enumerate([("mula", "one", 0.9), ("mula", "two", 0.7), (None, "three", None),
                                         ("mula", "", None), ("mula", None, None), ("noise", "crumb", 0.1),
                                         ("frontmatter", "preface", None), ("commentary", "gloss", 0.5)], 1):
            P.append((i, 1, 1, i, "scan verse %d" % i, tr, tt, qa))
        for i, (tt, tr) in enumerate([("mula", "w one"), ("mula", ""), ("mula", None), ("mula", None),
                                      ("noise", None)], 21):
            P.append((i, 2, 1, i, "witness verse %d" % i, tr, tt, None))
        P += [(31, 3, 1, 1, "gone 1", "g1", "mula", None), (32, 3, 1, 2, "gone 2", "g2", "mula", None),
              (41, 4, 1, 1, "evil 1", "e1", "mula", 0.8)]
        con.executemany("INSERT INTO passages VALUES (?, ?, ?, ?, ?, ?, ?, ?)", P)
    if "translations_l10n" in tables:
        con.execute("CREATE TABLE translations_l10n(id INTEGER PRIMARY KEY, passage_id INTEGER, lang TEXT, translation "
                    "TEXT)")
        con.executemany("INSERT INTO translations_l10n(passage_id, lang, translation) VALUES (?, ?, ?)",
                        [(1, "hi", "h1"), (2, "hi", "h2"), (7, "hi", "h7"), (3, "hi", "  "), (1, "en", "e1"),
                         (21, "hi", "wh")])
    if "scholar_translations" in tables:
        con.execute("CREATE TABLE scholar_translations(id INTEGER PRIMARY KEY, passage_id INTEGER, doc_code TEXT, "
                    "src_hash TEXT, version INTEGER, translation TEXT, status TEXT, engine TEXT, review_verdict TEXT, "
                    "cost_usd REAL, created_at TEXT)")
        S = [(1, 21, WIT, h16("witness verse 21"), 1, "old", "flagged", "e", None),
             (2, 21, WIT, h16("witness verse 21"), 2, "new", "passed", "e", "accept"),
             (3, 22, WIT, h16("witness verse 22"), 1, "x", "flagged", "e", None),
             (4, 23, WIT, "stalehash", 1, "y", "passed", "e", None),
             (5, 25, WIT, h16("witness verse 25"), 1, "z", "passed", "e", None)]
        con.executemany("INSERT INTO scholar_translations(id, passage_id, doc_code, src_hash, version, translation, "
                        "status, engine, review_verdict) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", S)
    con.commit()
    con.close()


def build_counts(db, out):
    r = subprocess.run([sys.executable, str(COUNTS), "--db", str(db), "--out", str(out)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r


@unittest.skipUnless(COUNTS.exists(), "scripts/desk_counts.py is not here")
class TheCounts(unittest.TestCase):
    def setUp(self):
        self.td = Path(tempfile.mkdtemp())
        self.db = self.td / "context.db"
        make_db(self.db)

    def tearDown(self):
        shutil.rmtree(str(self.td), ignore_errors=True)

    def test_one_grouped_query_a_table(self):
        out = self.td / "desk_counts.json"
        r = build_counts(self.db, out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("VERDICT: counted 5 texts in ", r.stdout)
        raw = out.read_bytes()
        self.assertTrue(raw.isascii())
        self.assertEqual([p.name for p in self.td.iterdir() if ".tmp_" in p.name], [], "written whole, then renamed")
        d = json.loads(raw)
        self.assertEqual(d["mark"], MARK)
        a = d["docs"][SCAN]
        # the Library's: all but noise and front matter (8 - 2 = 6), with English 4 (one, two, three, gloss)
        self.assertEqual((a["passages"], a["en_all"]), (6, 4))
        # the desk's: the verses (mula, a NULL type counts as mula: 5) and those with English (one, two, three)
        self.assertEqual((a["mula"], a["en"]), (5, 3))
        self.assertEqual((a["hi_all"], a["hi"]), (3, 2), "the Library's Hindi rows; the verses with Hindi")
        self.assertEqual(a["qa"], round((0.9 + 0.7 + 0.1 + 0.5) / 4, 2), "every passage with a QA, as the Library")
        self.assertIsNone(a["sc"])
        w = d["docs"][WIT]["sc"]
        self.assertEqual((w["verses"], w["passed"], w["flagged"], w["accepted"], w["stale"], w["set_aside"]),
                         (2, 1, 1, 1, 1, 1))
        self.assertEqual(d["docs"]["old-RETIRED"]["passages"], 0)
        self.assertEqual(d["missing"], [])

    @unittest.skipUnless(HAVE_FLASK, "no flask")
    def test_the_same_counts_as_the_dashboards_own(self):
        d = load("dashboard_rd_c", SCRIPTS / "dashboard.py")
        out = self.td / "desk_counts.json"
        self.assertEqual(build_counts(self.db, out).returncode, 0)
        snap = json.loads(out.read_text(encoding="ascii"))["docs"]
        con = sqlite3.connect(str(self.db))
        try:
            dc = d._desk_counts(con)
            d._SCHOLAR_COVER.update(key=None, at=0.0, res={})
            sc = d._scholar_cover(con)
        finally:
            con.close()
        for c, n in dc.items():
            self.assertEqual((snap[c]["mula"], snap[c]["en"]), (n["mula"], n["en"]), c)
        for c, v in sc.items():
            for k in ("verses", "passed", "flagged", "source_doubt", "accepted", "rejected", "stale", "set_aside"):
                self.assertEqual(snap[c]["sc"][k], v.get(k, 0), (c, k))

    def test_the_rename_is_tried_again_and_the_temporary_file_never_left(self):
        sys.path.insert(0, str(SCRIPTS))
        dc = load("desk_counts_t", COUNTS)
        out = self.td / "desk_counts.json"
        out.write_text("old", encoding="ascii")
        calls, real = [], os.replace

        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(13, "in use by another process")
            return real(a, b)
        dc.os.replace = flaky
        try:
            dc.write(out, {"a": 1}, pause=0.01)
            self.assertEqual(len(calls), 3)
            self.assertEqual(json.loads(out.read_text(encoding="ascii")), {"a": 1})
            calls.clear()
            dc.os.replace = lambda a, b: (calls.append(1), (_ for _ in ()).throw(PermissionError(13, "held")))
            with self.assertRaises(PermissionError):
                dc.write(out, {"a": 2}, pause=0.01)
            self.assertEqual(len(calls), 5, "five tries")
            self.assertEqual(json.loads(out.read_text(encoding="ascii")), {"a": 1}, "the counts before stay")
        finally:
            dc.os.replace = real
        self.assertEqual([p.name for p in self.td.iterdir() if ".tmp_" in p.name], [], "no temporary file left")
        dc.os.replace = lambda a, b: (_ for _ in ()).throw(PermissionError(13, "held"))
        try:
            with contextlib.redirect_stdout(io.StringIO()) as o:
                rc = dc.main(["--db", str(self.db), "--out", str(out)])
        finally:
            dc.os.replace = real
        self.assertEqual(rc, 3)
        self.assertIn("FAIL: ", o.getvalue())
        self.assertEqual([p.name for p in self.td.iterdir() if ".tmp_" in p.name], [])

    def test_missing_tables_and_no_database(self):
        db2 = self.td / "only_docs.db"
        make_db(db2, tables=("docs",))
        out = self.td / "c2.json"
        r = build_counts(db2, out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the passages table is not in the database", r.stdout)
        d = json.loads(out.read_text(encoding="ascii"))
        self.assertEqual(sorted(d["missing"]), ["passages", "scholar_translations", "translations_l10n"])
        self.assertEqual(d["docs"][SCAN]["mula"], 0)
        r = build_counts(self.td / "none.db", self.td / "c3.json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUSE: the database is not here", r.stdout)
        self.assertFalse((self.td / "c3.json").exists())
        self.assertFalse((self.td / "none.db").exists(), "never created")


@unittest.skipUnless(APPLIED and HAVE_FLASK, "the dashboard without DESK_READ_2026_12_12, or no flask")
class TheReadPage(unittest.TestCase):
    NAMES = ("DESK_DB", "WITNESSES_LOG", "WITNESS_FIRST_FILE", "WITNESS_CONFIRMED_FILE", "BATCH_LEDGER_FILE",
             "BATCH_PLAN_FILE", "PATH_FILE", "READ_COUNTS_FILE", "READ_EDITIONS_FILE", "READ_SITE_INDEX",
             "READ_EXPORTS_DIR", "READ_SYNC_LOG", "READ_RAW_DIR", "WITNESS_DIR", "launch", "_desk_titles")
    ENV = ("SA_SOURCE_VERDICTS", "SA_WITNESSES", "SA_WITNESS_CONFIRMED", "SA_EDITIONS", "SA_RAW_WITNESS")

    @classmethod
    def setUpClass(cls):
        cls.d = load("dashboard_rd", SCRIPTS / "dashboard.py")

    def setUp(self):
        d = self.d
        self.td = Path(tempfile.mkdtemp())
        self.old = {k: getattr(d, k) for k in self.NAMES}
        self.env = {k: os.environ.get(k) for k in self.ENV}
        td = self.td
        for k in ("WITNESSES_LOG", "WITNESS_FIRST_FILE", "WITNESS_CONFIRMED_FILE", "BATCH_LEDGER_FILE",
                  "BATCH_PLAN_FILE", "PATH_FILE", "READ_SYNC_LOG"):
            setattr(d, k, td / ("missing_" + k.lower()))
        d.DESK_DB = str(td / "context.db")
        d.READ_COUNTS_FILE = td / "desk_counts.json"
        d.READ_EDITIONS_FILE = td / "editions.json"
        d.READ_SITE_INDEX = td / "site" / "index.json"
        d.READ_EXPORTS_DIR = td / "exports"
        d.READ_RAW_DIR = td / "raw"
        d.WITNESS_DIR = td / "raw_witness"
        d._desk_titles = lambda: {SCAN: "The Scan <A>"}
        self.launched = []

        def fake(kind, doc, argv, then=None, mode=""):
            self.launched.append((kind, doc, mode, [str(x) for x in argv]))
            return "job-%d" % len(self.launched)
        d.launch = fake
        os.environ.update(SA_SOURCE_VERDICTS=str(td / "source_verdicts.jsonl"), SA_WITNESSES=str(td / "witnesses.jsonl"),
                          SA_WITNESS_CONFIRMED=str(td / "witness_confirmed.jsonl"), SA_EDITIONS=str(td / "editions.json"),
                          SA_RAW_WITNESS=str(td / "raw_witness"))
        self.forget()

    def forget(self):
        d = self.d
        d._RD_CACHE.update(at=0.0, key=None, res=None)
        d._RD_SITE.update(at=0.0, key=None, dbkey=None, res=None)
        for c in (d._RD_EDS, d._RD_MADE, d._RD_RUNS, d._RD_KNOWN, d._RD_REG, d._RD_WAT, d._RD_PAGES):
            c.update(key=None)
        d._RD_EDS.update(res=None)
        d._RD_RUNS.update(res=None)
        d._RD_COUNTS.update(key=None, res=None)
        d._RD_AUTO.update(at=0.0)
        d._SCHOLAR_COVER.update(key=None, at=0.0, res={})
        d._BT_ETEXT.update(key=None, res={})

    def tearDown(self):
        for k, v in self.old.items():
            setattr(self.d, k, v)
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.forget()
        shutil.rmtree(str(self.td), ignore_errors=True)

    def files(self, sent=True, counts=True, export=True):
        d, td = self.d, self.td
        make_db(td / "context.db")
        (td / "source_verdicts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
            {"doc": GONE, "status": "withdrawn", "reason": "a better <scan>", "at": "2026-12-01T10:00:00"},
            {"doc": WIT, "status": "witness"}, {"doc": WIT, "status": "released", "at": "2026-12-11T09:00:00"},
            {"doc": SCAN, "status": "in_repair"}, {"doc": SCAN, "status": "restored"}]) + "not json\n", encoding="utf-8")
        d.WITNESSES_LOG = td / "witnesses.jsonl"
        d.WITNESSES_LOG.write_text(json.dumps({"doc": SCAN, "witness": WIT, "site": "gretil"}) + "\n", encoding="utf-8")
        d.READ_SYNC_LOG = td / "corpus_sync_log.jsonl"
        say = ("%s: sent with its credit (CC BY-NC-SA 4.0; GRETIL; x)" % WIT if sent else
               "%s: released and licensed (x) but not sent: the site cannot show its credit yet" % WIT)
        d.READ_SYNC_LOG.write_text("".join(json.dumps(r) + "\n" for r in [
            {"apply": True, "stopped": "done", "error": None, "ts": "2026-12-12T05:00:00Z",
             "witnesses": ["%s: released and licensed (x) but not sent: the site cannot show its credit yet" % WIT]},
            {"apply": True, "stopped": "done", "error": None, "ts": "2026-12-12T07:03:08Z", "held": [],
             "witnesses": [say, "%s: not confirmed: compare and confirm on /witness-first" % WIT,
                           "11 other witness(es) stay local: the register says witness"]},
            {"apply": True, "stopped": "error", "error": "corpus-ingest unreachable", "ts": "2026-12-12T09:00:00Z",
             "witnesses": [], "held": []},
            {"apply": True, "stopped": "done", "error": None, "ts": "2026-12-12T09:30:00Z",
             "witnesses": ["other__w_gretil: sent with its credit (x)"]},   # a run scoped by --doc other
            {"apply": False, "stopped": "done", "error": None, "ts": "2026-12-12T10:00:00Z", "witnesses": []}]),
            encoding="utf-8")
        d.READ_EDITIONS_FILE.write_text(json.dumps({"site_repo": str(td / "nowhere"), "editions": [
            {"slug": "witness-ed", "enabled": True, "doc": WIT, "pages": [1, 3], "title": "The <i>edition</i>"},
            {"slug": "off-one", "enabled": False, "doc": SCAN, "title": "Off"},
            {"slug": "not-yet", "enabled": True, "doc": SCAN, "title": "Not yet <u>"},
            {"slug": "Bad Slug", "enabled": True, "doc": SCAN, "title": "bad"}]}), encoding="utf-8")
        (td / "site").mkdir()
        d.READ_SITE_INDEX.write_text(json.dumps({"editions": [
            {"slug": "witness-ed", "file": "/scholarly/witness-ed.html", "prose": "/scholarly/witness-ed-prose.html",
             "doc": WIT, "title": "The <i>edition</i>", "pages": [1, 3], "verses": 2},
            {"slug": "evil", "file": "javascript:alert(1)", "doc": GONE, "title": "x\"><script>alert(3)</script>"}]}),
            encoding="utf-8")
        if export:
            d.READ_EXPORTS_DIR.mkdir()
            (d.READ_EXPORTS_DIR / "scan_a_w_gretil_1-3_scholar.html").write_text("<p>the witness's edition</p>",
                                                                                encoding="utf-8")
            (d.READ_EXPORTS_DIR / "scan_a_1-3.html").write_text("<p>a working edition</p>", encoding="utf-8")
        if counts:
            r = build_counts(td / "context.db", d.READ_COUNTS_FILE)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def get(self, path="/read", **kw):
        r = self.d.app.test_client().get(path, **kw)
        return r.status_code, r.get_data(as_text=True)

    @staticmethod
    def row(h, code):
        a = h[h.index('<tr class="rdrow" id="rd-%s"' % code):]
        return a[:a.index("</tr>")]

    def test_nothing_there_yet(self):
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("<title>Read the texts</title>", h)
        self.assertIn("the database is not here", h)
        self.assertIn("No text in the database.", h)
        self.assertIn("The counts are not built yet", h)
        self.assertIn('onclick="rdCounts(this)"', h)

    def test_the_rows_and_their_links(self):
        self.files()
        t0 = time.time()
        st, h = self.get()
        self.assertLess(time.time() - t0, 2.0)
        self.assertEqual(st, 200)
        self.assertIn("The counts are of <b>", h)
        self.assertNotIn("old-RETIRED", h)
        s = self.row(h, SCAN)
        self.assertIn("<b>The Scan &lt;A&gt;</b>", s)
        self.assertIn('href="/reader/scan_a"', s)
        self.assertIn("scan<br><span class=\"small\">its e-text: <a href=\"/reader/scan_a__w_gretil\"", s)
        self.assertIn('<td class="num">5</td>', s)
        self.assertIn('3 <span class="small">60%</span>', s)
        self.assertIn('<td class="num">2</td>', s, "the verses with Hindi")
        self.assertIn('data-rel="1"', s, "restored after its repair: released")
        self.assertNotIn("/scholar/scan_a", s, "no scholarly English")
        self.assertNotIn("/desk/scan_a/edition", s, "its witness's edition is not its own")
        self.assertIn("Not yet &lt;u&gt; <span class=\"small\">enabled in configs\\editions.json, not yet on the site", s)
        self.assertIn('href="https://srangam.nartiang.org/corpus/scan_a"', s)
        self.assertNotIn("off-one", s)
        w = self.row(h, WIT)
        self.assertIn("The Scan &lt;A&gt; (the GRETIL e-text)", w)
        self.assertIn('data-kind="witness"', w)
        self.assertIn('GRETIL e-text witness of <a href="/reader/scan_a" target="_blank">scan_a</a>', w)
        self.assertIn('href="/scholar/scan_a__w_gretil"', w)
        self.assertIn('href="/scholar/scan_a__w_gretil/prose"', w)
        self.assertIn("2 <span class=\"small\">(1 passed, 1 flagged)</span>", w)
        self.assertIn('href="/desk/scan_a__w_gretil/edition"', w)
        self.assertIn('<a href="https://srangam.nartiang.org/scholarly/witness-ed.html" target="_blank" rel="noopener">'
                      'The &lt;i&gt;edition&lt;/i&gt;</a> <span class="small">pages 1-3, 2 verses</span>', w)
        self.assertIn('href="https://srangam.nartiang.org/scholarly/witness-ed-prose.html"', w)
        self.assertIn('href="https://srangam.nartiang.org/corpus/scan_a__w_gretil" target="_blank" rel="noopener" '
                      'title="Its page in the working corpus on Srangam, for signed-in readers: by the mirror&#x27;s '
                      'rule, sent by its run of 2026-12-12 07:03:08Z">On the site</a>', w,
                      "sent by the newest successful run that names it; the failed and the scoped runs do not undo it")
        self.assertIn(">released</span>", w)
        g = self.row(h, GONE)
        self.assertIn(">withdrawn from the site</span>", g)
        self.assertIn('title="a better &lt;scan&gt; (2026-12-01)"', g)
        self.assertNotIn("/corpus/gone_text", g)
        self.assertIn('href="https://srangam.nartiang.org/scholarly/evil.html"', g, "a file of the index not of the "
                      "site's form: its slug's address")
        self.assertNotIn("javascript:", h)
        self.assertLess(h.index('id="rd-%s"' % SCAN), h.index('id="rd-%s"' % WIT), "the witness under its scan")
        self.assertIn("On the site: by the mirror's rule and its last run (2026-12-12 09:30:00Z).", h,
                      "the newest successful run, not the failed one")
        self.assertIn("<span><b>4</b> texts</span>", h)
        self.assertEqual(self.launched, [], "a fresh snapshot: nothing started")

    def test_a_witness_waiting_for_its_credit_is_not_on_the_site(self):
        self.files(sent=False)
        w = self.row(self.get()[1], WIT)
        self.assertNotIn("/corpus/", w)

    def test_a_failed_run_and_a_scoped_run_change_nothing(self):
        self.files()
        runs = self.d._rd_runs()
        self.assertEqual(runs["last"], "2026-12-12T09:30:00Z")
        self.assertEqual(runs["seen"][WIT], (True, "2026-12-12T07:03:08Z"))
        self.assertEqual(runs["seen"]["other__w_gretil"], (True, "2026-12-12T09:30:00Z"))
        self.assertNotIn("11", "".join(runs["seen"]))
        with open(str(self.d.READ_SYNC_LOG), "a", encoding="utf-8") as f:   # a later run: not sent now
            f.write(json.dumps({"apply": True, "stopped": "done", "error": None, "ts": "2026-12-12T11:00:00Z",
                                "witnesses": ["%s: not sent: credit incomplete" % WIT]}) + "\n")
        self.assertEqual(self.d._rd_runs()["seen"][WIT], (False, "2026-12-12T11:00:00Z"), "read again on a change")
        self.forget()
        self.assertNotIn("/corpus/scan_a__w_gretil", self.row(self.get()[1], WIT))

    def test_a_text_changed_after_the_run_is_sent_at_the_next(self):
        self.files()
        with open(self.td / "source_verdicts.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"doc": SCAN, "status": "released", "at": "2026-12-14T09:00:00"}) + "\n")
        s = self.row(self.get()[1], SCAN)
        self.assertIn('title="By the mirror&#x27;s rule (sent at its next run): it changed after the mirror&#x27;s last '
                      'successful run (2026-12-12 09:30:00Z)">On the site (next run)</a>', s)
        self.forget()
        self.d.READ_RAW_DIR.mkdir()
        (self.td / "source_verdicts.jsonl").write_text("", encoding="utf-8")
        page = self.d.READ_RAW_DIR / "gone_text_0001.jsonl"
        page.write_text("{}", encoding="utf-8")
        for n in ("0001", "0002", "0010"):
            (self.d.READ_RAW_DIR / ("%s_%s.jsonl" % (SCAN, n))).write_text("{}", encoding="utf-8")
        new = time.time() + 86400
        os.utime(str(self.d.READ_RAW_DIR / ("%s_0010.jsonl" % SCAN)), (new, new))   # its highest page
        s = self.row(self.get()[1], SCAN)
        self.assertIn(">On the site (next run)</a>", s, "a page newer than the run")
        rows = self.d._rd_status([{"doc": SCAN, "last_activity": new}, {"doc": SCAN, "last_activity": 1.0}],
                                 self.d.DESK_DB)
        self.assertTrue(rows[0]["read"]["site_next"])
        self.assertNotIn("site_next", rows[1]["read"])

    def test_everything_is_escaped(self):
        self.files()
        h = self.get()[1]
        self.assertNotIn("<b>evil</b>", h)
        self.assertNotIn("<script>alert(3)", h)
        self.assertNotIn("<i>edition</i>", h)
        e = self.row(h, "&lt;b&gt;evil&lt;/b&gt;&quot;x")
        self.assertIn('href="/reader/%3Cb%3Eevil%3C%2Fb%3E%22x"', e)
        self.assertIn('href="https://srangam.nartiang.org/corpus/%3Cb%3Eevil%3C%2Fb%3E%22x"', e)
        self.assertIn('data-q="&lt;b&gt;evil&lt;/b&gt;&quot;x', e)

    def test_missing_tables_and_files_never_fail_the_page(self):
        td = self.td
        make_db(td / "context.db", tables=("docs",))
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn('id="rd-scan_a"', h)
        self.assertIn("not counted yet", h)
        r = build_counts(td / "context.db", self.d.READ_COUNTS_FILE)
        self.assertEqual(r.returncode, 0)
        self.forget()
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("The passages table is not in the database.", h)
        self.d.READ_COUNTS_FILE.write_text("{not json", encoding="utf-8")
        self.forget()
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("The counts are not readable (data\\desk_counts.json) yet", h)
        (td / "context.db").unlink()
        con = sqlite3.connect(str(td / "context.db"))
        con.execute("CREATE TABLE other(x)")
        con.commit()
        con.close()
        self.forget()
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("the docs table cannot be read", h)

    def test_a_missing_or_old_snapshot_starts_one_build(self):
        self.files(counts=False)
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertEqual(len(self.launched), 1)
        kind, doc, mode, argv = self.launched[0]
        self.assertEqual((kind, doc, mode), ("repair", "desk_counts", "desk_counts"))
        self.assertTrue(argv[-5].endswith("desk_counts.py"), argv)
        self.assertEqual(argv[-4:], ["--db", self.d.DESK_DB, "--out", str(self.d.READ_COUNTS_FILE)])
        self.assertIn('data-job="job-1"', h)
        self.assertIn("they are being counted now", h)
        self.get()
        self.assertEqual(len(self.launched), 1, "not again within READ_AUTO_EVERY_S")
        self.d._RD_AUTO.update(at=0.0)
        self.get(headers={"Host": "evil.example"})
        self.assertEqual(len(self.launched), 1, "a request by another name starts nothing")
        self.assertEqual(build_counts(self.td / "context.db", self.d.READ_COUNTS_FILE).returncode, 0)
        old = time.time() - self.d.READ_COUNTS_MAX_AGE_S - 60
        os.utime(str(self.d.READ_COUNTS_FILE), (old, old))
        self.forget()
        st, h = self.get()
        self.assertEqual(len(self.launched), 2, "older than 12 hours: read again")
        self.assertIn("older than that, being read again now", h)

    def test_refresh_counts_is_local_json_and_one_at_a_time(self):
        self.files(counts=False)
        c = self.d.app.test_client()
        self.assertEqual(c.post("/api/read/counts", data="{}").status_code, 403, "not JSON")
        self.assertEqual(c.post("/api/read/counts", json={}, headers={"Origin": "http://elsewhere.example"}).status_code,
                         403)
        self.assertEqual(c.post("/api/read/counts", json={}, environ_base={"REMOTE_ADDR": "10.0.0.5"}).status_code, 403)
        self.assertEqual(c.post("/api/read/counts", json={}, headers={"Host": "evil.example"}).status_code, 403)
        self.assertEqual(self.launched, [])
        r = c.post("/api/read/counts", json={"cmd": "rm -rf"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["job"], "job-1")
        self.assertNotIn("rm -rf", json.dumps(self.launched), "nothing of the body is read")
        job = self.d.Job(id="job-run", kind="repair", doc="desk_counts", cmd=[], mode="desk_counts")
        with self.d.JOBS_LOCK:
            self.d.JOBS[job.id] = job
        try:
            self.assertEqual(c.post("/api/read/counts", json={}).get_json()["job"], "job-run")
            self.assertEqual(len(self.launched), 1, "the job going is the answer")
        finally:
            with self.d.JOBS_LOCK:
                self.d.JOBS.pop(job.id, None)

    def test_the_library_from_the_snapshot_shows_the_same(self):
        self.files()
        copy = self.td / "copy.db"
        shutil.copy2(str(self.td / "context.db"), str(copy))
        st, old = self.get("/library?db=" + str(copy))
        self.assertEqual(st, 200)
        self.assertNotIn('id="rdcounts"', old, "another database: counted as before")
        st, new = self.get("/library?db=" + self.d.DESK_DB)
        self.assertEqual(st, 200)
        main = lambda x: x[x.index("<main>"):x.index("</main>")]
        m = main(new)
        self.assertIn("The counts are of <b>", m)
        cut = m[:m.index('<p id="rdcounts"')] + m[m.index("</script>", m.index('<p id="rdcounts"')) + 9:]
        self.assertEqual(cut, main(old))
        self.assertIn("EN 4/6", cut)
        self.assertEqual(new[:new.index("<main>")], old[:old.index("<main>")], "the header and its totals")
        self.assertEqual(self.launched, [])
        self.d.READ_COUNTS_FILE.unlink()
        self.forget()
        st, h = self.get("/library?db=" + self.d.DESK_DB)
        self.assertEqual(st, 200)
        self.assertIn("The counts are not built yet", h)
        self.assertIn("The texts are listed here once they are counted (above).", h)
        self.assertNotIn('class="card-wrap"', h, "no card with counts not read")
        self.assertIn("<span class=\"sub\">0 readable texts", h)
        self.assertEqual(len(self.launched), 1)

    def test_the_status_rows_carry_the_ways_to_read(self):
        self.files()
        rows = [{"doc": SCAN, "n": 1}, {"doc": WIT}, {"doc": GONE}, {"n": 2}]
        out = self.d._rd_status(rows, self.d.DESK_DB)
        self.assertEqual(out[0]["read"]["site"], "https://srangam.nartiang.org/corpus/scan_a")
        self.assertIn("by the mirror's rule, sent by its run of 2026-12-12 09:30:00Z", out[0]["read"]["site_title"])
        self.assertNotIn("site_next", out[0]["read"])
        self.assertEqual(out[1]["read"]["edition"], True)
        self.assertEqual(out[1]["read"]["published"], [{"title": "The <i>edition</i>",
                                                        "url": "https://srangam.nartiang.org/scholarly/witness-ed.html"}])
        self.assertEqual(out[2]["read"], {"published": [{"title": "x\"><script>alert(3)</script>",
                                                          "url": "https://srangam.nartiang.org/scholarly/evil.html"}]})
        self.assertIs(out[3], rows[3], "a row with nothing to add is left as it was")
        self.assertNotIn("read", rows[0], "the rows given are not changed")
        self.assertEqual(self.d._rd_status([{"doc": "x"}], str(self.td / "none.db")), [{"doc": "x"}])

    def test_a_poll_reads_no_file_when_none_changed(self):
        self.files()
        d = self.d
        rows = [{"doc": SCAN}, {"doc": WIT}]
        first = d._rd_status(rows, d.DESK_DB)
        import builtins
        import corpus_sync
        real = (builtins.open, io.open, corpus_sync.live_docs, os.listdir, os.scandir, sqlite3.connect)

        def no(*a, **k):
            raise AssertionError("file work on a poll that found nothing changed: %r" % (a[:1],))
        builtins.open = io.open = corpus_sync.live_docs = os.listdir = os.scandir = sqlite3.connect = no
        try:
            self.assertEqual(d._rd_status(rows, d.DESK_DB), first)
        finally:
            builtins.open, io.open, corpus_sync.live_docs, os.listdir, os.scandir, sqlite3.connect = real
        x = json.loads(d.READ_EDITIONS_FILE.read_text(encoding="utf-8"))
        x["editions"][0]["enabled"] = False
        d.READ_EDITIONS_FILE.write_text(json.dumps(x) + " ", encoding="utf-8")
        self.assertEqual(d._rd_status(rows, d.DESK_DB)[1]["read"]["published"][0]["title"], "The <i>edition</i>",
                         "read again: still on the site's index")
        (d.READ_EXPORTS_DIR / "scan_a_w_gretil_1-3_scholar.html").unlink()
        self.assertNotIn("edition", d._rd_status(rows, d.DESK_DB)[1]["read"], "the folder listed again")

    def test_the_text_s_own_edition_only(self):
        self.files()
        self.d.ROOT, root = self.td, self.d.ROOT
        try:
            (self.td / "exports").exists() or (self.td / "exports").mkdir()
            c = self.d.app.test_client()
            self.assertEqual(c.get("/desk/scan_a/edition").status_code, 404, "not its witness's")
            r = c.get("/desk/scan_a__w_gretil/edition")
            self.assertEqual(r.status_code, 200)
            self.assertIn("the witness's edition", r.get_data(as_text=True))
            r.close()
        finally:
            self.d.ROOT = root

    def test_the_witness_first_and_batches_rows_link_to_the_readers(self):
        self.files()
        d = self.d
        d.WITNESS_FIRST_FILE = self.td / "witness_decisions.json"
        d.WITNESS_FIRST_FILE.write_text(json.dumps({"as_of": "2026-12-11T19:00:00", "rule": {}, "texts": [
            {"doc": SCAN, "witness": WIT, "key": "adopt"}, {"doc": EVIL, "witness": EVIL + "__w_gretil", "key": "scan"},
            {"doc": "lonely", "key": "none"}, {"doc": "nowhere_scan", "witness": WIT, "key": "none"}]}),
            encoding="utf-8")
        st, h = self.get("/witness-first")
        self.assertEqual(st, 200)
        self.assertIn('<a href="/reader/scan_a" target="_blank">Read the scan</a> &middot; <a href="/reader/'
                      'scan_a__w_gretil" target="_blank">Read the witness</a>', h)
        self.assertIn("Read the witness: &lt;b&gt;evil&lt;/b&gt;&quot;x__w_gretil <span class=\"muted\">(not in the "
                      "database)</span>", h)
        self.assertIn('href="/reader/%3Cb%3Eevil%3C%2Fb%3E%22x"', h, "the evil scan is in the database")
        self.assertNotIn("<b>evil</b>", h)
        self.assertIn('Read the scan: lonely <span class="muted">(not in the database)</span></div>', h,
                      "no witness, and not in the database")
        self.assertIn('Read the scan: nowhere_scan <span class="muted">(not in the database)</span> &middot; <a '
                      'href="/reader/scan_a__w_gretil" target="_blank">Read the witness</a>', h)
        st, h = self.get("/batches")
        self.assertEqual(st, 200)
        self.assertIn('<a href="/reader/scan_a__w_gretil" target="_blank">Read the witness</a> &middot; '
                      '<a href="/reader/scan_a" target="_blank">Read its scan</a>', h)

    def test_the_nav_and_the_desk_header(self):
        src = STATIC.decode("utf-8")
        nav = src[src.index("NAV_MENUS_2026_10_18"):src.index("</nav>")]
        texts = nav[nav.index("&#128218; Texts</summary>"):nav.index("&#9889; Translate</summary>")]
        first = re.findall(r'<a [^>]*href="([^"]+)"', texts)
        self.assertEqual(first[0], "/read", "the first item under Texts")
        self.assertIn("Read the texts", texts)
        self.assertTrue(texts.isascii())
        st, h = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn('href="/read"', h)
        self.assertIn('<a href="/read">Read the texts</a>', self.get("/desk")[1])

    def test_the_home_rows_have_the_links(self):
        src = STATIC.decode("utf-8")
        self.assertIn("'</div>' + readLinksHtml(r) + ocrLine + compLine + docStateHtml(r) +", src)
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        i, j = src.index("function esc(s) {"), src.index("function fmtSize(b)")
        k = src.index("var HELD_LABEL")
        fn = src[i:j] + src[k:src.index("function renderPipeline(rows)", k)]
        cases = [{"doc": "plain"},
                 {"doc": "s", "scholar": {"verses": 117}, "read": {"edition": True, "site":
                  "https://srangam.nartiang.org/corpus/s", "published": [
                      {"title": 'The "best" <i>one</i>', "url": "https://srangam.nartiang.org/scholarly/one.html"},
                      {"title": "bad", "url": "javascript:alert(1)"}]}},
                 {"doc": 'q"<b>x', "read": {"site": "http://evil.example/corpus/q"}},
                 {"doc": "n", "read": {"site": "https://srangam.nartiang.org/corpus/n", "site_next": True,
                                       "site_title": "By the mirror's rule (sent at its next run) <x>"}},
                 {"read": {"edition": True}}]
        js = fn + ";console.log(JSON.stringify(%s.map(readLinksHtml).concat([docStateHtml({doc: 'plain'})])));" % (
            json.dumps(cases))
        r = subprocess.run([node, "-e", js], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIn('href="/reader/plain"', out[0])
        self.assertIn(">&#128214; Read</a>", out[0])
        self.assertIn('href="/desk/plain" target="_blank" title="No edition made yet', out[0])
        self.assertIn(">Edition: not made</a>", out[0])
        self.assertNotIn("Scholarly", out[0])
        self.assertIn('href="/scholar/s"', out[1])
        self.assertIn('href="/desk/s/edition"', out[1])
        self.assertIn('href="https://srangam.nartiang.org/scholarly/one.html"', out[1])
        self.assertIn("The &quot;best&quot; &lt;i&gt;one&lt;/i&gt;", out[1])
        self.assertIn('href="https://srangam.nartiang.org/corpus/s"', out[1])
        self.assertNotIn("javascript:", out[1])
        self.assertNotIn("evil.example", out[2])
        self.assertIn('href="/reader/q%22%3Cb%3Ex"', out[2])
        self.assertNotIn("<b>", out[2])
        self.assertIn(">Site: next run</a>", out[3])
        self.assertIn('title="By the mirror&#39;s rule (sent at its next run) &lt;x&gt;"', out[3])
        self.assertEqual(out[4], "")
        self.assertEqual(out[5], "", "docStateHtml as it was")

    def test_the_scripts_let_the_counts_through(self):
        m = (SCRIPTS / "maintenance_runner.ps1").read_bytes()
        r = (SCRIPTS / "restart_dashboard.ps1").read_bytes()
        for b in (m, r):
            self.assertTrue(b.isascii(), "PowerShell 5.1 reads them in the system codepage")
            self.assertEqual(b.count(b"\r\n"), b.count(b"\n"), "CRLF kept")
        m, r = m.decode("ascii"), r.decode("ascii")
        both = 'Where-Object { $_.kind -ne "ocr" } | Where-Object { [string]$_.doc -ne "desk_counts" })'
        self.assertIn("    $w = @(@($now.running) | " + both, m, "Test-Writer")
        self.assertIn("    $writers = @(@($r.running) | " + both + "\r\n    if ($writers.Count -gt 0) { Log \"SKIP: "
                      "dashboard busy", m, "Guard 1")
        self.assertIn("OCR job(s) only", m)
        g = r[r.index("function Get-Busy {"):r.index("function Show-Busy")]
        self.assertIn('return @(@($r.running) | Where-Object { [string]$_.doc -ne "desk_counts" }).Count', g)
        self.assertNotIn("return [int]$r.count", g)
        self.assertIn("if ($busy -gt 0 -and -not $Force) {", r, "every other job still refuses a restart")

    def test_ascii_and_the_marker(self):
        src = DASH.decode("utf-8").replace("\r\n", "\n")
        a = src.index("# DESK_READ_2026_12_12 ---")
        b = src.index("# Write the static HTML to disk only if it doesn't already exist", a)
        self.assertTrue(src[a:b].isascii())
        self.assertTrue(all(ln.isascii() for ln in src.splitlines() if MARK in ln))
        self.assertTrue(all(ln.isascii() for ln in STATIC.decode("utf-8").splitlines() if MARK in ln))
        self.assertTrue(Path(__file__).read_bytes().isascii())
        self.assertTrue(COUNTS.read_bytes().isascii())
        post = src[src.index("def api_read_counts"):src.index("\n\n\n", src.index("def api_read_counts"))]
        self.assertNotIn("get_json", post, "nothing of the body is read")


class ThePatcher(unittest.TestCase):
    FILES = ("scripts/dashboard.py", "scripts/dashboard_static.html", "tests/test_desk_genealogy_2026_12_12.py",
             ".gitignore", "scripts/maintenance_runner.ps1", "scripts/restart_dashboard.ps1")

    @unittest.skipUnless(APPLIED, "not applied here")
    def test_it_applies_once_to_what_it_found(self):
        baks = {f: sorted((REPO / f).parent.glob(Path(f).name + ".bak_deskread_*")) for f in self.FILES}
        if not all(baks.values()):
            self.skipTest("no .bak_deskread_ copies here")
        pat = [sys.executable, str(SCRIPTS / "patch_desk_read_2026_12_12.py")]
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "scripts").mkdir()
            (t / "tests").mkdir()
            for f in self.FILES:
                shutil.copy2(baks[f][0], t / f)
            r = subprocess.run(pat + ["--check"], cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("does not carry DESK_READ_2026_12_12 (apply it first)", r.stdout, "desk_counts.py first")
            shutil.copy2(str(COUNTS), str(t / "scripts" / "desk_counts.py"))
            r = subprocess.run(pat + ["--check"], cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CHECK OK: 6 file(s) to write. Nothing written.", r.stdout)
            r = subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for f in self.FILES:   # a later patch of the file keeps this one's result in its backup
                later = [b for b in (REPO / f).parent.glob(Path(f).name + ".bak_*")
                         if ".bak_deskread_" not in b.name and MARK.encode() in b.read_bytes()]
                want = min(later, key=lambda b: b.stat().st_mtime) if later else REPO / f
                self.assertEqual((t / f).read_bytes(), want.read_bytes(), f)
            self.assertIn("Nothing to do", subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env).stdout)
            for f in self.FILES:
                shutil.copy2(baks[f][0], t / f)
            g = t / "scripts" / "dashboard.py"
            g.write_bytes(g.read_bytes().replace(b"DESK_GENEALOGY_2026_12_12", b"DESK_GENEALOGY_X"))
            r = subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("does not carry DESK_GENEALOGY_2026_12_12", r.stdout)
            self.assertNotIn(MARK.encode(), (t / "scripts" / "dashboard_static.html").read_bytes(), "all or nothing")


if __name__ == "__main__":
    unittest.main()
