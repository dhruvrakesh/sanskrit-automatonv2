# -*- coding: ascii -*-
"""WITNESS_LICENCE_2026_12_12: scripts/corpus_sync.py reads a witness's licence from its own e-text file, never assumes
it for its site. GRETIL's TEI files state CC BY-NC-SA 4.0 (the "Licence:" field of the html transformation's header,
<licence> in the XML's <availability>); its legacy files (*_u.htm: the Satapatha's sb_01_u.htm to sb_14_u.htm) say "THIS
GRETIL TEXT FILE IS FOR REFERENCE PURPOSES ONLY! COPYRIGHT AND TERMS OF USAGE AS FOR SOURCE FILE." and state none. A
TEI CC file is sent; a reference-only file, or one with no statement, is not (a witness not on the site stays unsent,
one already there is kept as it is with a HELD: line); an owner's entry in configs/editions.json is honoured. No
PostgreSQL, no network: test_corpus_sync_2026_10_08.FakeServer; temp files only, never data/, configs/ or sources/."""
import json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(REPO))
import corpus_sync as cs  # noqa: E402
from tests.test_corpus_sync_2026_10_08 import FakeSink, make_fixture  # noqa: E402
from tests.test_witness_release_2026_12_11 import C32Server, add_text  # noqa: E402

MARK = "WITNESS_LICENCE_2026_12_12"
APPLIED = MARK.encode() in (SCRIPTS / "corpus_sync.py").read_bytes()
PAT = SCRIPTS / "patch_witness_licence_2026_12_12.py"
ENVS = ("SA_SOURCE_VERDICTS", "SA_WITNESSES", "SA_EDITIONS", "SA_WITNESS_CONFIRMED", "SA_EDITION_RIGHTS",
        "SA_SOURCES_DIR", "SA_RAW_WITNESS")
NOTICE = "THIS GRETIL TEXT FILE IS FOR REFERENCE PURPOSES ONLY! COPYRIGHT AND TERMS OF USAGE AS FOR SOURCE FILE."
CC = "Distributed under a Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License."
TEI = ("<html><head><title>T (GRETIL)</title></head><body><h1>T</h1><h2>Header</h2>"
       "<p class=\"noindent\"><b>Data entry: </b>%s</p><p class=\"noindent\"><b>Publisher: </b>GRETIL</p>"
       "<h4>Licence:</h4><p>This e-text was provided to GRETIL in good faith that no copyright rights have been "
       "infringed.</p><p><a href=\"https://creativecommons.org/licenses/%s/4.0/\">%s</a></p>"
       "<p class=\"noindent\"><b>Interpretive markup: </b>none</p><h2>Text</h2><p>vrddhir ad aic</p></body></html>")
LEGACY = ("<html><head><title>Satapatha-Brahmana 14</title></head><body>SATAPATHA-BRAHMANA 14<BR><BR>Data input by "
          "H.S. Ananthanarayana and W. P. Lehman.<BR><hr><br>THIS <a href=\"http://gretil.sub.uni-goettingen.de/"
          "gretil.htm\" target=\"_blank\">GRETIL</a> TEXT FILE IS FOR REFERENCE PURPOSES ONLY!<br>COPYRIGHT AND TERMS OF "
          "USAGE AS FOR SOURCE FILE.<br><br>Text converted to Unicode (UTF-8).<br>atha</body></html>")
PLAIN = ("<html><body><h2>Header</h2><p><b>Data entry: </b>D. Plain</p><h2>Text</h2><p>vrddhir ad aic</p>"
         "</body></html>")
