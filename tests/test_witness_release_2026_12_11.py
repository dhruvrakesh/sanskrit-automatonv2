# -*- coding: ascii -*-
"""WITNESS_RELEASE_2026_12_11: scripts/corpus_sync.py sends an e-text witness (<scan>__w_<site>) to the site once the
register says it was released, its licence is known and lets the site show it, it is on no never-show list, and the
site can show its credit (C32: corpus_manifest's "_features": {"doc_credit": true}); it carries its credit in its docs
row, with its data entry (its editions entry, else its GRETIL file's header); its scan is never withdrawn by the sync,
the plan prints the command for the owner's confirmed "adopt" alone (data/witness_confirmed.jsonl). No PostgreSQL, no
network: the C4 functions are emulated by test_corpus_sync_2026_10_08.FakeServer. Temp files only (the database, the
register, witnesses.jsonl, editions.json, edition_rights.json, witness_confirmed.jsonl, the e-text files), never data/,
configs/ or sources/."""
import json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(REPO))
import corpus_sync as cs  # noqa: E402
from tests.test_corpus_sync_2026_10_08 import FakeServer, FakeSink, make_fixture  # noqa: E402

MARK = "WITNESS_RELEASE_2026_12_11"
APPLIED = MARK.encode() in (SCRIPTS / "corpus_sync.py").read_bytes()
PAT = SCRIPTS / "patch_witness_release_2026_12_11.py"
ENVS = ("SA_SOURCE_VERDICTS", "SA_WITNESSES", "SA_EDITIONS", "SA_WITNESS_CONFIRMED", "SA_EDITION_RIGHTS",
        "SA_SOURCES_DIR", "SA_RAW_WITNESS")
GRETIL_URL = "https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_scan.htm"
WITHDRAW = ('python scripts\\repair_text.py --doc Scan --withdraw "its e-text witness Scan__w_gretil was adopted '
            '(confirmed 2026-12-11)"')
# WITNESS_LICENCE_2026_12_12: GRETIL's TEI files state their licence, and corpus_sync.py reads it from them (never
# assumes it): the fixtures state it as GRETIL's html transformations do (tests/test_witness_licence_2026_12_12.py)
CC_LINE = ("<p><a href=\"https://creativecommons.org/licenses/by-nc-sa/4.0/\">Distributed under a Creative Commons "
           "Attribution-NonCommercial-ShareAlike 4.0 International License.</a></p>")
HEADER = ("<html><head><title>T</title><style>p {x: y}</style></head><body><h1>%s</h1><h2>Header</h2>%s"
          "<p><b>Publisher:</b> GRETIL</p><h4>Licence:</h4>" + CC_LINE +
          "<h2>Text</h2><p>vrddhir ad aic</p></body></html>")
