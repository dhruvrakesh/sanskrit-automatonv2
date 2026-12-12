# -*- coding: ascii -*-
"""GRETIL_FIRST_P0_2026_12_11: the e-text first, Phase 0 of docs/GRETIL_FIRST_2026-12-11.md (the owner, 11 Dec).
  - repair_auto.py: a scan that has an e-text witness (data/witnesses.jsonl) is not read by vision in the rounds (its
    tier 1 step left out, a vision step found for it not run), one line a scan with the command that compares the
    two; its free steps stay; --include-witnessed: the rounds as before;
  - text_path.py: such a scan's repair step becomes "the e-text first" (the JSON shape kept, fields added); a
    witness's translate step asks for its English only;
  - repair_text.py --release: a witness (<doc>__w_<site>) is released on its English; Hindi is not required;
  - translate_passages.py: one translation per text: a scan whose witness has English, and the reverse, refused
    unless --both;
  - the owner's confirmed decision (data/witness_confirmed.jsonl, the latest line a scan) decides: "scan" keeps the
    scan in the rounds, its repair NEXT, its translation allowed; "adopt" makes the witness's translation NEXT and
    allowed. The measured one (data/witness_decisions.json) is only said.
Temp folders and temp SQLite only; a stand-in repair_text.py; no model, no network, never data/context.db."""
import datetime, glob, importlib.util, json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
S = REPO / "scripts"
sys.path.insert(0, str(S))
sys.path.insert(0, str(REPO / "tests"))
import test_auto_repair_2026_10_25 as AR   # noqa: E402  (its stand-in repair_text.py and made-up data folder)
import test_path_2026_10_12 as TPT         # noqa: E402  (its facts, prices and chart database)

MARK = "GRETIL_FIRST_P0_2026_12_11"
PATCHER = "patch_gretil_first_p0_2026_12_11.py"
DEVA = "\u0905\u0925 \u092f\u094b\u0917\u093e\u0928\u0941\u0936\u093e\u0938\u0928\u092e\u094d \u0935\u093f\u0930\u093e\u091f\u0903 \u0965"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


RA = load("repair_auto_gretil_first", S / "repair_auto.py")
TP = TPT.TP