U = "https://gretil.sub.uni-goettingen.de/gretil/"
DESK_READ = "DESK_READ_2026_12_12"   # its .gitignore block comes first; this patch's goes after it
# witness -> (scan, register, witnesses.jsonl line, its file(s): {name: body} in sources/<scan>/, or a folder)
TEXTS = {
    "Tei__w_gretil": ("Tei", {"site": "gretil", "url": U + "corpustei/transformations/html/sa_tei.htm",
                              "file": "sa_tei.htm"}, {"sa_tei.htm": TEI % ("A. Tei", "by-nc-sa", CC)}),
    "Legacy__w_gretil": ("Legacy", {"site": "gretil", "url": U + "1_sanskr/1_veda/2_bra/satapath/sb_14_u.htm",
                                    "file": "sb_14_u.htm"}, {"sb_14_u.htm": LEGACY}),
    "Folder__w_gretil": ("Folder", {"site": "gretil", "url": "", "file": "satapatha_gretil"},
                         ("satapatha_gretil", {"sb_01_u.htm": LEGACY, "sb_02_u.htm": LEGACY})),
    "Mixed__w_gretil": ("Mixed", {"site": "gretil", "url": "", "file": "mixed"},
                        ("mixed", {"sa_one.htm": TEI % ("B. One", "by-nc-sa", CC), "sb_02_u.htm": LEGACY})),
    "Plain__w_gretil": ("Plain", {"site": "gretil", "url": "", "file": "sa_plain.htm"}, {"sa_plain.htm": PLAIN}),
    "Nofile__w_gretil": ("Nofile", {"site": "gretil", "url": "", "file": "sa_gone.htm"}, {}),
    "Nd__w_gretil": ("Nd", {"site": "gretil", "url": "", "file": "sa_nd.htm"},
                     {"sa_nd.htm": TEI % ("C. Nd", "by-nc-nd", "Distributed under a Creative Commons "
                                          "Attribution-NonCommercial-NoDerivatives 4.0 International License.")}),
    "Decided__w_gretil": ("Decided", {"site": "gretil", "url": "", "file": "sb_01_u.htm"}, {"sb_01_u.htm": LEGACY}),
    "Live__w_gretil": ("Live", {"site": "gretil", "url": "", "file": "sb_live_u.htm"}, {"sb_live_u.htm": LEGACY}),
}
EDITIONS = {"editions": [{"slug": "decided", "enabled": False, "doc": "Decided__w_gretil", "source": {
    "name": "Satapatha-Brahmana 1, GRETIL", "url": U + "1_sanskr/1_veda/2_bra/satapath/sb_01_u.htm",
    "credit": "Data input by H.S. Ananthanarayana and W. P. Lehman", "licence": "CC BY-NC-SA 4.0",
    "licence_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/"}}]}