# e-text files: witness -> (scan folder or None for data/raw_witness's absolute path, file name, header fields)
SOURCES = {
    "Scan__w_gretil": ("Scan", "sa_scan.htm", "<p><b>Data entry:</b> A. Inputter</p><p><b>Source:</b> An edition, 1900.</p>"),
    "Only__w_gretil": ("Only", "sa_only.htm", "<p><b>Notes:</b> Input by B. Person, Kyoto</p>"),
    "Nohdr__w_gretil": ("Nohdr", "sa_nohdr.htm", None),
    "Kept__w_gretil": (None, "kept_elsewhere.htm", "<p><b>Data entry:</b> C. Keeper</p>"),
}
# code -> (scan, register statuses, witnesses.jsonl line or None, English)
TEXTS = {
    "Scan__w_gretil": ("Scan", ["witness", "released"], {"site": "gretil", "url": GRETIL_URL, "file": "sa_scan.htm"}, True),
    "Only__w_gretil": ("Only", ["witness", "released"], {"site": "gretil", "url": "", "file": "sa_only.htm"}, True),
    "Star__w_etext": ("Star", ["witness", "released"], {"site": "etext", "url": ""}, True),
    "Odd__w_sdoc": ("Odd", ["witness", "released"], {"site": "sdoc", "url": "https://sanskritdocuments.org/odd.html"}, True),
    "MBh01__w_gretil": ("MBh01", ["witness", "released"], {"site": "gretil", "file": "mbh1-18u.htm"}, True),
    "Local__w_gretil": ("Local", ["witness"], {"site": "gretil"}, False),
    "Gone__w_gretil": ("Gone", ["witness", "released", "withdrawn"], {"site": "gretil"}, True),
    "Nd__w_x": ("Nd", ["released"], {"site": "x"}, True),
    "Banned__w_gretil": ("Banned", ["witness", "released"], {"site": "gretil"}, True),
    "Bare__w_gretil": ("Bare", ["witness", "released"], None, True),
    "Kept__w_gretil": ("Kept", ["witness", "released", "in_repair"], {"site": "gretil"}, True),
    "Nohdr__w_gretil": ("Nohdr", ["witness", "released"], {"site": "gretil", "file": "sa_nohdr.htm"}, True),
    "Bc_law_tribes__w_gretil": ("Bc_law_tribes", ["witness", "released"], {"site": "gretil"}, True),
}
EDITIONS = {"editions": [
    {"slug": "star", "enabled": False, "doc": "Star__w_etext", "source": {
        "name": "Star, GRETIL (Goettingen Register of Electronic Texts in Indian Languages, SUB Goettingen)",
        "url": "https://gretil.sub.uni-goettingen.de/", "credit": "input by A. Person", "licence": "CC BY-NC-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/"}},
    {"slug": "nd", "enabled": True, "doc": "Nd__w_x", "source": {"name": "Nd", "licence": "CC BY-NC-ND 4.0"}}]}
CONFIRMED = [{"doc": "Scan", "witness": "Scan__w_gretil", "key": "adopt", "at": "2026-12-11T15:00:00"},
             {"doc": "Star", "witness": "Star__w_etext", "key": "adopt", "at": "2026-12-11T15:01:00"},
             {"doc": "Star", "witness": "Star__w_etext", "key": None, "at": "2026-12-11T15:02:00"}]   # undone
RIGHTS = {"texts": {"Banned__w_gretil": {"never_show": True, "why": "the owner's list"}}}


class C32Server(FakeServer):
    """The mirror once C32 is pasted: its manifest says it keeps a text's credit."""
    features = {"doc_credit": True}

    def manifest(self, tables):
        m = super().manifest(tables)
        if self.features:
            m["_features"] = dict(self.features)
        return m


def add_text(con, code, category, english=True, pages=2):
    con.execute("INSERT INTO docs(code, category) VALUES (?, ?)", (code, category))
    did = con.execute("SELECT id FROM docs WHERE code=?", (code,)).fetchone()[0]
    for page in range(1, pages + 1):
        for idx in (1, 2):
            con.execute("INSERT INTO passages(doc_id, page_no, idx, text, translation, iast, verse_ref, text_type) "
                        "VALUES (?,?,?,?,?,?,?,?)", (did, page, idx, "\u0936\u094d\u0932\u094b\u0915 %d" % idx,
                                                     ("%s %d.%d" % (code, page, idx)) if english else None,
                                                     "sloka %d" % idx, "%d.%d" % (page, idx), "mula"))