def run(argv, cwd, env=None, timeout=120):
    e = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", SA_DASHBOARD_URL="http://127.0.0.1:9")
    e.update(env or {})
    r = subprocess.run([sys.executable] + [str(x) for x in argv], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", env=e, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


FAKE_ONCE = r'''
import json, os, sys
with open(os.environ["FAKE_CALLS"], "a", encoding="utf-8") as f:
    f.write(json.dumps(["translate"] + sys.argv[1:]) + "\n")
print("REFUSING (GRETIL_FIRST_P0_2026_12_11): one translation per text (the owner, 11 Dec). A__w_gretil is the e-text "
      "witness of the scan A. Nothing was sent.")
print("  A has the English already; to translate A__w_gretil as well: add --both")
sys.exit(4)
'''


def jsonl(path, *rows):
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


# ---- 1. repair_auto.py ------------------------------------------------------------------------------------------
class TheRounds(AR.Base):
    """The made-up queue: C (tier 0, a paid repair into the database), A (tier 1, vision), B (tier 2, a decision);
    all three have an e-text witness."""
    def setUp(self):
        super().setUp()
        (self.data / "witnesses.jsonl").write_text(
            "".join(json.dumps({"doc": d, "witness": d + "__w_gretil", "verses": 400}) + "\n" for d in "ABC") +
            json.dumps({"doc": "A", "witness": "A__w_gretil", "ingested": 400}) + "\n" + "not json\n" +
            json.dumps({"doc": "Z", "witness": "Z_copy"}) + "\n", encoding="utf-8")
        (self.data / "auto_repair_log.jsonl").write_text(json.dumps({   # the day's judgement is done
            "at": datetime.datetime.now().isoformat(timespec="seconds"), "step": "judge", "rc": 0, "spent": 0}) + "\n",
            encoding="utf-8")

    def line(self, doc):
        return "GRETIL_FIRST_P0_2026_12_11: %s is not read by vision in the rounds: its e-text witness %s__w_gretil " \
               "comes first (the owner, 11 Dec; " % (doc, doc)

    def test_vision_is_left_out_the_free_steps_stay(self):
        rc, out = self.auto("--round")
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in self.calls_made() if c[:2] == ["--doc", "A"]], "A neither assessed nor repaired")
        self.assertFalse([c for c in self.calls_made() if "--repair" in c])
        self.assertTrue([c for c in self.calls_made() if c[:2] == ["--doc", "C"]], "C's free step is looked at")
        self.assertIn(self.line("A") + "no decision yet: compare first, then confirm on /witness-first); compare them: "
                      "python scripts\\witness_first.py --doc A   (to repair it all the same: python "
                      "scripts\\repair_auto.py --round --include-witnessed)", out)
        self.assertEqual(sum(1 for x in out.splitlines() if "is not read by vision" in x), 1, "one line, A's only")
        self.assertEqual(self.state()["witnessed"], [{"doc": "A", "witness": "A__w_gretil", "confirmed": "",
                                                      "measured": "", "coverage": ""}])
        self.assertTrue(out.rstrip().splitlines()[-1].startswith(("NEXT:", "ALSO:")), "the last lines stay the verdict's")
        rc, out = self.auto()   # the plan: C and B stay (they cost nothing), A is said
        self.assertEqual(rc, 0, out)
        self.assertIn("   1. C ", out); self.assertIn("   2. B ", out); self.assertNotIn("   3. ", out)
        self.assertIn("VERDICT: 2 text(s) in the queue", out)
        self.assertIn(self.line("A"), out)

    def test_a_vision_step_found_for_a_free_one_is_not_run(self):
        q = "python scripts\\repair_text.py --doc %s"
        self.next.write_text(json.dumps({"C": q % "C" + " --repair --max-usd 1.00", "B": q % "B" + " --use-repaired "
                                         "--replace 12"}), encoding="utf-8")
        rc, out = self.auto("--round")
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in self.calls_made() if "--repair" in c], out)
        self.assertIn(self.line("C") + "no decision yet: compare first, then confirm on /witness-first)", out)
        self.assertEqual(self.state()["tried"], 0, "a scan left to its witness spends no try")
        self.assertEqual(self.state()["seen"]["docs"]["C"]["kind"], "witnessed")
        rc, out = self.auto("--round")
        self.assertEqual(len([c for c in self.calls_made() if c[:2] == ["--doc", "C"]]), 1, "not judged again today")
        self.assertIn(self.line("C"), out)
        rc, out = self.auto("--round", "--include-witnessed")
        self.assertEqual([c[:2] for c in self.calls_made() if "--repair" in c], [["--doc", "C"]])

    def test_include_witnessed_is_the_rounds_as_before(self):
        rc, out = self.auto("--round", "--include-witnessed")
        self.assertEqual(rc, 0, out)
        rep = [c for c in self.calls_made() if "--repair" in c]
        self.assertEqual(len(rep), 1, out)
        self.assertEqual(rep[0][:2], ["--doc", "A"])
        self.assertNotIn("is not read by vision", out)
        self.assertEqual(self.state()["witnessed"], [])

    def test_only_the_owners_confirmed_scan_puts_it_back(self):
        jsonl(self.data / "witness_confirmed.jsonl", {"doc": "A", "witness": "A__w_gretil", "key": "scan", "by": "owner"})
        rc, out = self.auto("--round")
        self.assertEqual(rc, 0, out)
        self.assertEqual([c[:2] for c in self.calls_made() if "--repair" in c], [["--doc", "A"]], "confirmed: as before")
        self.assertNotIn("is not read by vision", out)

    def test_measured_or_unconfirmed_leave_it_out_and_say_which(self):
        (self.data / "witness_decisions.json").write_text(json.dumps({"as_of": "2026-12-11T20:00:00", "texts": [
            {"doc": "A", "witness": "A__w_gretil", "key": "scan"}]}), encoding="utf-8")
        rc, out = self.auto()
        self.assertIn(self.line("A") + "measured: scan, not yet confirmed: python scripts\\witness_first.py --confirm A)",
                      out)
        (self.data / "witness_decisions.json").write_text(json.dumps({"rule": {"coverage_by": "passages"}, "texts": [
            {"doc": "A", "witness": "A__w_gretil", "key": "unsure", "coverage": {"passages": 0.93, "pages": 0.5}}]}),
            encoding="utf-8")
        rc, out = self.auto()
        self.assertIn(self.line("A") + "the witness has 93% of the scan's passages; measured: unsure, not yet confirmed: "
                      "python scripts\\witness_first.py --confirm A --as adopt)", out)
        jsonl(self.data / "witness_confirmed.jsonl", {"doc": "A", "witness": "A__w_gretil", "key": "scan"},
              {"doc": "A", "witness": "A__w_gretil", "key": None})   # the latest line: unconfirmed
        rc, out = self.auto("--round")
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in self.calls_made() if "--repair" in c])
        self.assertIn("not yet confirmed", out)
        jsonl(self.data / "witness_confirmed.jsonl", {"doc": "A", "witness": "A__w_gretil", "key": "adopt"})
        rc, out = self.auto()
        self.assertIn(self.line("A") + "the witness has 93% of the scan's passages; confirmed: adopt)", out)
        (self.data / "witness_confirmed.jsonl").write_text("{not json\n", encoding="utf-8")
        (self.data / "witness_decisions.json").write_text("{not json", encoding="utf-8")
        rc, out = self.auto()
        self.assertIn(self.line("A") + "no decision yet: compare", out, "unreadable files: no decisions")

    def test_one_translation_per_text_is_the_owners_to_confirm(self):
        (self.fake / "translate_passages.py").write_text(FAKE_ONCE, encoding="utf-8")
        con = sqlite3.connect(str(self.db))
        con.executescript("CREATE TABLE docs (id INTEGER PRIMARY KEY, code TEXT); CREATE TABLE passages (id INTEGER "
                          "PRIMARY KEY, doc_id INTEGER, translation TEXT, text_type TEXT);"
                          "INSERT INTO docs VALUES (1, 'A__w_gretil'); INSERT INTO passages (doc_id, translation, "
                          "text_type) VALUES (1, '', 'mula'), (1, '', 'mula');")
        con.commit(); con.close()
        rc, out = self.auto("--allow-translate", "A__w_gretil", "--usd", "1.00")
        self.assertEqual(rc, 0, out)
        tr = lambda: len([c for c in self.calls_made() if c[0] == "translate"])
        for n in (1, 2):
            rc, out = self.auto("--round")
            self.assertEqual(rc, 0, out)
            self.assertEqual(tr(), 1, "refused once today: asked again from the day's memory, not run again")
            ask = [a for a in self.state()["asks"] if a.get("doc") == "A__w_gretil"]
            self.assertEqual(len(ask), 1, self.state()["asks"])
            self.assertEqual(ask[0]["say"], "translating A__w_gretil: one translation per text: REFUSING "
                             "(GRETIL_FIRST_P0_2026_12_11): one translation per text (the owner, 11 Dec). A__w_gretil is "
                             "the e-text witness of the scan A. Nothing was sent; compare first: python "
                             "scripts\\witness_first.py --doc A, then confirm on /witness-first")
            self.assertNotIn("--allow-translate", ask[0]["say"])
            self.assertIn("ASK (decision): translating A__w_gretil: one translation per text", out)
        self.assertEqual(self.state()["seen"]["once"]["A__w_gretil"]["confirmed"], "")
        cfg = json.loads((self.data / "auto_repair.json").read_text(encoding="utf-8"))
        self.assertNotIn("held", cfg["translate"]["A__w_gretil"])
        log = [json.loads(x) for x in (self.data / "auto_repair_log.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertTrue(log[-1]["verdict"].startswith("REFUSING (GRETIL_FIRST_P0_2026_12_11)"), log[-1])
        (self.data / "witness_decisions.json").write_text(json.dumps({"texts": [
            {"doc": "A", "witness": "A__w_gretil", "key": "adopt"}]}), encoding="utf-8")
        jsonl(self.data / "witness_confirmed.jsonl", {"doc": "A", "witness": "A__w_gretil", "key": "scan"})
        self.auto("--round")   # a confirmation since: tried again (this stand-in still refuses)
        self.assertEqual(tr(), 2)
        ask = [a for a in self.state()["asks"] if a.get("doc") == "A__w_gretil"]
        self.assertTrue(ask[0]["say"].endswith("Nothing was sent; confirm with python scripts\\witness_first.py "
                                               "--confirm A"), ask)
        self.auto("--round")
        self.assertEqual(tr(), 2, "once a day again")

    def test_the_queue_and_the_files(self):
        wit = RA.witnessed(self.data / "witnesses.jsonl")
        self.assertEqual(wit, {d: d + "__w_gretil" for d in "ABC"}, "a line without a <doc>__w_<site> witness is not one")
        skipped = []
        q = RA.queue(self.data / "source_judged", self.data / "source_verdicts.jsonl", wit, skipped)
        self.assertEqual([x["doc"] for x in q], ["C", "B"])
        self.assertEqual(skipped, [{"doc": "A", "witness": "A__w_gretil"}])
        self.assertEqual([x["doc"] for x in RA.queue(self.data / "source_judged", self.data / "source_verdicts.jsonl")],
                         ["C", "A", "B"], "without a skip, as before")
        self.assertEqual(RA.witnessed(self.data / "none.jsonl"), {})
        c = self.data / "c.jsonl"
        jsonl(c, {"doc": "A", "witness": "A__w_gretil", "key": "adopt"}, {"doc": "B", "key": "scan"},
              {"doc": "A", "witness": "A__w_gretil", "key": "scan"}, {"doc": "B", "key": None}, {"doc": "C", "key": "x"})
        self.assertEqual(RA.confirmed(c), {"A": {"key": "scan", "witness": "A__w_gretil"}}, "the latest line a scan")
        self.assertEqual(RA.confirmed(self.data / "missing.jsonl"), {})
        d = self.data / "d.json"
        d.write_text(json.dumps({"texts": [{"doc": "A", "witness": "A__w_gretil", "key": "scan"},
                                           {"doc": "A", "witness": "A__w_etext", "key": "unsure"},
                                           {"doc": "B", "witness": "B__w_gretil", "key": "scan"},
                                           {"doc": "C", "witness": "C__w_gretil", "key": "maybe"}]}), encoding="utf-8")
        self.assertEqual(RA.measured(d), {"A": "unsure", "A__w_gretil": "scan", "A__w_etext": "unsure", "B": "scan",
                                          "B__w_gretil": "scan"}, "a scan is the base only when every witness says so")
        for raw in ("[1, 2]", '{"texts": 3}', ""):
            d.write_text(raw, encoding="utf-8")
            self.assertEqual(RA.measured(d), {})


# ---- 2. text_path.py --------------------------------------------------------------------------------------------
class ThePath(unittest.TestCase):
    F = dict(doc="N", passages=2916, pdfs=546, raw_pages=546, vision_pages=268, db_pages=537, cost_per_page=0.0111,
             price_from="this text", etext={"doc": "N__w_gretil", "passages": 3000, "english": 12, "witness": True})

    def decide(self, **kw):
        return TP.decide(TPT.facts(**dict(self.F, **kw)), TPT.PR)

    def test_the_etext_first(self):
        old = self.decide()
        o = self.decide(witnessed="N__w_gretil")
        self.assertEqual((old["path"], o["path"]), ("repair", "repair"), "the path's key kept: the desk holds the scan")
        self.assertEqual(o["next"][0], "the e-text first: compare (witness_first.py), then translate the witness: "
                                       "python scripts\\witness_first.py --doc N   (free; no model, the database "
                                       "read only)")
        self.assertIn("then translate the witness N__w_gretil", o["next"][1])
        self.assertEqual(o["also"][0], "the scan's vision repair, only if the comparison says the scan is wanted: " +
                         old["next"][0])
        self.assertTrue(o["why"].startswith("the e-text first: its witness N__w_gretil is here (3000 passages, 12 "
                                            "English); no decision yet: compare first, then confirm on "
                                            "/witness-first; the scan: Tesseract's text"),
                        o["why"])
        self.assertEqual(o["etext_first"], {"witness": "N__w_gretil", "compare": "python scripts\\witness_first.py --doc N",
                                            "repair": old["next"], "confirmed": "", "measured": ""})
        self.assertEqual((o["cost"], o["cost_hi"], o["cost_lo"]), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(o["cost_repair"], old["cost"])
        self.assertAlmostEqual(o["then"], old["then"])
        self.assertTrue(set(old) <= set(o), "fields added, none renamed")
        self.assertEqual(set(o) - set(old), {"etext_first", "cost_repair"})

    def test_the_confirmed_decision_decides(self):
        old = self.decide()
        o = self.decide(witnessed="N__w_gretil", witness_confirmed="scan", witness_measured="adopt")
        self.assertEqual((o["path"], o["next"], o["why"], o["cost"]), (old["path"], old["next"], old["why"], old["cost"]),
                         "confirmed as the base: its repair stays NEXT")
        self.assertEqual(o["also"][-1], "confirmed: scan (the scan stays the base): its e-text witness N__w_gretil is its "
                                        "check (the comparison again: python scripts\\witness_first.py --doc N, free)")
        o = self.decide(witnessed="N__w_gretil", witness_confirmed="adopt")
        self.assertTrue(o["next"][0].startswith("translate the witness N__w_gretil in the Library, its English: you "
                                                "adopted it"), o["next"])
        self.assertEqual(o["next"][1], "the comparison again (free; no model, the database read only): python "
                                       "scripts\\witness_first.py --doc N")
        self.assertIn("; confirmed: adopt; the scan: ", o["why"])
        self.assertEqual((o["path"], o["cost"], o["etext_first"]["confirmed"]), ("repair", 0.0, "adopt"))
        for meas in ("scan", "adopt"):   # measured, not confirmed: the comparison first, the measure said
            o = self.decide(witnessed="N__w_gretil", witness_measured=meas)
            self.assertTrue(o["next"][0].startswith("the e-text first: compare (witness_first.py)"), o["next"])
            self.assertIn("; measured: %s, not yet confirmed: python scripts\\witness_first.py --confirm N; the scan: "
                          % meas, o["why"])
        o = self.decide(witnessed="N__w_gretil", witness_measured="unsure")
        self.assertIn("; measured: unsure, not yet confirmed: python scripts\\witness_first.py --confirm N --as adopt; ",
                      o["why"], "witness_first.py refuses a bare --confirm of an unsure one")
        d = Path(tempfile.mkdtemp())
        try:
            (d / "w.json").write_text("not json", encoding="utf-8")
            self.assertEqual(TP.measured(d / "w.json"), {})
            self.assertEqual(TP.confirmed(d / "none.jsonl"), {})
            jsonl(d / "c.jsonl", {"doc": "N", "key": "adopt"}, {"doc": "N", "key": None})
            self.assertEqual(TP.confirmed(d / "c.jsonl"), {}, "null: unconfirmed")
        finally:
            shutil.rmtree(str(d), ignore_errors=True)

    def test_a_witness_is_asked_for_its_english_only(self):
        w = "translate it: Finish EN in the Library (Hindi is not required for a witness, 11 Dec)"
        o = TP.decide(TPT.facts(doc="B__w_gretil", state="witness", of="B", passages=800, english=0, vision_pct=0.0,
                                level="-"), TPT.PR)
        self.assertEqual(o["next"][0], w)
        o = TP.decide(TPT.facts(doc="B__w_gretil", state="witness", of="B", passages=800, english=800, hindi=0,
                                vision_pct=0.0, level="-"), TPT.PR)
        self.assertTrue(o["next"][0].startswith("translate it: its English is in; Add Hindi in the Library only if you "
                                                "want it (Hindi is not required"), o["next"])
        o = TP.decide(TPT.facts(doc="X__w_gretil", vision_pct=100.0, level="-", english=10), TPT.PR)
        self.assertEqual((o["path"], o["next"][-1]), ("translate", w))
        o = TP.decide(TPT.facts(doc="Y__w_gretil", state="in_repair", vision_pct=100.0, level="-", english=10), TPT.PR)
        self.assertEqual(o["next"][0], w)
        for st in (None, "in_repair"):   # a scan as before
            o = TP.decide(TPT.facts(doc="T", state=st, vision_pct=100.0, level="-", english=10), TPT.PR)
            self.assertIn("translate it: Finish EN and Add Hindi in the Library", o["next"])

    def test_other_paths_unchanged(self):
        f = TPT.facts(doc="S", passages=16, english=16, pdfs=13, raw_pages=13, vision_pages=13, merged_pages=13,
                      merged_complete=True, db_pages=13, changed=13, changed_en=16, changed_say=True)
        self.assertEqual(TP.decide(dict(f, witnessed="S__w_gretil"), TPT.PR), TP.decide(f, TPT.PR))
        f = TPT.facts(vision_pct=100.0, level="-", english=10)
        self.assertEqual(TP.decide(dict(f, witnessed="T__w_gretil"), TPT.PR)["path"], "translate")

    def test_the_chart_reads_its_files_beside_the_register(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            db = t / "c.db"
            con, _ids = TPT.make_db(db, {"Ts": ("tesseract", {pg: TPT.verses(2, pg, TPT.JUNK) for pg in (1, 2, 3)}),
                                         "Ts__w_gretil": ("etext", {1: TPT.verses(2, 1)})})
            con.close()
            for sub in ("inbox", "raw", "vision", "merged", "work", "desk"):
                (t / sub).mkdir()
            for pg in (1, 2, 3):
                (t / "inbox" / ("Ts_%04d.pdf" % pg)).write_bytes(b"%PDF-1.4\n")
                (t / "raw" / ("Ts_%04d.jsonl" % pg)).write_text(json.dumps({"text": "x"}) + "\n", encoding="utf-8")
            jsonl(t / "v.jsonl", {"doc": "Ts__w_gretil", "status": "witness", "of": "Ts"})
            jsonl(t / "witnesses.jsonl", {"doc": "Ts", "witness": "Ts__w_gretil"})
            argv = [S / "text_path.py", "--db", db, "--inbox", t / "inbox", "--raw", t / "raw", "--vision-dir",
                    t / "vision", "--merged-dir", t / "merged", "--work", t / "work", "--verdicts", t / "v.jsonl",
                    "--source-desk", t / "desk"]
            before = db.read_bytes()
            rc, out = run(argv + ["--out", t / "p.json"], t)
            self.assertEqual(rc, 0, out)
            self.assertEqual(db.read_bytes(), before, "read-only")
            got = {x["doc"]: x for x in json.loads((t / "p.json").read_text(encoding="utf-8"))["texts"]}
            jsonl(t / "witness_confirmed.jsonl", {"doc": "Ts", "witness": "Ts__w_gretil", "key": "scan", "by": "owner"})
            rc, out = run(argv + ["--out", t / "p2.json"], t)
            self.assertEqual(rc, 0, out)
            ts2 = {x["doc"]: x for x in json.loads((t / "p2.json").read_text(encoding="utf-8"))["texts"]}["Ts"]
        ts = got["Ts"]
        self.assertEqual(ts["path"], "repair")
        self.assertTrue(ts["next"][0].startswith("the e-text first: compare (witness_first.py)"), ts["next"])
        self.assertIn("no decision yet", ts["why"])
        self.assertEqual(ts["etext_first"]["witness"], "Ts__w_gretil")
        self.assertTrue(ts["etext_first"]["repair"][0].startswith("python scripts\\repair_text.py --doc Ts --repair"))
        self.assertTrue(any("--repair --max-usd" in x for x in ts["also"]), ts["also"])
        self.assertEqual(ts["facts"]["witnessed"], "Ts__w_gretil")
        self.assertEqual(got["Ts__w_gretil"]["path"], "in_repair", "the witness's own row as before")
        self.assertFalse([x for x in got["Ts__w_gretil"]["next"] if "Add Hindi" in x], got["Ts__w_gretil"]["next"])
        self.assertEqual((ts2["path"], ts2["facts"]["witness_confirmed"]), ("repair", "scan"))
        self.assertTrue(ts2["next"][0].startswith("python scripts\\repair_text.py --doc Ts --repair"), ts2["next"])


# ---- 3. repair_text.py --release --------------------------------------------------------------------------------
class TheRelease(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        for d in ("inbox", "data/raw"):
            (t / d).mkdir(parents=True)
        self.db = t / "data" / "context.db"
        con = sqlite3.connect(str(self.db))
        con.executescript(
            "CREATE TABLE docs(id INTEGER PRIMARY KEY, code TEXT);"
            "CREATE TABLE passages(id INTEGER PRIMARY KEY, doc_id INT, page_no INT, idx INT, text TEXT, translation TEXT,"
            " text_type TEXT, quality_score REAL, ocr_engine TEXT);"
            "CREATE TABLE translations_l10n(id INTEGER PRIMARY KEY, passage_id INT, lang TEXT, translation TEXT);")
        con.executemany("INSERT INTO docs VALUES(?,?)", [(1, "M"), (2, "M__w_gretil"), (3, "Q__w_gretil")])
        for pg in range(1, 11):
            for did, tr in ((1, "English"), (2, "English"), (3, "")):
                con.execute("INSERT INTO passages(doc_id,page_no,idx,text,translation,text_type,quality_score,ocr_engine) "
                            "VALUES(?,?,1,?,?,'mula',0.95,'etext:gretil')", (did, pg, DEVA, tr))
        con.commit(); con.close()
        self.reg = t / "data" / "source_verdicts.jsonl"
        self.reg.write_text("".join(json.dumps(r) + "\n" for r in (
            {"doc": "M__w_gretil", "status": "witness", "of": "M"}, {"doc": "Q__w_gretil", "status": "witness", "of": "Q"},
            {"doc": "M", "status": "in_repair", "en_before": 0, "hi_before": 0})), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def tool(self, *args):
        t = self.t
        base = ["--db", str(self.db), "--inbox", str(t / "inbox"), "--raw", str(t / "data/raw"),
                "--vision-dir", str(t / "data/raw_vision"), "--merged-dir", str(t / "data/raw_merged"),
                "--work", str(t / "data/ocr_consensus"), "--verdicts", str(self.reg),
                "--judged-dir", str(t / "data/source_judged")]
        code = ("import sys; import importlib.util as u; s=u.spec_from_file_location('rt', %r); m=u.module_from_spec(s); "
                "s.loader.exec_module(m); m.ROOT=__import__('pathlib').Path(%r); sys.exit(m.main(%r))"
                % (str(S / "repair_text.py"), str(t), base + list(args)))
        return run(["-c", code], t)

    def last(self):
        return json.loads(self.reg.read_text(encoding="utf-8").splitlines()[-1])

    def test_a_witness_needs_no_hindi(self):
        rc, out = self.tool("--doc", "M__w_gretil", "--release")
        self.assertEqual(rc, 0, out)
        self.assertIn("GRETIL_FIRST_P0_2026_12_11: the release rule: an e-text witness: English on 95% of 9 passages; "
                      "Hindi is not required (the owner, 11 Dec)", out)
        self.assertEqual((self.last()["doc"], self.last()["status"]), ("M__w_gretil", "released"))

    def test_a_witness_still_needs_its_english(self):
        rc, out = self.tool("--doc", "Q__w_gretil", "--release")
        self.assertEqual(rc, 1, out)
        self.assertIn("the release rule: an e-text witness", out)
        self.assertIn("not yet: English 0 of 10", out)
        self.assertIn("NEXT: translate it: Finish EN in the Library", out)
        self.assertEqual(self.last()["status"], "in_repair")

    def test_a_scan_as_before(self):
        rc, out = self.tool("--doc", "M", "--release")
        self.assertEqual(rc, 1, out)
        self.assertIn("GRETIL_FIRST_P0_2026_12_11: the release rule: a scan: English on 95% of 9 passages and Hindi on "
                      "95% of 8", out)
        self.assertIn("not yet: English 10 of 10 passages (it had 0), Hindi 0", out)
        self.assertIn("NEXT: translate it: Finish EN and Add Hindi in the Library", out)
        rc, out = self.tool("--doc", "M", "--release", "--force")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("the release rule", out, "--force: no rule applied, as before")


# ---- 4. translate_passages.py: one translation per text ---------------------------------------------------------
class TheOneTranslation(unittest.TestCase):
    def setUp(self):
        import db_utils
        self.tmp = tempfile.TemporaryDirectory()
        t = self.t = Path(self.tmp.name)
        (t / "inbox").mkdir()
        (t / "v.jsonl").write_text("", encoding="utf-8")
        self.db = t / "c.db"
        con = sqlite3.connect(str(self.db))
        db_utils.ensure_schema(con)
        db_utils.migrate_schema(con)
        docs = {"G": 3, "G__w_gretil": 4, "H": 2, "K__w_gretil": 2, "Gx": 2}
        for i, (code, n) in enumerate(docs.items(), 1):
            con.execute("INSERT INTO docs(id, code, category) VALUES(?, ?, 'smriti')", (i, code))
            for k in range(n):
                con.execute("INSERT INTO passages(doc_id, page_no, idx, text, text_type, quality_score, translation) "
                            "VALUES(?, ?, 1, ?, 'mula', 0.95, ?)", (i, k + 1, DEVA, "English" if code == "G" else ""))
        con.commit()
        self.con = con

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def say(self, doc, lang="en", confirmed=None, measured=None):
        import translate_passages as tp
        return tp._one_translation(self.con, doc, lang, confirmed or {}, measured or {})

    def english(self, doc):
        self.con.execute("UPDATE passages SET translation = 'English' WHERE doc_id = (SELECT id FROM docs WHERE code = ?)",
                         (doc,))
        self.con.commit()

    def test_the_rule(self):
        m = self.say("G__w_gretil")
        self.assertTrue(m.startswith("REFUSING (GRETIL_FIRST_P0_2026_12_11): one translation per text"), m)
        self.assertIn("G__w_gretil is the e-text witness of the scan G; G has English on 3 of its 3 passages; "
                      "G__w_gretil has English on 0 of 4. The decision: no decision yet: compare first (below), then "
                      "confirm on /witness-first. Nothing was sent.", m)
        self.assertIn("python scripts\\witness_first.py --doc G ", m)
        self.assertIn("python scripts\\translate_passages.py --doc G__w_gretil --both", m)
        self.assertIsNone(self.say("G"), "its witness has no English: the scan may be translated")
        self.assertIsNone(self.say("Gx"), "G's witness only, not a text whose name begins with G")
        self.assertIsNone(self.say("H"), "no witness")
        self.assertIsNone(self.say("K__w_gretil"), "its scan is not in the database")
        self.english("G__w_gretil")
        m = self.say("G")
        self.assertIn("G is the scan of the e-text witness G__w_gretil; G__w_gretil has English on 4 of its 4", m)

    def test_the_owners_confirmed_decision(self):
        adopt = {"G": {"key": "adopt", "witness": "G__w_gretil"}}
        self.assertIsNone(self.say("G__w_gretil", confirmed=adopt), "adopted: the witness is the copy to translate now")
        self.assertIsNone(self.say("G__w_gretil", "hi", confirmed=adopt))
        m = self.say("G__w_gretil", confirmed={"G": {"key": "adopt", "witness": "G__w_etext"}})
        self.assertIn("The decision: confirmed: adopt (G__w_etext).", m or "", "another witness adopted")
        m = self.say("G__w_gretil", measured={"G__w_gretil": "adopt"})
        self.assertIn("The decision: measured: adopt, not yet confirmed: python scripts\\witness_first.py --confirm G.",
                      m or "", "measured only: refused, and said")
        self.assertIn("confirmed: scan", self.say("G__w_gretil", confirmed={"G": {"key": "scan", "witness": ""}}) or "")
        self.assertIn("measured: unsure, not yet confirmed: python scripts\\witness_first.py --confirm G --as adopt.",
                      self.say("G__w_gretil", measured={"G__w_gretil": "unsure"}) or "")
        self.english("G__w_gretil")
        self.assertIsNone(self.say("G", confirmed={"G": {"key": "scan", "witness": "G__w_gretil"}}),
                          "kept as the base: the scan may be translated")
        self.assertIn("The decision: confirmed: adopt (G__w_gretil)", self.say("G", confirmed=adopt) or "")
        self.assertIn("measured: scan, not yet confirmed: python scripts\\witness_first.py --confirm G.",
                      self.say("G", measured={"G": "scan"}) or "")
        self.assertIn("measured: adopt, not yet confirmed: python scripts\\witness_first.py --confirm G --as scan.",
                      self.say("G", measured={"G": "adopt"}) or "", "the command that lets this copy through")
        import translate_passages as tp
        c = self.t / "wc.jsonl"
        self.assertEqual(tp._witness_confirmed(c), {})
        jsonl(c, {"doc": "G", "witness": "G__w_gretil", "key": "adopt", "by": "owner"})
        self.assertEqual(tp._witness_confirmed(c), adopt)
        jsonl(c, {"doc": "G", "witness": "G__w_gretil", "key": "adopt"}, {"doc": "G", "witness": "G__w_gretil", "key": None})
        self.assertEqual(tp._witness_confirmed(c), {}, "the latest line: unconfirmed")
        d = self.t / "wd.json"
        d.write_text(json.dumps({"texts": [{"doc": "G", "witness": "G__w_gretil", "key": "adopt"}]}), encoding="utf-8")
        self.assertEqual(tp._witness_measured(d), {"G": "adopt", "G__w_gretil": "adopt"})
        d.write_text("[]", encoding="utf-8")
        self.assertEqual(tp._witness_measured(d), {})

    def test_hindi(self):
        m = self.say("G__w_gretil", "hi")
        self.assertIn("--lang hi --both", m or "", "the scan has the English and the witness none")
        self.english("G__w_gretil")
        self.assertIsNone(self.say("G__w_gretil", "hi"), "both have English (the Gandharva Veda): the Hindi of one")
        pid = self.con.execute("SELECT p.id FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = 'G'").fetchone()[0]
        self.con.execute("INSERT INTO translations_l10n(passage_id, lang, translation) VALUES(?, 'hi', 'Hindi')", (pid,))
        self.con.commit()
        self.assertIn("hi on 1", self.say("G__w_gretil", "hi") or "")

    def cli(self, *extra, env=None):
        t = self.t
        argv = [S / "translate_passages.py", "--db", self.db, "--progress", t / "p.json", "--config", t / "c.json",
                "--engine", "none:none"] + list(extra)
        return run(argv, t, dict({"SA_SOURCE_VERDICTS": str(t / "v.jsonl"), "SA_INBOX_DIR": str(t / "inbox"),
                                  "SA_INCLUDE_ELSEWHERE": "1",   # TRANSLATED_ELSEWHERE_2026_12_11 came after: the text-level rule
                                  "SA_WITNESS_CONFIRMED": str(t / "wc.jsonl"), "SA_WITNESS_DECISIONS": str(t / "wd.json")},
                                 **(env or {})))

    def test_the_cli_refuses_before_any_call_unless_both(self):
        self.english("G__w_gretil")   # both translated: a run that goes on finds nothing to send
        rc, out = self.cli("--doc", "G__w_gretil")
        self.assertEqual(rc, 4, out)
        self.assertIn("REFUSING (GRETIL_FIRST_P0_2026_12_11)", out)
        self.assertNotIn("todo=", out)
        rc, out = self.cli("--doc", "G", "--lang", "hi")
        self.assertEqual(rc, 0, out)   # G has English and G__w_gretil has no Hindi: the Hindi of one, nothing to send here
        for extra, env in ((["--both"], None), ([], {"SA_ALLOW_BOTH": "1"})):
            rc, out = self.cli("--doc", "G__w_gretil", "--until-page", "0", *extra, env=env)
            self.assertEqual(rc, 0, out)
            self.assertNotIn("REFUSING", out)
            self.assertIn("[NOTHING]", out)
        jsonl(self.t / "wc.jsonl", {"doc": "G", "witness": "G__w_gretil", "key": "adopt", "by": "owner"})
        rc, out = self.cli("--doc", "G__w_gretil", "--until-page", "0")
        self.assertEqual(rc, 0, out)   # adopted by the owner (its file read): not refused, nothing to send
        self.assertNotIn("REFUSING", out)
        rc, out = self.cli("--doc", "G")
        self.assertEqual(rc, 4, out)
        self.assertIn("The decision: confirmed: adopt (G__w_gretil)", out)
        jsonl(self.t / "wc.jsonl", {"doc": "G", "witness": "G__w_gretil", "key": None})
        (self.t / "wd.json").write_text(json.dumps({"texts": [{"doc": "G", "witness": "G__w_gretil", "key": "adopt"}]}),
                                        encoding="utf-8")
        rc, out = self.cli("--doc", "G__w_gretil", "--until-page", "0")
        self.assertEqual(rc, 4, out)
        self.assertIn("measured: adopt, not yet confirmed: python scripts\\witness_first.py --confirm G", out)


# ---- the files and the patcher ----------------------------------------------------------------------------------
class TheFiles(unittest.TestCase):
    def test_ascii_and_mark(self):
        for p in (S / "repair_auto.py", S / "text_path.py", S / "repair_text.py", Path(__file__)):
            b = p.read_bytes()
            self.assertTrue(all(x < 128 for x in b), p.name)
            self.assertIn(MARK.encode(), b, p.name)
        b = (S / "translate_passages.py").read_bytes()   # utf-8 before this patch; its new lines are ASCII
        self.assertIn(MARK.encode(), b)
        for line in b.decode("utf-8").splitlines():
            if MARK in line or "_one_translation" in line or "SA_ALLOW_BOTH" in line:
                self.assertTrue(all(ord(c) < 128 for c in line), line)
        self.assertIn(b"--include-witnessed", (S / "repair_auto.py").read_bytes())
        self.assertIn(b'"--both"', b)


class ThePatcher(unittest.TestCase):
    def patcher(self):
        for p in (S / PATCHER, REPO / "patches" / PATCHER):
            if p.exists():
                return p
        self.skipTest("the patcher is not in scripts\\ or patches\\")

    def test_ascii_and_replay(self):
        pat = self.patcher()
        self.assertTrue(all(x < 128 for x in pat.read_bytes()))
        P = load("patch_gretil_first_p0", pat)
        self.assertEqual(P.MARK, MARK)
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            for f in P.FILES:
                (t / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO / f, t / f)
            rc, out = run([pat], t)
            self.assertEqual(rc, 0, out); self.assertIn("Nothing to do", out)
            baks = {f: sorted(glob.glob(str(REPO / f) + ".bak_%s_*" % P.TAG)) for f in P.FILES}
            if not all(baks.values()):
                return   # applied by hand, or not yet: the replay above is the test
            for f in P.FILES:
                shutil.copy2(baks[f][0], t / f)
            rc, out = run([pat, "--check"], t)
            self.assertEqual(rc, 0, out); self.assertIn("CHECK OK", out)
            rc, out = run([pat], t)
            self.assertEqual(rc, 0, out)
            for f in P.FILES:
                # a later patch of the same file leaves its own backup: the first of them is this patch's result
                later = [b for b in sorted(glob.glob(str(REPO / f) + ".bak_*"))
                         if MARK.encode() in Path(b).read_bytes()]
                want = Path(later[0]) if later else REPO / f
                self.assertEqual((t / f).read_bytes(), want.read_bytes(), f)
            rc, out = run([pat], t)
            self.assertIn("Nothing to do", out)


if __name__ == "__main__":
    unittest.main()