@unittest.skipUnless(APPLIED, "corpus_sync.py does not carry WITNESS_LICENCE_2026_12_12 yet")
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.db = str(t / "context.db")
        make_fixture(self.db)
        con = sqlite3.connect(self.db)
        for code, (scan, _line, _files) in TEXTS.items():
            add_text(con, scan, "veda")
            add_text(con, code, "veda")
        con.commit()
        con.close()
        regs = [{"doc": c, "status": s, "of": v[0]} for c, v in TEXTS.items() for s in ("witness", "released")]
        lines = [dict({"doc": v[0], "witness": c}, **v[1]) for c, v in TEXTS.items()]
        files = {"SA_SOURCE_VERDICTS": ("v.jsonl", "".join(json.dumps(r) + "\n" for r in regs)),
                 "SA_WITNESSES": ("w.jsonl", "".join(json.dumps(r) + "\n" for r in lines)),
                 "SA_EDITIONS": ("editions.json", json.dumps(EDITIONS)),
                 "SA_WITNESS_CONFIRMED": ("confirmed.jsonl", ""),
                 "SA_EDITION_RIGHTS": ("rights.json", json.dumps({"texts": {}}))}
        self.old = {k: os.environ.get(k) for k in ENVS}
        for k, (name, body) in files.items():
            (t / name).write_text(body, encoding="utf-8")
            os.environ[k] = str(t / name)
        for k in ("SA_SOURCES_DIR", "SA_RAW_WITNESS"):
            (t / k).mkdir()
            os.environ[k] = str(t / k)
        for code, (scan, _line, fs) in TEXTS.items():
            if isinstance(fs, tuple):   # a folder: data/raw_witness/<witness>/witness.json names it, with its files
                folder = t / "src" / fs[0]
                folder.mkdir(parents=True)
                for name, body in fs[1].items():
                    (folder / name).write_text(body, encoding="utf-8")
                (t / "SA_RAW_WITNESS" / code).mkdir()
                (t / "SA_RAW_WITNESS" / code / "witness.json").write_text(json.dumps(
                    {"file": str(folder), "files": [{"name": n} for n in fs[1]]}), encoding="utf-8")
                continue
            (t / "SA_SOURCES_DIR" / scan).mkdir()
            for name, body in fs.items():
                (t / "SA_SOURCES_DIR" / scan / name).write_text(body, encoding="utf-8")
        cs._RIGHTS.clear()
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
        cs._RIGHTS.clear()
        self.tmp.cleanup()

    def ro(self):
        con = cs.open_ro(self.db)
        self.cons.append(con)
        return con

    def sync(self, server, apply=True):
        con = self.ro()
        run = cs.Run(con, FakeSink(server), apply, progress=lambda m: None)
        return run.execute(list(cs.TABLES), cs.live_docs(con))

    def lines(self, s, code):
        return [w for w in s["witnesses"] if w.startswith(code + ":")]

    def seed(self, server, code):
        """The site holds the witness as an earlier sync sent it: its docs row and its passages."""
        con = self.ro()
        doc = [d for d in cs.all_doc_rows(con) if d[1] == code]
        server.ingest("docs", list(cs.build_docs(con, doc, {}).rows.values()), "seed")
        for t, g in cs.build_doc_groups(con, doc[0], {"passages", "translations"}, set()).items():
            if g.rows:
                server.ingest(t, list(g.rows.values()), "seed")