@unittest.skipUnless(APPLIED, "corpus_sync.py does not carry WITNESS_RELEASE_2026_12_11 yet")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.db = str(t / "context.db")
        make_fixture(self.db)
        con = sqlite3.connect(self.db)
        add_text(con, "Scan", "smriti")
        add_text(con, "Star", "jyotisha")
        for code, (scan, _st, _line, en) in TEXTS.items():
            add_text(con, code, "smriti", en)
        con.commit()
        con.close()
        regs, lines = [], []
        for code, (scan, sts, line, _en) in TEXTS.items():
            regs += [{"doc": code, "status": s, "of": scan} for s in sts]
            if line is not None:
                lines.append(dict({"doc": scan, "witness": code}, **line))
                lines.append({"doc": scan, "witness": code, "ingested": 4})   # an ingest line names no site
        files = {"SA_SOURCE_VERDICTS": ("v.jsonl", "".join(json.dumps(r) + "\n" for r in regs)),
                 "SA_WITNESSES": ("w.jsonl", "".join(json.dumps(r) + "\n" for r in lines)),
                 "SA_EDITIONS": ("editions.json", json.dumps(EDITIONS)),
                 "SA_WITNESS_CONFIRMED": ("confirmed.jsonl", "".join(json.dumps(r) + "\n" for r in CONFIRMED)),
                 "SA_EDITION_RIGHTS": ("rights.json", json.dumps(RIGHTS))}
        self.old = {k: os.environ.get(k) for k in ENVS}
        for k, (name, body) in files.items():
            (t / name).write_text(body, encoding="utf-8")
            os.environ[k] = str(t / name)
        for k in ("SA_SOURCES_DIR", "SA_RAW_WITNESS"):
            (t / k).mkdir()
            os.environ[k] = str(t / k)
        for code, (folder, name, head) in SOURCES.items():
            body = (HEADER % (code, head) if head is not None
                    else "<html><body><p>no header here</p>%s</body></html>" % CC_LINE)   # its licence, no header
            if folder:
                (t / "SA_SOURCES_DIR" / folder).mkdir()
                (t / "SA_SOURCES_DIR" / folder / name).write_text(body, encoding="utf-8")
            else:
                (t / "elsewhere").mkdir()
                (t / "elsewhere" / name).write_text(body, encoding="utf-8")
                (t / "SA_RAW_WITNESS" / code).mkdir()
                (t / "SA_RAW_WITNESS" / code / "witness.json").write_text(json.dumps({"file": str(t / "elsewhere" / name)}))
        self.cons = []

    def tearDown(self):
        for c in self.cons:
            try:
                c.close()
            except Exception:
                pass
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def ro(self):
        con = cs.open_ro(self.db)
        self.cons.append(con)
        return con

    def sync(self, server, apply=True, only=None):
        con = self.ro()
        run = cs.Run(con, FakeSink(server), apply, progress=lambda m: None)
        return run.execute(list(cs.TABLES), cs.live_docs(con), only)

    def lines(self, s, code):
        return [w for w in s["witnesses"] if w.startswith(code + ":")]