class TheLicenceIsRead(Base):
    def test_a_tei_cc_file_is_sent(self):
        p = cs.witness_plan(list(TEXTS))["Tei__w_gretil"]
        self.assertTrue(p["send"], p["why"])
        c = p["credit"]
        self.assertEqual((c["licence"], c["licence_url"], c["credit"]),
                         ("CC BY-NC-SA 4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/", "Data entry: A. Tei"))
        self.assertEqual(c["_basis"], "GRETIL (its licence read from its file) + the file's header")
        server = C32Server()
        s = self.sync(server)
        self.assertEqual(s["stopped"], "done", s)
        self.assertEqual(server.t["docs"]["*"]["Tei__w_gretil"]["row"]["credit"]["licence"], "CC BY-NC-SA 4.0")
        self.assertEqual(len(server.t["passages"]["Tei__w_gretil"]), 4)
        self.assertIn("Tei__w_gretil: sent with its credit (CC BY-NC-SA 4.0; GRETIL", "\n".join(s["witnesses"]))

    def test_a_legacy_reference_only_file_is_refused(self):
        p = cs.witness_plan(list(TEXTS))["Legacy__w_gretil"]
        self.assertFalse(p["send"])
        self.assertTrue(p["hold"], "released: a copy the site had would be kept as it is")
        self.assertTrue(p["why"].startswith('its file sb_14_u.htm says "%s" and states no licence: a licence is never '
                                            'assumed; ' % NOTICE), p["why"])
        for part in ("a licensed TEI copy of the same text (GRETIL's corpustei)", "configs\\editions.json",
                     '{"doc": "Legacy__w_gretil", "enabled": false, "source": {"name", "licence", "credit"}}'):
            self.assertIn(part, p["why"])
        self.assertEqual(p["credit"], {})
        self.assertNotIn("Legacy__w_gretil", {d[1] for d in cs.live_docs(self.ro())})
        server = C32Server()
        s = self.sync(server)
        self.assertNotIn("Legacy__w_gretil", server.t["docs"]["*"])
        self.assertNotIn("Legacy__w_gretil", server.t["passages"])
        self.assertEqual(self.lines(s, "Legacy__w_gretil"), ["Legacy__w_gretil: not sent: " + p["why"]])
        self.assertFalse([h for h in s["held"] if h.startswith("Legacy__w_gretil")], "not on the site: not held")
        out = []
        cs.print_summary(s, out.append)
        self.assertIn("  WITNESS: Legacy__w_gretil: not sent: " + p["why"], out)

    def test_a_folder_is_read_file_by_file(self):
        p = cs.witness_plan(list(TEXTS))
        self.assertTrue(p["Folder__w_gretil"]["why"].startswith(
            'its file sb_01_u.htm (and 1 more of its 2 files) says "%s"' % NOTICE), p["Folder__w_gretil"]["why"])
        self.assertTrue(p["Mixed__w_gretil"]["why"].startswith(
            'its file sb_02_u.htm (one of its 2 files) says "%s"' % NOTICE), p["Mixed__w_gretil"]["why"])
        self.assertFalse(p["Folder__w_gretil"]["send"] or p["Mixed__w_gretil"]["send"])

    def test_no_statement_is_refused(self):
        p = cs.witness_plan(list(TEXTS))
        self.assertTrue(p["Plain__w_gretil"]["why"].startswith("its file sa_plain.htm states no licence: a licence is "
                                                               "never assumed; it goes once"), p["Plain__w_gretil"]["why"])
        self.assertTrue(p["Nofile__w_gretil"]["why"].startswith("no e-text file of it was found to read its licence "
                                                                "from"), p["Nofile__w_gretil"]["why"])
        self.assertFalse(p["Plain__w_gretil"]["send"] or p["Nofile__w_gretil"]["send"])
        server = C32Server()
        s = self.sync(server)
        for code in ("Plain__w_gretil", "Nofile__w_gretil", "Folder__w_gretil", "Mixed__w_gretil"):
            self.assertNotIn(code, server.t["docs"]["*"], code)
            self.assertTrue(self.lines(s, code)[0].startswith(code + ": not sent: "), code)

    def test_a_noderivatives_licence_in_the_file(self):
        p = cs.witness_plan(list(TEXTS))["Nd__w_gretil"]
        self.assertEqual(p["why"], "its licence (CC BY-NC-ND 4.0) does not let the site show it")

    def test_the_owners_entry_is_honoured(self):
        p = cs.witness_plan(list(TEXTS))["Decided__w_gretil"]
        self.assertTrue(p["send"], p["why"])
        c = p["credit"]
        self.assertEqual((c["licence"], c["credit"], c["source"]), ("CC BY-NC-SA 4.0", "Data input by H.S. "
                         "Ananthanarayana and W. P. Lehman", "Satapatha-Brahmana 1, GRETIL"))
        self.assertEqual(c["_basis"], "configs/editions.json (your decision; its own file: reference)")
        server = C32Server()
        s = self.sync(server)
        row = server.t["docs"]["*"]["Decided__w_gretil"]["row"]
        self.assertEqual(row["credit"]["licence"], "CC BY-NC-SA 4.0")
        self.assertNotIn("_basis", row["credit"])
        self.assertIn("from configs/editions.json (your decision; its own file: reference)",
                      self.lines(s, "Decided__w_gretil")[0])

    def test_an_entry_without_a_licence_decides_nothing(self):
        Path(os.environ["SA_EDITIONS"]).write_text(json.dumps({"editions": [
            {"doc": "Legacy__w_gretil", "enabled": False, "source": {"name": "Legacy", "credit": "x"}}]}),
            encoding="utf-8")
        p = cs.witness_plan(list(TEXTS))["Legacy__w_gretil"]
        self.assertFalse(p["send"])
        self.assertIn("FOR REFERENCE PURPOSES ONLY", p["why"])


class NeverStopsTheMirror(Base):
    """A malformed file or witness.json refuses that witness only: the plan, and the mirror, go on."""

    def wj(self, code):
        return Path(os.environ["SA_RAW_WITNESS"]) / code / "witness.json"

    def test_files_that_is_not_a_list(self):
        wj = self.wj("Mixed__w_gretil")
        j = json.loads(wj.read_text(encoding="utf-8"))
        for bad in ("sb_02_u.htm", {"name": "sa_one.htm"}, None, 7):   # every file of its folder is read then
            j["files"] = bad
            wj.write_text(json.dumps(j), encoding="utf-8")
            p = cs.witness_plan(list(TEXTS))["Mixed__w_gretil"]
            self.assertFalse(p["send"], bad)
            self.assertTrue(p["why"].startswith("its file sb_02_u.htm (one of its 2 files) says"), (bad, p["why"]))

    def test_names_inside_the_folder_and_outside_it(self):
        wj = self.wj("Mixed__w_gretil")
        j = json.loads(wj.read_text(encoding="utf-8"))
        folder = Path(j["file"])
        (folder / "sub").mkdir()
        (folder / "sub" / "sa_two.htm").write_text(TEI % ("D. Two", "by-nc-sa", CC), encoding="utf-8")
        (folder.parent / "sa_out.htm").write_text(TEI % ("E. Out", "by-nc-sa", CC), encoding="utf-8")
        for good in ("sub/sa_two.htm", "sub\\sa_two.htm", "./sub/sa_two.htm"):
            j["files"] = [{"name": "sa_one.htm"}, {"name": good}]
            wj.write_text(json.dumps(j), encoding="utf-8")
            p = cs.witness_plan(list(TEXTS))["Mixed__w_gretil"]
            self.assertTrue(p["send"], (good, p["why"]))
        for bad in ("../sa_out.htm", "sub/../../sa_out.htm", str(folder.parent / "sa_out.htm"), "C:\\sa_out.htm",
                    "", "sa\x00one.htm", None, ["sa_one.htm"]):
            j["files"] = [{"name": "sa_one.htm"}, {"name": bad}]
            wj.write_text(json.dumps(j), encoding="utf-8")
            p = cs.witness_plan(list(TEXTS))["Mixed__w_gretil"]
            self.assertFalse(p["send"], bad)
            self.assertIn("is not a path inside its folder (its witness.json \"files\")", p["why"], bad)
        s = self.sync(C32Server())
        self.assertEqual(s["stopped"], "done", s)
        self.assertTrue(self.lines(s, "Mixed__w_gretil")[0].startswith("Mixed__w_gretil: not sent: its file"))

    def test_a_file_that_raises_is_refused(self):
        real = cs.file_licence

        def boom(p):
            if Path(p).name == "sa_tei.htm":
                raise RuntimeError("boom")
            return real(p)
        server = C32Server()
        with mock.patch.object(cs, "file_licence", boom):
            p = cs.witness_plan(list(TEXTS))["Tei__w_gretil"]
            s = self.sync(server)
        self.assertFalse(p["send"])
        self.assertTrue(p["why"].startswith("its file sa_tei.htm could not be read: a licence is never assumed"), p["why"])
        self.assertEqual(s["stopped"], "done", s)
        self.assertNotIn("Tei__w_gretil", server.t["docs"]["*"])
        self.assertIn("Legacy__w_gretil: not sent: its file sb_14_u.htm says", "\n".join(s["witnesses"]), "the rest goes on")

    def test_a_notice_in_stray_brackets(self):
        f = Path(os.environ["SA_SOURCES_DIR"]) / "Legacy" / "sb_14_u.htm"
        f.write_text("<p>a < b " + NOTICE + " c > d</p>", encoding="utf-8")
        p = cs.witness_plan(list(TEXTS))["Legacy__w_gretil"]
        self.assertFalse(p["send"])
        self.assertTrue(p["why"].startswith('its file sb_14_u.htm says "FOR REFERENCE PURPOSES ONLY" and states no '
                                            'licence'), p["why"])