class TheRule(Base):
    def test_what_is_live(self):
        live = {d[1] for d in cs.live_docs(self.ro())}
        for code in ("markandeya_purana", "AphorismsOfSandilya", "Scan", "Scan__w_gretil", "Only__w_gretil",
                     "Star__w_etext", "Kept__w_gretil"):
            self.assertIn(code, live)
        for code in ("Odd__w_sdoc", "MBh01__w_gretil", "Local__w_gretil", "Gone__w_gretil", "Nd__w_x",
                     "Banned__w_gretil", "Nohdr__w_gretil", "Bc_law_tribes__w_gretil"):
            self.assertNotIn(code, live)

    def test_why_not(self):
        p = cs.witness_plan(list(TEXTS))
        self.assertIn("licence is not known", p["Odd__w_sdoc"]["why"])
        self.assertIn("never on the site: the Mahabharata e-text", p["MBh01__w_gretil"]["why"])
        self.assertIn("never on the site: the owner's list", p["Banned__w_gretil"]["why"])
        self.assertIn("(CC BY-NC-ND 4.0) does not let the site show it", p["Nd__w_x"]["why"])
        self.assertIn("local only: the register says witness", p["Local__w_gretil"]["why"])
        self.assertIn("local only: the register says withdrawn", p["Gone__w_gretil"]["why"])
        self.assertTrue(p["Kept__w_gretil"]["send"], "in repair after its release: released, as any text")
        self.assertEqual(p["Nohdr__w_gretil"]["why"], "credit incomplete: add its data-entry line to "
                                                      "configs\\editions.json (enabled:false)", "no data entry")
        self.assertIn("no e-text file of it was found to read its licence from", p["Bare__w_gretil"]["why"],
                      "no file at all: GRETIL's licence is not assumed (WITNESS_LICENCE_2026_12_12)")
        self.assertIn("B. C. Law", p["Bc_law_tribes__w_gretil"]["why"])
        for code in ("bc_law", "b_c_law", "bclaw", "B. C. Law", "x__bclaw__w_gretil"):
            self.assertIn("B. C. Law", cs.never_shown(code, {}), code)
        for code in ("abc_law", "bc_lawyer", "law_bc"):
            self.assertEqual(cs.never_shown(code, {}), "", code)

    def test_the_credit(self):
        p = cs.witness_plan(list(TEXTS))
        c = p["Scan__w_gretil"]["credit"]
        self.assertEqual((c["licence"], c["licence_url"], c["url"], c["of"], c["label"], c["kind"]),
                         ("CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/", GRETIL_URL, "Scan",
                          "GRETIL e-text", "etext-witness"))
        self.assertTrue(c["source"].startswith("GRETIL (G\u00f6ttingen Register"))
        self.assertTrue(c["source"].endswith("file sa_scan.htm"))
        self.assertEqual((c["credit"], c["note"]), ("Data entry: A. Inputter", "GRETIL's source: An edition, 1900."))
        self.assertEqual(p["Only__w_gretil"]["credit"]["url"], cs.GRETIL_HOME, "no address of its own: GRETIL's")
        self.assertEqual(p["Only__w_gretil"]["credit"]["credit"], "Data entry: B. Person, Kyoto", "an Input by line")
        self.assertEqual(p["Kept__w_gretil"]["credit"]["credit"], "Data entry: C. Keeper", "witness.json's file")
        s = p["Star__w_etext"]["credit"]
        self.assertEqual((s["credit"], s["_basis"], s["label"]), ("input by A. Person", "configs/editions.json",
                                                                  "GRETIL e-text"))
        self.assertEqual(p["Bare__w_gretil"]["credit"], {}, "no line, no file: no licence is assumed")
        self.assertTrue(p["Bare__w_gretil"]["hold"])


def seed(test, server, code, rows_only=False):
    """The site holds a witness as the sync sent it before this rule: its row with no credit (and its passages)."""
    con = test.ro()
    doc = [d for d in cs.all_doc_rows(con) if d[1] == code]
    server.ingest("docs", list(cs.build_docs(con, doc, {}).rows.values()), "seed")
    if not rows_only:
        for t, g in cs.build_doc_groups(con, doc[0], {"passages", "translations"}, set()).items():
            if g.rows:
                server.ingest(t, list(g.rows.values()), "seed")


class BeforeC32(Base):
    def test_nothing_new_goes(self):
        server = C32Server()
        server.features = None
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertEqual(s["verified"]["groups_different"], 0)
        docs = set(server.t["docs"]["*"])
        self.assertIn("Scan", docs)
        self.assertFalse({c for c in docs if "__w_" in c}, "no witness before the site can show its credit")
        self.assertFalse({g for t in cs.PER_DOC_TABLES for g in server.t[t] if "__w_" in g})
        self.assertIn("paste docs/cloud/C32_WITNESS_CREDIT.sql", self.lines(s, "Scan__w_gretil")[0])


    def test_a_witness_the_site_has_is_kept_as_it_is(self):
        server = C32Server()
        server.features = None
        seed(self, server, "Scan__w_gretil")   # as markandeya_purana__w_gretil before this rule
        before = {k: dict(v) for k, v in server.t["passages"]["Scan__w_gretil"].items()}
        row_before = dict(server.t["docs"]["*"]["Scan__w_gretil"])
        con = sqlite3.connect(self.db)
        con.execute("UPDATE passages SET translation='changed' WHERE doc_id=(SELECT id FROM docs WHERE "
                    "code='Scan__w_gretil')")
        con.execute("DELETE FROM passages WHERE doc_id=(SELECT id FROM docs WHERE code='Scan__w_gretil') AND page_no=2")
        con.commit()
        con.close()
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertEqual(s["verified"]["groups_different"], 0)
        self.assertEqual(server.t["passages"]["Scan__w_gretil"], before, "nothing of it sent, nothing retired")
        self.assertEqual(server.t["docs"]["*"]["Scan__w_gretil"], row_before, "its row as the site has it")
        self.assertIn("keeps its copy as it is", self.lines(s, "Scan__w_gretil")[0])
        self.assertIn("Scan", server.t["passages"], "the rest goes as before")

    def test_a_witness_with_only_its_row_there_is_kept_too(self):
        server = C32Server()
        server.features = None
        seed(self, server, "Only__w_gretil", rows_only=True)
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertFalse(server.t["docs"]["*"]["Only__w_gretil"]["retired"], "not retired for want of C32")
        self.assertNotIn("Only__w_gretil", server.t["passages"])
        self.assertIn("keeps its copy as it is", self.lines(s, "Only__w_gretil")[0])