class AlreadyOnTheSite(Base):
    def test_kept_as_it_is_with_a_held_line(self):
        for features in ({"doc_credit": True}, None):   # after C32, and before it
            server = C32Server()
            server.features = features
            self.seed(server, "Live__w_gretil")
            before = {k: dict(v) for k, v in server.t["passages"]["Live__w_gretil"].items()}
            row_before = dict(server.t["docs"]["*"]["Live__w_gretil"])
            con = sqlite3.connect(self.db)
            con.execute("UPDATE passages SET translation='changed' WHERE doc_id=(SELECT id FROM docs WHERE "
                        "code='Live__w_gretil')")
            con.commit()
            con.close()
            s = self.sync(server)
            self.assertEqual(s["stopped"], "done", s)
            self.assertEqual(s["verified"]["groups_different"], 0)
            self.assertEqual(server.t["passages"]["Live__w_gretil"], before, "nothing sent, nothing retired")
            self.assertEqual(server.t["docs"]["*"]["Live__w_gretil"], row_before)
            held = [h for h in s["held"] if h.startswith("Live__w_gretil")]
            self.assertEqual(len(held), 1, s["held"])
            self.assertTrue(held[0].startswith('Live__w_gretil kept as it is on the site: its file sb_live_u.htm says '
                                               '"%s"' % NOTICE), held[0])
            out = []
            cs.print_summary(s, out.append)
            self.assertIn("  HELD: " + held[0], out)
            if not features:
                self.assertNotIn("Tei__w_gretil", server.t["docs"]["*"], "before C32 nothing new goes")