class AfterC32(Base):
    def test_the_witness_goes_with_its_credit(self):
        server = C32Server()
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertEqual(s["verified"]["groups_different"], 0)
        row = server.t["docs"]["*"]["Scan__w_gretil"]["row"]
        self.assertEqual(row["credit"]["licence"], "CC BY-NC-SA 4.0")
        self.assertNotIn("_basis", row["credit"])
        self.assertEqual(len(server.t["passages"]["Scan__w_gretil"]), 4)
        for code in ("Odd__w_sdoc", "MBh01__w_gretil", "Local__w_gretil", "Gone__w_gretil", "Nd__w_x", "Banned__w_gretil"):
            self.assertNotIn(code, server.t["docs"]["*"])
            self.assertNotIn(code, server.t["passages"])
        self.assertIn("sent with its credit (CC BY-NC-SA 4.0; GRETIL", self.lines(s, "Scan__w_gretil")[0])
        self.assertEqual(row["credit"]["credit"], "Data entry: A. Inputter")

    def test_any_other_row_is_as_before(self):
        server = C32Server()
        self.sync(server)
        con = self.ro()
        for code in ("markandeya_purana", "Scan"):
            did, category = con.execute("SELECT id, category FROM docs WHERE code=?", (code,)).fetchone()
            src = "mp.pdf" if code == "markandeya_purana" else None
            row = server.t["docs"]["*"][code]["row"]
            self.assertNotIn("credit", row)
            self.assertEqual(row["row_hash"], cs.row_hash("docs", [code, did, cs.load_titles().get(code) or None,
                                                                   category, src, None, None]))

    def test_the_scan_stays_and_the_command_is_printed(self):
        server = C32Server()
        s = self.sync(server)
        self.assertEqual(sum(1 for v in server.t["passages"]["Scan"].values() if not v["retired"]), 4)
        self.assertIn("Scan", server.t["docs"]["*"])
        joined = "\n".join(s["witnesses"])
        self.assertEqual(joined.count("--withdraw"), 1, joined)
        self.assertIn(WITHDRAW, joined)
        self.assertIn("the only copy", "\n".join(self.lines(s, "Only__w_gretil")))
        star = "\n".join(self.lines(s, "Star__w_etext"))   # confirmed, then undone: not confirmed
        self.assertIn("not confirmed: compare and confirm on /witness-first", star)
        self.assertNotIn("--withdraw", star)
        out = []
        cs.print_summary(s, out.append)
        self.assertIn("  WITNESS: " + self.lines(s, "Scan__w_gretil")[0], out)

    def test_a_second_run_sends_nothing(self):
        server = C32Server()
        self.sync(server)
        n = len(server.calls)
        s = self.sync(server)
        self.assertEqual(sum(x["upsert"] + x["retire"] for x in s["tables"].values()), 0)
        # the manifest, and the site's docs keys once (witnesses held for their licence or credit are looked for there)
        self.assertEqual([c for c in server.calls[n:] if c[0] != "manifest"], [("keys", "docs", "*")])

    def test_a_plan_sends_nothing(self):
        server = C32Server()
        s = self.sync(server, apply=False)
        self.assertEqual(server.t["docs"], {})
        self.assertIn("to send with its credit", self.lines(s, "Scan__w_gretil")[0])
        self.assertGreater(s["tables"]["passages"]["upsert"], 0)

    def test_a_witness_made_never_shown_comes_off(self):
        server = C32Server()
        self.sync(server)
        self.assertIn("Only__w_gretil", server.t["passages"])
        p = Path(os.environ["SA_EDITION_RIGHTS"])
        p.write_text(json.dumps({"texts": dict(RIGHTS["texts"], Only__w_gretil={"never_show": True, "why": "x"})}),
                     encoding="utf-8")
        cs._RIGHTS.clear()
        s = self.sync(server)
        self.assertTrue(all(v["retired"] for v in server.t["passages"]["Only__w_gretil"].values()))
        self.assertIn("a full run retires it on the site", "\n".join(self.lines(s, "Only__w_gretil")))