@unittest.skipUnless(APPLIED, "corpus_sync.py does not carry WITNESS_LICENCE_2026_12_12 yet")
class TheFileLicence(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.t = Path(self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def read(self, body, name="f.htm", enc="utf-8"):
        (self.t / name).write_bytes(body if isinstance(body, bytes) else body.encode(enc))
        return cs.file_licence(self.t / name)

    def test_the_forms(self):
        xml = ("<TEI><teiHeader><fileDesc><publicationStmt><availability status=\"restricted\"><licence "
               "target=\"https://creativecommons.org/licenses/by-nc-sa/4.0/\"><p>%s</p></licence></availability>"
               "</publicationStmt></fileDesc></teiHeader><text><p>THIS GRETIL TEXT FILE IS FOR REFERENCE PURPOSES "
               "ONLY!</p></text></TEI>" % CC)
        self.assertEqual(self.read(xml, "a.xml"), {"licence": "CC BY-NC-SA 4.0", "statement": CC, "kind": "tei"},
                         "the TEI licence governs, whatever a quoted legacy note says")
        self.assertEqual(self.read(TEI % ("X", "by-nc-sa", CC)), {"licence": "CC BY-NC-SA 4.0", "statement": CC,
                                                                 "kind": "tei"})
        self.assertEqual(self.read("# Header\n## Licence:\n   %s\n# Text\natha\n" % CC, "p.txt"),
                         {"licence": "CC BY-NC-SA 4.0", "statement": CC, "kind": "cc"}, "the plain text")
        self.assertEqual(self.read(LEGACY), {"licence": "", "statement": NOTICE, "kind": "reference"})
        self.assertEqual(self.read(LEGACY.replace("<br>atha</body>", "<br><a href=\"https://creativecommons.org/"
                                                  "licenses/by/4.0/\">x</a></body>"))["kind"], "reference",
                         "a reference-only file stays so, whatever link it carries")
        self.assertEqual(self.read(PLAIN), {"licence": "", "statement": "", "kind": "none"})
        r = self.read(TEI.replace("<p><a href=\"https://creativecommons.org/licenses/%s/4.0/\">%s</a></p>", "")
                      % "Y")
        self.assertEqual((r["licence"], r["kind"]), ("", "tei"), "a Licence field naming no licence")
        self.assertEqual(self.read(LEGACY.encode("cp1252"))["kind"], "reference", "cp1252 is read too")
        self.assertEqual(self.read(b"\x81\x8d\x8f\x90\x9d")["kind"], "unread")
        self.assertEqual(cs.file_licence(self.t / "missing.htm")["kind"], "unread")

    def test_a_notice_the_tag_stripper_would_take(self):
        r = self.read("<p>a < b THIS GRETIL TEXT FILE IS FOR REFERENCE PURPOSES ONLY! c > d</p>")
        self.assertEqual(r, {"licence": "", "statement": "FOR REFERENCE PURPOSES ONLY", "kind": "reference"})

    def test_only_a_grant_in_the_header_counts(self):
        cc_by = "<a href=\"https://creativecommons.org/licenses/by/4.0/\">CC BY 4.0</a>"
        none = {
            "a site's footer": "<html><body><h1>T</h1><p>atha</p><footer><p>Website design licensed under %s</p>"
                               "</footer></body></html>" % cc_by,
            "a footer left open": "<html><body><p>atha</p><footer><p>Site licensed under %s</p></body></html>" % cc_by,
            "a nav": "<html><body><nav>Pages licensed under %s</nav><p>atha</p></body></html>" % cc_by,
            "a list of links": "<html><body><ul><li><a href=\"https://creativecommons.org/licenses/by/4.0/\">"
                               "Licensed under CC BY 4.0</a></li></ul><p>atha</p></body></html>",
            "a bibliography in the text": "<html><body><h2>Header</h2><p><b>Data entry: </b>X</p><h2>Text</h2>"
                                          "<p>atha</p><p>Jones 2019, A Study, available under CC BY 4.0.</p></body></html>",
            "a bibliography in the header": "<html><body><h1>T</h1><p>Source: Jones, A Study (CC BY-SA 4.0), "
                                            "2019.</p><p>atha</p></body></html>",
            "after the plain text's # Text": "# Header\n## Source:\n   x\n# Text\natha\nLicensed under CC BY 4.0\n",
            "past the header's 16 KB": "<p>%s</p><p>Distributed under a Creative Commons Attribution 4.0 International "
                                       "License.</p>" % ("x " * 9000),
            "a mention, no grant": "<p>See the Creative Commons Attribution 4.0 licence for such texts.</p>",
        }
        for why, body in none.items():
            self.assertEqual(self.read(body)["kind"], "none", why)
        r = self.read("<html><body><p>Distributed by A and B under a Creative Commons Attribution-ShareAlike 4.0 "
                      "International License.</p><p>atha</p></body></html>")
        self.assertEqual((r["kind"], r["licence"]), ("cc", "CC BY-SA 4.0"))
        r = self.read("<p>Released under <a href=\"https://creativecommons.org/publicdomain/zero/1.0/\">this</a>.</p>")
        self.assertEqual((r["kind"], r["licence"]), ("cc", "CC0 1.0"), "the address after the grant")

    def test_the_names(self):
        self.assertEqual(cs._cc_words("Attribution-NonCommercial-ShareAlike", "4.0"), "CC BY-NC-SA 4.0")
        self.assertEqual(cs._cc_words("Attribution-NonCommercial-NoDerivatives", "4.0"), "CC BY-NC-ND 4.0")
        self.assertEqual(cs._cc_words("Attribution", "3.0"), "CC BY 3.0")
        self.assertEqual(cs._cc_name("licenses", "by-sa", "4.0"), "CC BY-SA 4.0")
        self.assertEqual(cs._cc_name("publicdomain", "zero", "1.0"), "CC0 1.0")
        self.assertEqual(self.read("<p>Licensed under CC BY-SA 4.0 by its maker.</p>")["licence"], "CC BY-SA 4.0")
        self.assertTrue(cs.licence_shown(self.read(TEI % ("X", "by-nc-sa", CC))["licence"]))


class TheFiles(unittest.TestCase):
    def test_ascii_and_marks(self):
        for p in (SCRIPTS / "corpus_sync.py", Path(__file__)) + ((PAT,) if PAT.exists() else ()):
            b = p.read_bytes()
            self.assertTrue(b.isascii(), p.name)
            if p.name != "corpus_sync.py" or APPLIED:
                self.assertIn(MARK.encode(), b, p.name)


@unittest.skipUnless(PAT.exists(), "patch_witness_licence_2026_12_12.py is not here")
class ThePatcher(unittest.TestCase):
    FILES = ("scripts/corpus_sync.py", "tests/test_witness_release_2026_12_11.py", ".gitignore")

    def test_it_applies_once_to_what_it_found(self):
        baks, want = {}, {}
        for rel in self.FILES:
            f = REPO / rel
            b = sorted(f.parent.glob(f.name + ".bak_witnesslicence_*"))
            if not b:
                self.skipTest("no .bak_witnesslicence_ copy beside %s to replay the patch on" % rel)
            baks[rel] = b[0]
            later = [x for x in f.parent.glob(f.name + ".bak_*") if ".bak_witnesslicence_" not in x.name
                     and MARK.encode() in x.read_bytes()]
            want[rel] = (min(later, key=lambda x: x.stat().st_mtime) if later else f).read_bytes()
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            for rel in self.FILES:
                (t / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(baks[rel], t / rel)
            run = lambda *a: subprocess.run([sys.executable, str(PAT)] + list(a), cwd=td, capture_output=True, text=True)
            r = run("--check")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CHECK OK: 3 file(s)", r.stdout)
            r = run()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for rel in self.FILES:
                self.assertEqual((t / rel).read_bytes(), want[rel], rel)
            self.assertEqual(len(list((t / "scripts").glob("corpus_sync.py.bak_witnesslicence_*"))), 1)
            self.assertIn("Nothing to do", run().stdout)
            for rel in self.FILES:
                shutil.copy2(baks[rel], t / rel)
            pre = sorted((REPO / "scripts").glob("corpus_sync.py.bak_witnessrelease_*"))
            if pre:   # a corpus_sync.py without WITNESS_RELEASE_2026_12_11: refused, nothing written
                shutil.copy2(pre[0], t / "scripts" / "corpus_sync.py")
                r = run()
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("REFUSE", r.stdout)
                for rel in self.FILES:
                    self.assertNotIn(MARK.encode(), (t / rel).read_bytes(), "all or nothing: " + rel)
            for rel in self.FILES:   # a .gitignore without DESK_READ_2026_12_12's block: refused, nothing written
                shutil.copy2(baks[rel], t / rel)
            g = t / ".gitignore"
            g.write_bytes(g.read_bytes().replace(DESK_READ.encode(), b"DESK_READ_NOT_YET"))
            r = run()
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("REFUSE: .gitignore does not carry DESK_READ_2026_12_12: apply "
                          "scripts\\patch_desk_read_2026_12_12.py first", r.stdout)
            for rel in self.FILES:
                self.assertNotIn(MARK.encode(), (t / rel).read_bytes(), "all or nothing: " + rel)

    def test_its_gitignore_block_comes_after_desk_reads(self):
        b = (REPO / ".gitignore").read_bytes()
        if MARK.encode() not in b:
            self.skipTest(".gitignore does not carry %s yet" % MARK)
        a, c = b.index(b"# " + DESK_READ.encode()), b.index(b"# GITIGNORE_DESK_CACHES_2026_12_12")
        self.assertLess(a, c)
        self.assertTrue(b[a:c].endswith(b"data/desk_counts.json\ndata/desk_counts.json.tmp_*\n"))
        self.assertTrue(b.endswith(b"data/witness_batch.lock\n"))


if __name__ == "__main__":
    unittest.main()