class HeldOnTheSite(Base):
    """A released witness the site has is never retired for its credit or its licence: it is kept as it is."""

    def test_its_credit_fails_later(self):
        server = C32Server()
        self.sync(server)
        before = {t: {k: dict(v) for k, v in server.t[t]["Scan__w_gretil"].items()} for t in ("passages",)}
        row_before = dict(server.t["docs"]["*"]["Scan__w_gretil"])
        self.assertIn("credit", row_before["row"])
        (Path(os.environ["SA_SOURCES_DIR"]) / "Scan" / "sa_scan.htm").write_text(
            HEADER % ("Scan__w_gretil", ""), encoding="utf-8")   # its data entry is gone (its licence stays)
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertEqual(s["verified"]["groups_different"], 0)
        self.assertEqual(server.t["passages"]["Scan__w_gretil"], before["passages"], "nothing sent, nothing retired")
        self.assertEqual(server.t["docs"]["*"]["Scan__w_gretil"], row_before, "its row, credit and all, as it was")
        self.assertIn("Scan__w_gretil kept as it is on the site: credit incomplete: add its data-entry line to "
                      "configs\\editions.json (enabled:false)", s["held"])
        out = []
        cs.print_summary(s, out.append)
        self.assertTrue(any(x.startswith("  HELD: Scan__w_gretil kept as it is on the site: credit incomplete")
                            for x in out), out)

    def test_its_licence_fails(self):
        server = C32Server()
        seed(self, server, "Nd__w_x")   # on the site (CC BY-NC-ND 4.0 in its entry now)
        before = {k: dict(v) for k, v in server.t["passages"]["Nd__w_x"].items()}
        s = self.sync(server)
        self.assertEqual(s["verified"]["groups_different"], 0)
        self.assertEqual(server.t["passages"]["Nd__w_x"], before)
        self.assertFalse(server.t["docs"]["*"]["Nd__w_x"]["retired"])
        self.assertTrue(any(h.startswith("Nd__w_x kept as it is on the site: its licence (CC BY-NC-ND 4.0)")
                            for h in s["held"]), s["held"])

    def test_only_its_row_there(self):
        server = C32Server()
        seed(self, server, "Nohdr__w_gretil", rows_only=True)
        s = self.sync(server)
        self.assertFalse(server.t["docs"]["*"]["Nohdr__w_gretil"]["retired"])
        self.assertNotIn("Nohdr__w_gretil", server.t["passages"])
        self.assertTrue(any(h.startswith("Nohdr__w_gretil kept as it is on the site") for h in s["held"]))

    def test_one_not_on_the_site_stays_unsent(self):
        server = C32Server()
        s = self.sync(server)
        for code in ("Odd__w_sdoc", "Nd__w_x", "Nohdr__w_gretil", "Bare__w_gretil"):
            self.assertNotIn(code, server.t["docs"]["*"])
            self.assertNotIn(code, server.t["passages"])
            self.assertFalse([h for h in s["held"] if h.startswith(code)])
            self.assertTrue([w for w in s["witnesses"] if w.startswith(code + ": not sent")], code)

    def test_a_never_shown_one_still_comes_off(self):
        server = C32Server()
        seed(self, server, "MBh01__w_gretil")
        s = self.sync(server)
        self.assertTrue(all(v["retired"] for v in server.t["passages"]["MBh01__w_gretil"].values()))
        self.assertFalse([h for h in s["held"] if h.startswith("MBh01__w_gretil")])


@unittest.skipUnless(APPLIED, "corpus_sync.py does not carry WITNESS_RELEASE_2026_12_11 yet")
class TheHeader(unittest.TestCase):
    def test_read_strictly(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "a.htm").write_bytes((HEADER % ("A", "<p><b>Data entry:</b> J\u00fcrgen Neu\u00df</p>")).encode("cp1252"))
            self.assertEqual(cs.etext_header(t / "a.htm")["data_entry"], "J\u00fcrgen Neu\u00df", "cp1252, read as such")
            (t / "b.htm").write_bytes((HEADER % ("B", "<p><b>Data entry:</b> J\u00fcrgen</p>")).encode("utf-8"))
            self.assertEqual(cs.etext_header(t / "b.htm")["data_entry"], "J\u00fcrgen")
            (t / "c.htm").write_bytes((HEADER % ("C", "<p><b>Data entry:</b> X")).encode("ascii") + b"\x81\xc3</p>")
            self.assertEqual(cs.etext_header(t / "c.htm"), {}, "neither reads it: no credit from it")
            self.assertNotIn("\ufffd", repr(cs.etext_header(t / "a.htm")))


class TheFiles(unittest.TestCase):
    def test_ascii_and_marks(self):
        for p in (SCRIPTS / "corpus_sync.py", Path(__file__)) + ((PAT,) if PAT.exists() else ()):
            b = p.read_bytes()
            self.assertTrue(b.isascii(), p.name)
            if p.name != "corpus_sync.py" or APPLIED:
                self.assertIn(MARK.encode(), b, p.name)


@unittest.skipUnless(PAT.exists(), "patch_witness_release_2026_12_11.py is not here")
class ThePatcher(unittest.TestCase):
    def test_it_applies_once_to_what_it_found(self):
        files = ("scripts/corpus_sync.py", "tests/test_scholar_mirror_2026_10_18.py", "tests/test_etext_witness_2026_10_11.py")
        baks, want = {}, {}
        for rel in files:
            f = REPO / rel
            b = sorted(f.parent.glob(f.name + ".bak_witnessrelease_*"))
            if not b:
                self.skipTest("no .bak_witnessrelease_ copy beside %s to replay the patch on" % rel)
            baks[rel] = b[0]
            later = [x for x in f.parent.glob(f.name + ".bak_*") if ".bak_witnessrelease_" not in x.name
                     and MARK.encode() in x.read_bytes()]
            want[rel] = (min(later, key=lambda x: x.stat().st_mtime) if later else f).read_bytes()
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            for rel in files:
                (t / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(baks[rel], t / rel)
            run = lambda *a: subprocess.run([sys.executable, str(PAT)] + list(a), cwd=td, capture_output=True, text=True)
            r = run("--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CHECK OK: 3 file(s)", r.stdout)
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel in files:
                self.assertEqual((t / rel).read_bytes(), want[rel], rel)
            self.assertEqual(len(list((t / "scripts").glob("corpus_sync.py.bak_witnessrelease_*"))), 1)
            self.assertIn("Nothing to do", run().stdout)
            for rel in files:
                shutil.copy2(baks[rel], t / rel)
            p = t / "scripts" / "corpus_sync.py"
            p.write_bytes(p.read_bytes().replace(b"        if code in witness or code in withdrawn:",
                                                 b"        if code in withdrawn or code in witness:"))
            r = run()
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("REFUSE", r.stdout)
            self.assertNotIn(MARK.encode(), p.read_bytes(), "all or nothing")
            for rel in files[1:]:
                self.assertNotIn(MARK.encode(), (t / rel).read_bytes(), "all or nothing")


if __name__ == "__main__":
    unittest.main()
