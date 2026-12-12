# -*- coding: ascii -*-
"""DESK_GENEALOGY_2026_12_12: the desk's /genealogy page (read only: the alignment, data/vamsa_read/aligned.json; our
findings, data/vamsa_findings/<dynasty>.json, with the approved ones index_sync.py holds back; the sync, from the
scheduled task's log), its three free runs (POST /api/genealogy/run: vamsa_align.py, vamsa_findings.py --report,
index_sync.py --dynasty-works every, as desk jobs, whatever else the body says), the runs kept with their time, and the
link in the nav. Temp files only; no database, no network, nothing launched (launch is stubbed)."""
import contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, threading, time, types, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))
MARK = "DESK_GENEALOGY_2026_12_12"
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


def gen(g, status, name, cells):
    return {"gen": g, "status": status, "name": name, "n": len(cells),
            "cells": {w: {"name": n, "ref": r, "words": "w %s" % n} for w, (n, r) in cells.items()}}


EVIL_T = '<script>alert(1)</script> the line of "x"'
EVIL_A = "Ev<i>l & co"
EVIL_F = "A finding <img src=x onerror=alert(2)> in our words."
IKS, VIK, KUK = "Ik\u1e63v\u0101ku", "Vikuk\u1e63i", "Kuk\u1e63i"
KURU = [gen(1, "agree", "Kuru", {"matsya": ("Kuru", "M 50.20"), "vip4": ("Kuru", "V 4.19.1"), "hv": ("Kuru", "HV 23.1")}),
        gen(2, "agree", "Parikshit", {"matsya": ("Parikshit", "M 50.21"), "vip4": ("Parikshit", "V 4.19.2")}),
        gen(3, "most", "Janamejaya", {"matsya": ("Janamejaya", "M 50.22"), "vip4": ("Janamejaya", "V 4.19.3"),
                                      "hv": ("Jahnu", "HV 23.3")}),
        gen(4, "differ", "Suratha", {"matsya": ("Suratha", "M 50.23"), "hv": ("Vidura", "HV 23.4")})]
SOLAR = [gen(1, "agree", IKS, {"ram1": (IKS, "R 1.70.20"), "bhp9": (IKS, "BhP 9.6.4")}),
         gen(2, "most", VIK, {"ram1": (KUK, "R 1.70.21"), "bhp9": (VIK, "BhP 9.6.6"), "vip4": (VIK, "V 4.2.11")}),
         gen(3, "one", "Bana", {"ram1": ("Bana", "R 1.70.22")})]
SOLAR_THEN = json.loads(json.dumps(SOLAR))
SOLAR_THEN[1]["status"] = "agree"   # read when generation 2 agreed: the finding citing g:2 is held back now
EVIL = [gen(1, "agree", EVIL_A, {"x<y>": (EVIL_A, "<ref>")}), gen(2, "one", "B<b>", {"x<y>": ("B<b>", "R&D")})]
YADU = [gen(1, "agree", "Yadu", {"hv": ("Yadu", "HV 33.1"), "vip4": ("Yadu", "V 4.11.1")}),
        gen(2, "one", "Kroshtu", {"hv": ("Kroshtu", "HV 33.2")})]
MAGADHA = [gen(1, "one", "Brhadratha", {"hv": ("Brhadratha", "HV 32.1")})]
ALIGNED = {"mark": "VAMSA_ALIGN_2026_11_17", "at": "2026-12-11T16:58:10", "same": 0.82, "dynasties": [
    {"slug": "kuru", "anchor": "Kuru", "father": "Samvarana", "title": "the Kurus from Kuru", "order": ["matsya", "vip4", "hv"],
     "counts": {"agree": 2, "most": 1, "differ": 1, "one": 0, "share_agree": 0.5}, "rows": KURU},
    {"slug": "solar", "anchor": IKS, "father": "Manu", "title": "the solar line from " + IKS,
     "order": ["ram1", "bhp9", "vip4"], "rows": SOLAR},   # no counts: counted from the rows
    {"slug": "evil", "anchor": EVIL_A, "father": "<u>F</u>", "title": EVIL_T, "order": ["x<y>"],
     "counts": {"agree": 1, "most": 0, "differ": 0, "one": 1}, "rows": EVIL},
    {"slug": "yadu", "anchor": "Yadu", "father": "Yayati", "title": "the Yadavas from Yadu", "order": ["hv", "vip4"],
     "counts": {"agree": 1, "most": 0, "differ": 0, "one": 1}, "rows": YADU},
    {"slug": "magadha", "anchor": "Brhadratha", "father": "Vasu", "title": "the Barhadrathas", "order": ["hv"],
     "counts": {"agree": 0, "most": 0, "differ": 0, "one": 1}, "rows": MAGADHA}]}


def finding(n, status, text, cites, problems=(), warnings=(), at=""):
    f = {"n": n, "kind": "agreement" if n % 2 else "disagreement", "text": text, "cites": list(cites),
         "problems": list(problems), "warnings": list(warnings), "status": status}
    if at:
        f["reviewed_at"] = at
    return f


def readings():
    import vamsa_findings as vf
    return {
        "kuru": {"dynasty": "kuru", "at": "2026-11-19T12:53:05", "aligned_at": "2026-11-17T23:34:37",
                 "model": "claude-sonnet-5-5", "prompt_version": "vamsa-findings-v2", "cost_usd": 0.0214,
                 "pinned": {"at": "2026-12-11T14:14:11", "by": "the alignment before the reading"},
                 "gens": vf.gens_of({"rows": KURU}), "findings": [
                     finding(1, "approved", "Kuru is the son of Samvarana in three texts.", ["g:1", "v:matsya:M 50.20"],
                             at="2026-11-19T15:18:23"),
                     finding(2, "proposed", "The texts part after Janamejaya: Jahnu in the Harivamsa.\nA second line.",
                             ["g:3", "v:hv:HV 23.3", "r:phai1923:19:5"], warnings=["names the kurma but cites none"]),
                     finding(3, "dropped", "A dropped one.", ["g:4"], at="2026-11-19T15:18:23"),
                     finding(4, "refused", "A refused one.", ["q:9"], problems=["cites q:9, which is not in the pack"])]},
        "solar": {"dynasty": "solar", "at": "2026-12-11T17:39:49", "aligned_at": "2026-12-11T16:58:10",
                  "model": "claude-sonnet-5-5", "prompt_version": "vamsa-findings-v3", "cost_usd": 0.0277,
                  "gens": vf.gens_of({"rows": SOLAR_THEN}), "findings": [
                      finding(1, "approved", "The texts agree that %s was %s's son." % (VIK, IKS),
                              ["g:2", "v:bhp9:BhP 9.6.6"], at="2026-12-11T18:36:51"),
                      finding(2, "approved", "%s son of Manu." % IKS, ["g:1"], at="2026-12-11T18:36:51")]},
        "yadu": {"dynasty": "yadu", "at": "2026-11-19T12:52:19", "model": "m", "prompt_version": "vamsa-findings-v2",
                 "findings": [finding(1, "approved", "Yadu's line.", ["g:1"], at="2026-11-19T15:18:23")]},
        "evil": {"dynasty": "evil", "at": "2026-12-11T17:00:00", "aligned_at": "2026-12-10T10:00:00",
                 "model": "<script>m</script>", "prompt_version": "<b>v</b>", "cost_usd": "abc",
                 "gens": vf.gens_of({"rows": EVIL}),
                 "findings": [dict(finding(1, "approved", EVIL_F, ["<img src=x onerror=alert(3)>"]), kind="<b>k</b>")]},
        "kroshtu": {"dynasty": "kroshtu", "at": "2026-11-19T12:52:34", "findings": []}}   # not in the alignment


def log_bytes(held_evil=True):
    L = [b"[2026-12-11 14:31:53] TICK - corpus mirror (user=dhruv)",
         b"[  0:00] asking the mirror what it holds (edge) ...",
         b"[2026-12-11 14:32:47] DONE - corpus media rc=0 2s",
         b"index_sync.py  INDEX_SITE_2026_10_25  APPLY",
         b"  held back: solar finding 5: g:9 (M-\xfcndh-\xfct-\xfc) was most, now differ",
         b"built in 8.9 s: texts 12 (0.0 MB), vamsas 10 (0.1 MB), meta 1 (0.0 MB)",
         b"VERDICT: sent 0 row(s) (0 changed), deleted 0; the site's genealogies equal the desk's (10 tables)",
         b"NEXT: open /corpus/genealogies on the site (signed in)",
         b"ALSO: 1 of our findings are held back (solar): what they cite stands elsewhere in the alignment now",
         b"[2026-12-11 14:33:02] DONE - index genealogies rc=0 15s",
         b"[2026-12-12 06:31:54] TICK - corpus mirror (user=dhruv)",
         b"[2026-12-12 06:32:25] DONE - corpus media rc=0 2s",
         b"index_sync.py  INDEX_SITE_2026_10_25  APPLY",
         b"built in 9.6 s: texts 12 (0.0 MB)",
         b"  steps      here  10839, there  10839: 117 to send, 0 to delete",
         b"  statements here  22021, there  22021: 611 to send, 0 to delete",
         b"VERDICT: sent 728 row(s) (728 changed), deleted 0; the site's genealogies equal the desk's (10 tables)",
         b"NEXT: open /corpus/genealogies on the site (signed in)",
         b"[2026-12-12 06:32:46] DONE - index genealogies rc=0 21s",
         b"[2026-12-12 08:31:54] TICK - corpus mirror (user=dhruv)",
         b"[2026-12-12 08:32:57] DONE - corpus media rc=0 2s",
         b"index_sync.py  INDEX_SITE_2026_10_25  APPLY"]
    if held_evil:
        L += [b"  held back: <script>alert(9)</script> finding 1: x<b>y</b>",
              b"  held back: solar finding 5: g:9 (M-\xfcndh-\xfct-\xfc) was most, now differ"]
    L += [b"built in 16.0 s: texts 12 (0.0 MB)",
          b"VERDICT: sent 0 row(s) (0 changed), deleted 0; the site's genealogies equal the desk's (10 tables)",
          b"NEXT: open /corpus/genealogies on the site (signed in)",
          b"[2026-12-12 08:33:20] DONE - index genealogies rc=0 23s"]
    return b"\r\n".join(L) + b"\r\n"


PLAN_OUT = "\n".join([
    "index_sync.py  INDEX_SITE_2026_10_25  PLAN (nothing sent)",
    "  held back: solar finding 1: g:2 (%s) was agree, now most" % VIK,
    "built in 9.0 s: texts 12 (0.0 MB), vamsas 10 (0.1 MB)",
    "  vamsas     here     10, there     10: 1 to send, 0 to delete",
    "VERDICT: the plan: 1 row(s) to send or delete",
    "NEXT: python scripts\\index_sync.py --apply",
    "ALSO: 1 of our findings are held back (solar): what they cite stands elsewhere in the alignment now"])

NAMES = ("GEN_ALIGNED_FILE", "GEN_FINDINGS_DIR", "GEN_RUNS_FILE", "GEN_MIRROR_LOG")


@unittest.skipUnless(APPLIED and HAVE_FLASK, "the dashboard without DESK_GENEALOGY_2026_12_12, or no flask")
class TheGenealogyDesk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load("dashboard_gn", SCRIPTS / "dashboard.py")

    def setUp(self):
        d = self.d
        self.td = Path(tempfile.mkdtemp())
        self.old = {k: getattr(d, k) for k in NAMES}
        for k in NAMES:
            setattr(d, k, self.td / ("missing_" + k.lower()))

    def tearDown(self):
        for k, v in self.old.items():
            setattr(self.d, k, v)
        shutil.rmtree(str(self.td), ignore_errors=True)

    def files(self, log=True, held_evil=True, rd=None):
        d, td = self.d, self.td
        d.GEN_ALIGNED_FILE = td / "vamsa_read" / "aligned.json"
        d.GEN_ALIGNED_FILE.parent.mkdir(parents=True, exist_ok=True)
        d.GEN_ALIGNED_FILE.write_text(json.dumps(ALIGNED, ensure_ascii=False), encoding="utf-8")
        d.GEN_FINDINGS_DIR = td / "vamsa_findings"
        d.GEN_FINDINGS_DIR.mkdir(parents=True, exist_ok=True)
        for k, v in (rd or readings()).items():
            (d.GEN_FINDINGS_DIR / ("%s.json" % k)).write_text(json.dumps(v, ensure_ascii=False, indent=1),
                                                              encoding="utf-8")
        if log:
            d.GEN_MIRROR_LOG = td / "corpus_mirror_log.txt"
            d.GEN_MIRROR_LOG.write_bytes(b"x" * 300 + b"\r\n" + log_bytes(held_evil))
        d.GEN_RUNS_FILE = td / "genealogy_runs.json"

    def get(self, path="/genealogy", **kw):
        r = self.d.app.test_client().get(path, **kw)
        return r.status_code, r.get_data(as_text=True)

    def test_nothing_there_yet(self):
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("<title>The genealogy desk</title>", h)
        self.assertIn("The alignment cannot be shown: data\\vamsa_read\\aligned.json is not here", h)
        self.assertIn("0 approved (none held back: all 0 go to the site), 0 proposed, 0 dropped, 0 refused; 0 of 0 "
                      "dynasties read", h)
        self.assertIn("The log is not here: no run of the sync can be shown from it", h)
        self.assertIn('<span class="btcopy">python scripts\\index_sync.py --dynasty-works every</span>', h)
        self.assertIn("index_sync.py keeps no record of its own runs", h)
        for step, label in (("align", "Align again (free)"), ("findings", "Findings report (free)"),
                            ("sync", "Sync plan (free)")):
            self.assertIn('onclick="gnRun(\'%s\', this)">%s</button>' % (step, label), h)
            self.assertIn("%s has not been run from this page yet." % label, h)
        for cmd in ("python scripts\\vamsa_align.py", "python scripts\\vamsa_findings.py --report",
                    "python scripts\\vamsa_findings.py --approve DYNASTY:N --drop DYNASTY:N",
                    "python scripts\\index_sync.py --dynasty-works every --apply"):
            self.assertIn('<span class="btcopy">%s</span>' % cmd, h)
        self.assertNotIn("could not be drawn", h)

    def test_the_page_reads_all_of_it(self):
        self.files()
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertNotIn("could not be drawn", h)
        # (1) the alignment: the totals line, each dynasty's counts, its time, its link and command
        self.assertIn("5 dynasties aligned: 5 generations agree, 2 mostly, 1 differ, 4 in one work only (12 generations)",
                      h)
        self.assertIn("<b>4</b>", h)
        self.assertIn("<td>2</td><td>1</td><td>1</td><td>0</td>", h)   # kuru: its counts as the file has them
        self.assertIn("<td>1</td><td>1</td><td>0</td><td>1</td>", h)   # solar: counted from its rows
        self.assertIn("Aligned at <b>2026-12-11 16:58:10 (", h)
        self.assertIn('<a href="/vamsa?name=Kuru"', h)
        self.assertIn('<a href="/vamsa?name=Ik%E1%B9%A3v%C4%81ku"', h)
        self.assertIn("python scripts\\vamsa_align.py --anchor solar</span>", h)
        self.assertIn("the Kurus from Kuru: the 4 generations", h)
        self.assertIn("ram1 <b>%s</b>" % KUK, h)
        # (2) the findings: the totals, each status, the held and why, the decisions to copy, the guard
        self.assertIn("5 approved (2 held back from the site, 3 go to it), 1 proposed, 1 dropped, 1 refused; 4 of 5 "
                      "dynasties read", h)
        self.assertIn("g:2 (%s) was agree, now most" % VIK, h)
        self.assertIn("read 2026-11-19T12:52:19, before the alignment of 2026-12-11T16:58:10, its generations not kept", h)
        self.assertEqual(h.count("held back from the site</span>"), 2)
        for cmd in ("--approve kuru:2", "--drop kuru:2", "--approve kuru:3", "--drop kuru:1", "--drop solar:1"):
            self.assertIn('<span class="btcopy">python scripts\\vamsa_findings.py %s</span>' % cmd, h)
        self.assertNotIn("--approve kuru:4", h, "a refused finding cannot be approved")
        self.assertNotIn("--approve kuru:1<", h)
        self.assertIn("refused: it cannot be approved", h)
        self.assertIn("refused by the checks: cites q:9, which is not in the pack", h)
        self.assertIn("look before approving: names the kurma but cites none", h)
        self.assertIn("The texts part after Janamejaya: Jahnu in the Harivamsa.</div>", h, "the first line")
        self.assertIn("python scripts\\vamsa_findings.py --dynasty solar --again --replace-approved --yes", h)
        self.assertNotIn("--dynasty kuru --again", h, "no paid read offered where nothing is held")
        self.assertIn("Read 2026-12-11 17:39:49 (vamsa-findings-v3, claude-sonnet-5-5, $0.0277) against the alignment of "
                      "2026-12-11 16:58:10 (the current one).", h)
        self.assertIn("an earlier one: its generations kept (pinned 2026-12-11 14:14:11, by the alignment before the "
                      "reading)", h)
        self.assertIn("against the alignment of 2026-12-10 10:00:00, an earlier one: its generations kept with the "
                      "reading.", h)
        self.assertNotIn("pinned ?", h)
        self.assertIn("Not read yet.</div><span class=\"btcopy\">python scripts\\vamsa_findings.py --dynasty magadha --yes"
                      "</span>", h)
        self.assertIn("Read but not in the alignment (index_sync.py sends the findings of the alignment&#39;s dynasties "
                      "only): kroshtu", h)
        self.assertIn("VAMSA_FINDINGS_KEEP_2026_12_11", h)
        self.assertIn("--replace-approved goes on", h)
        # (3) the sync: the last run, what it sent and held, the site's findings, the runs
        self.assertIn("The last run: <b>ended 2026-12-12 08:33:20 (", h)
        self.assertIn("rc <b>0</b>, 23 s, APPLY (it sends). The next tick about 2026-12-12 10:33", h)
        self.assertIn("Held back: 2 finding(s):", h)
        self.assertIn("steps 117 to send, 0 to delete; statements 611 to send, 0 to delete", h)
        self.assertIn("Names outside ASCII are garbled in this log", h)
        self.assertIn("index_sync.py does not print it, so neither the log nor this page has it", h)
        self.assertIn("nothing has been aligned, read or decided since: the site carries the <b>3</b> approved finding(s) "
                      "the desk sends (2 held back)", h)
        self.assertEqual(h.count('<tr><td><span class="wfnum">2026-12-1'), 3, "the three runs of the log")

    def test_what_changed_since_the_last_run(self):
        rd = readings()
        rd["kuru"]["findings"][2]["reviewed_at"] = "2026-12-12T09:00:00"
        self.files(rd=rd, held_evil=False)
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("since then: kuru: 1 decision(s). The next tick sends what changed", h)
        self.assertIn("<div>Held back: none.</div>", h)
        self.assertNotIn("Names outside ASCII are garbled", h)

    def test_everything_is_escaped(self):
        self.files()
        st, h = self.get()
        self.assertEqual(st, 200)
        for raw in ("<script>alert(1)", "<img src=x", "<script>m</script>", "<b>v</b>", "<b>k</b>", "<u>F</u>",
                    "<script>alert(9)", "x<b>y</b>", "Ev<i>l", "<ref>", "x<y>", "B<b>"):
            self.assertNotIn(raw, h)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; the line of &quot;x&quot;", h)
        self.assertIn("A finding &lt;img src=x onerror=alert(2)&gt; in our words.", h)
        self.assertIn('href="/vamsa?name=Ev%3Ci%3El%20%26%20co"', h)
        self.assertIn("&lt;script&gt;alert(9)&lt;/script&gt; finding 1: x&lt;b&gt;y&lt;/b&gt;", h)
        body = h[h.index('<div class="bt">'):h.index("<script>\n")]
        self.assertNotIn("<script", body)

    def test_missing_and_malformed_files_never_fail_the_page(self):
        d = self.d
        self.files()
        bads = [b"", b"\x00\xff garbage", b"[]", b"null", b"5", b'{"dynasties": 5}', b'{"at": 7, "dynasties": [null, 3, '
                b'{"slug": 7}, {"slug": "../x"}, {"slug": "kuru", "rows": "y", "counts": [1], "order": 5}]}',
                b'{"dynasties": [{"slug": "kuru", "rows": [null, 1, {"gen": [1], "status": ["x"], "cells": [1]}, '
                b'{"gen": 2, "status": "agree", "cells": {"a": 5, "b": {"name": [1]}}}], "counts": {"agree": "x", '
                b'"most": null, "differ": -3, "one": 1e400}}]}',
                b'{"findings": 5, "gens": 3, "at": 7}', b'{"findings": [null, 3, {"n": [1], "status": ["a"], "text": 5, '
                b'"cites": "g:1", "problems": 7}], "gens": [1, "x", {"gen": [2]}], "pinned": 4, "cost_usd": "nan"}',
                b'{"align": 5, "sync": {"out": 5}, "findings": {"out": "x", "as_of": 7}}',
                b'{"sync": {"out": "VERDICT: ok", "as_of": "not a time", "rc": {"a": 1}}}', b"[" * 5000]
        for name in ("GEN_ALIGNED_FILE", "GEN_RUNS_FILE", "kuru", "solar", "GEN_MIRROR_LOG"):
            if name in ("kuru", "solar"):
                p, keep = d.GEN_FINDINGS_DIR / ("%s.json" % name), None
                keep = p.read_bytes()
            else:
                keep = getattr(d, name)
                p = self.td / ("bad_" + name.lower())
                setattr(d, name, p)
            for bad in bads + [log_bytes()[:120], b"index_sync.py  X  APPLY\nVERDICT: half"]:
                p.write_bytes(bad)
                st, h = self.get()
                self.assertEqual(st, 200, (name, bad[:60]))
                self.assertNotIn("could not be drawn", h, (name, bad[:60]))
            if name in ("kuru", "solar"):
                p.write_bytes(keep)
            else:
                setattr(d, name, keep)
        d.GEN_FINDINGS_DIR = self.td / "a_file"
        d.GEN_FINDINGS_DIR.write_text("x", encoding="ascii")
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertNotIn("could not be drawn", h)
        d.GEN_MIRROR_LOG = self.td   # a folder, not a file
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("The log cannot be read", h)

    def test_local_only_by_its_own_name(self):
        self.assertEqual(self.get(environ_base={"REMOTE_ADDR": "10.0.0.5"})[0], 403)
        self.assertEqual(self.get(headers={"Host": "evil.example"})[0], 403, "DNS rebinding")
        self.assertEqual(self.get(headers={"Host": "evil.example:5057"}, environ_base={"SERVER_PORT": "5057"})[0], 403)
        self.assertEqual(self.get(base_url="http://127.0.0.1:5057", environ_base={"SERVER_PORT": "5057"})[0], 200)
        self.assertEqual(self.get(headers={"Host": "127.0.0.1:5057"})[0], 403, "another port than its own")
        self.assertEqual(self.get(headers={"Sec-Fetch-Site": "cross-site"})[0], 200, "a link from elsewhere opens it")

    def test_posts_start_only_the_three_free_runs(self):
        d, got, watched = self.d, [], []

        def fake_launch(kind, doc, argv, then=None, mode=""):
            self.assertTrue(d._GN_RUN_LOCK.locked(), "the busy check and the launch under one lock")
            got.append((kind, doc, argv, then, mode))
            return "j%d" % len(got)
        orig, orig_w = d.launch, d._gn_watch
        d.launch, d._gn_watch = fake_launch, lambda jid, step: watched.append((jid, step))
        c = d.app.test_client()
        want = {"align": ([d.script("vamsa_align.py")], "gen_align"),
                "findings": ([d.script("vamsa_findings.py"), "--report"], "gen_findings"),
                "sync": ([d.script("index_sync.py"), "--dynasty-works", "every"], "gen_sync")}
        try:
            bodies = [({"step": "align"}, "align"), ({"step": "findings"}, "findings"), ({"step": "sync"}, "sync"),
                      ({"step": "sync", "args": ["--apply"], "apply": True, "cmd": "del /s *"}, "sync"),
                      ({"step": "findings", "approve": "kuru:1", "drop": "kuru:2", "yes": True}, "findings"),
                      ({"step": "align", "argv": ["--anchor", "x"], "doc": "../x"}, "align")]
            for body, step in bodies:
                r = c.post("/api/genealogy/run", json=body)
                self.assertEqual(r.status_code, 200, body)
                kind, doc, argv, then, mode = got[-1]
                self.assertEqual((kind, doc, mode), ("repair", "genealogy", want[step][1]), body)
                self.assertEqual(list(argv), d.py(*want[step][0]), body)
                self.assertIsNone(then, "kept by its watcher, failed or not")
                self.assertEqual(r.get_json()["job"], "j%d" % len(got))
                for _i in range(200):
                    if len(watched) == len(got):
                        break
                    time.sleep(0.01)
                self.assertEqual(watched[-1], ("j%d" % len(got), step))
            for _k, _d, argv, _t, _m in got:
                for bad in ("--apply", "--yes", "--approve", "--drop", "--again", "--replace-approved", "--submit"):
                    self.assertNotIn(bad, argv)
            n = len(got)
            for body in ({"step": "align --apply"}, {"step": ["align"]}, {"step": "approve"}, {"step": None}, {},
                         {"step": "ALIGN"}, ["align"], "align", 5):
                self.assertEqual(c.post("/api/genealogy/run", json=body).status_code, 400, body)
            for kw in ({"data": "step=align", "content_type": "application/x-www-form-urlencoded"},
                       {"json": {"step": "align"}, "headers": {"Origin": "http://elsewhere.example"}},
                       {"json": {"step": "align"}, "headers": {"Sec-Fetch-Site": "cross-site"}},
                       {"json": {"step": "align"}, "environ_base": {"REMOTE_ADDR": "10.0.0.5"}},
                       {"json": {"step": "align"}, "headers": {"Host": "evil.example:5057",
                                                               "Origin": "http://evil.example:5057",
                                                               "Sec-Fetch-Site": "same-origin"}}):
                self.assertEqual(c.post("/api/genealogy/run", **kw).status_code, 403, kw)
            for mode in ("gen_align", "gen_findings", "gen_sync"):
                job = d.Job(id="gn-busy", kind="repair", doc="genealogy", cmd=[], mode=mode)
                with d.JOBS_LOCK:
                    d.JOBS[job.id] = job
                try:
                    for step in want:
                        r = c.post("/api/genealogy/run", json={"step": step})
                        self.assertEqual(r.status_code, 409)
                        self.assertEqual(r.get_json()["running"], "gn-busy")
                finally:
                    with d.JOBS_LOCK:
                        d.JOBS.pop(job.id, None)
            self.assertEqual(len(got), n, "nothing launched when refused")
            self.assertEqual(c.get("/api/genealogy/run").status_code, 405)
            self.files()
            self.assertEqual(self.get()[0], 200)
            self.assertEqual(len(got), n, "the page launches nothing")
        finally:
            d.launch, d._gn_watch = orig, orig_w

    def test_the_runs_are_kept_with_their_time(self):
        d = self.d
        self.files()
        d.GEN_RUNS_FILE = self.td / "sub" / "genealogy_runs.json"
        d._gn_record("sync", types.SimpleNamespace(out=PLAN_OUT, rc=0, err="", ok=True))
        d._gn_record("align", types.SimpleNamespace(out="  wrote x\nVERDICT: 5 dynasties aligned (free)\nNEXT: open it",
                                                    rc=0, err="a <warning>", ok=True))
        p = json.loads(d.GEN_RUNS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(p["sync"]["out"], PLAN_OUT)
        self.assertEqual(p["mark"], MARK)
        self.assertRegex(p["sync"]["as_of"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertEqual(sorted(x.name for x in d.GEN_RUNS_FILE.parent.iterdir()), ["genealogy_runs.json"])
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn("The last Sync plan from this page: <b>%s (0 min ago)</b>, rc 0." % p["sync"]["as_of"].replace("T", " "),
                      h)
        self.assertIn("Align again (free), last run from this page: <b>%s (0 min ago)</b>, rc 0."
                      % p["align"]["as_of"].replace("T", " "), h)
        self.assertIn("<div>What differs: vamsas 1 to send, 0 to delete</div>", h)
        self.assertIn('<div class="wfwhy">solar finding 1: g:2 (%s) was agree, now most</div>' % VIK, h)
        self.assertIn("<div>VERDICT: 5 dynasties aligned (free)</div>", h)
        self.assertIn("a &lt;warning&gt;", h)
        self.assertIn("Findings report (free) has not been run from this page yet.", h)
        self.assertNotIn("Older than 12 hours", h)
        p["sync"]["as_of"] = "2026-01-01T00:00:00"
        d.GEN_RUNS_FILE.write_text(json.dumps(p), encoding="utf-8")
        self.assertIn("Older than 12 hours: plan again.", self.get()[1])
        d._gn_record("findings", None)   # never raises
        d.GEN_RUNS_FILE.write_text("not json", encoding="utf-8")
        d._gn_record("findings", types.SimpleNamespace(out="VERDICT: x", rc=0))
        self.assertEqual(sorted(json.loads(d.GEN_RUNS_FILE.read_text(encoding="utf-8"))), ["findings", "mark"])

    def test_a_failed_run_is_kept_and_said(self):
        d = self.d
        self.files()
        self.assertIsNone(d._gn_watch("no-such-job", "sync"), "an unknown job: at once")
        self.assertFalse(d.GEN_RUNS_FILE.exists())
        job = d.Job(id="gn-failed", kind="repair", doc="genealogy", cmd=[], mode="gen_sync")
        job.ok, job.rc, job.out, job.err = False, 1, "index_sync.py  X  PLAN (nothing sent)\nVERDICT: stopped: <the site>", ""
        job.end = 1.0
        job2 = d.Job(id="gn-slow", kind="repair", doc="genealogy", cmd=[], mode="gen_align")
        with d.JOBS_LOCK:
            d.JOBS[job.id], d.JOBS[job2.id] = job, job2
        old_poll = d._GN_POLL
        try:
            d._gn_watch(job.id, "sync")
            d._GN_POLL = 0.02
            t = threading.Thread(target=d._gn_watch, args=(job2.id, "align"))
            t.start()
            time.sleep(0.2)
            self.assertNotIn("align", json.loads(d.GEN_RUNS_FILE.read_text(encoding="utf-8")), "not ended yet")
            job2.ok, job2.rc, job2.killed, job2.out, job2.end = False, None, True, "half", 2.0
            t.join(5)
            self.assertFalse(t.is_alive())
        finally:
            d._GN_POLL = old_poll
            with d.JOBS_LOCK:
                d.JOBS.pop(job.id, None)
                d.JOBS.pop(job2.id, None)
        p = json.loads(d.GEN_RUNS_FILE.read_text(encoding="utf-8"))
        self.assertEqual((p["sync"]["ok"], p["sync"]["rc"]), (False, 1))
        self.assertEqual((p["align"]["ok"], p["align"]["killed"]), (False, True))
        st, h = self.get()
        self.assertEqual(st, 200)
        self.assertIn('</b>, <span class="btbad">failed, rc 1</span>.', h)
        self.assertIn("<div>VERDICT: stopped: &lt;the site&gt;</div>", h)
        self.assertIn('<span class="btbad">stopped by hand, rc None</span>', h)

    def test_index_sync_is_loaded_again_when_its_file_changes(self):
        d = self.d
        with d._GN_MOD_LOCK:
            ix = d._gn_ix()
            real = ix.moved
            ix.moved = lambda *a: ["a stale copy"]
            try:
                self.assertIs(d._gn_ix().moved, ix.moved, "the same files: not loaded again")
                d._GN_MODS["key"] = (("index_sync.py", 0, 0),)
                ix2 = d._gn_ix()
                self.assertIs(ix2, ix)
                self.assertEqual(ix2.moved.__code__.co_filename, real.__code__.co_filename)
                self.assertNotEqual(ix2.moved({"cites": ["g:1"]}, [], []), ["a stale copy"])
            finally:
                if ix.moved is not real and ix.moved.__name__ != "moved":
                    ix.moved = real

    def test_the_held_as_index_sync_decides(self):
        import index_sync as ix
        d = self.d
        self.files()
        al = d._gn_alignment()
        for dy in al["dyn"]:
            rd = d._gn_reading(dy["slug"])
            if rd["err"]:
                continue
            gens = d._gn_gens(dy["rows"])
            del ix.HELD[:]   # as vamsa_rows clears it before each build
            ix.findings_for(str(d.GEN_FINDINGS_DIR), dy["slug"], gens, {}, "", al["at"])
            theirs = {str(n): why for _s, n, why in ix.HELD}
            ours, err = d._gn_held(rd, dy["rows"], al["at"])
            self.assertEqual(err, "")
            self.assertEqual(ours, theirs, dy["slug"])
        self.assertEqual(sorted(d._gn_held(d._gn_reading("solar"), SOLAR, ALIGNED["at"])[0]), ["1"])
        self.assertEqual(sorted(d._gn_held(d._gn_reading("yadu"), YADU, ALIGNED["at"])[0]), ["1"])

    def test_the_log_reads_as_the_task_writes_it(self):
        d = self.d
        p = self.td / "log.txt"
        p.write_bytes(log_bytes() + b"[2026-12-12 10:31:54] TICK - corpus mirror (user=dhruv)\r\n"
                      b"index_sync.py  INDEX_SITE_2026_10_25  APPLY\r\nbuilt in 1 s\r\n")
        runs, err = d._gn_log_runs(p)
        self.assertEqual(err, "")
        self.assertEqual([(r["end"], r["rc"], r["secs"]) for r in runs],
                         [("2026-12-11 14:33:02", 0, "15"), ("2026-12-12 06:32:46", 0, "21"),
                          ("2026-12-12 08:33:20", 0, "23"), ("", None, "")])
        self.assertEqual(runs[1]["start"], "2026-12-12 06:32:25")
        q = d._gn_parse(runs[1]["lines"])
        self.assertEqual(q["tables"], [("steps", 10839, 10839, 117, 0), ("statements", 22021, 22021, 611, 0)])
        self.assertTrue(q["verdict"].startswith("sent 728 row(s)"))
        self.assertEqual(len(d._gn_parse(runs[2]["lines"])["held"]), 2)
        self.assertEqual(d._gn_log_runs(self.td / "none.txt"), ([], "missing"))

    def test_the_nav_and_the_links(self):
        src = STATIC.decode("utf-8")
        nav = src[src.index("NAV_MENUS_2026_10_18"):src.index("</nav>")]
        ask = nav[nav.index("&#128172; Ask</summary>"):nav.index("&#127760; Site</summary>")]
        self.assertIn('<a href="/genealogy" target="_blank"', ask)
        self.assertLess(ask.index('href="/vamsa"'), ask.index('href="/genealogy"'))
        self.assertIn("Genealogy desk", ask)
        self.assertTrue(ask.isascii(), "the Ask menu is ASCII (entities for the signs)")
        st, h = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn('href="/genealogy"', h)
        st, h = self.get()
        for href in ("/", "/vamsa", "/relations", "/batches"):
            self.assertIn('<a href="%s">' % href, h)

    def test_ascii_and_the_marker(self):
        src = DASH.decode("utf-8").replace("\r\n", "\n")
        a = src.index("# DESK_GENEALOGY_2026_12_12 ---")
        b = src.index("\n\n\n# \u2500\u2500 Launch Datasette", a)
        self.assertTrue(src[a:b].isascii())
        self.assertTrue(all(ln.isascii() for ln in STATIC.decode("utf-8").splitlines() if MARK in ln))
        self.assertTrue(Path(__file__).read_bytes().isascii())
        post = src[src.index("def api_genealogy_run"):b]
        for bad in ("--apply", "--yes", "--approve", "--drop", "--again"):
            self.assertNotIn(bad, post)
        steps = src[src.index("_GN_STEPS = {"):src.index("_GN_ORDER = ")]
        self.assertNotIn('"--apply"', steps)
        self.assertNotIn('"--yes"', steps)


class ThePatcher(unittest.TestCase):
    FILES = ("scripts/dashboard.py", "scripts/dashboard_static.html")

    @unittest.skipUnless(APPLIED, "not applied here")
    def test_it_applies_once_to_what_it_found(self):
        baks = {f: sorted((REPO / f).parent.glob(Path(f).name + ".bak_deskgenealogy_*")) for f in self.FILES}
        if not all(baks.values()):
            self.skipTest("no .bak_deskgenealogy_ copies here")
        pat = [sys.executable, str(SCRIPTS / "patch_desk_genealogy_2026_12_12.py")]
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "scripts").mkdir()
            for f in self.FILES:
                shutil.copy2(baks[f][0], t / f)
            r = subprocess.run(pat + ["--check"], cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("CHECK OK: 2 file(s) to write. Nothing written.", r.stdout)
            r = subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for f in self.FILES:   # DESK_READ_2026_12_12: a later patch of the file keeps this one's result in its backup
                later = [b for b in (REPO / f).parent.glob(Path(f).name + ".bak_*")
                         if ".bak_deskgenealogy_" not in b.name and MARK.encode() in b.read_bytes()]
                want = min(later, key=lambda b: b.stat().st_mtime) if later else REPO / f
                self.assertEqual((t / f).read_bytes(), want.read_bytes(), f)
            self.assertIn("Nothing to do", subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env).stdout)
            for f in self.FILES:
                shutil.copy2(baks[f][0], t / f)
            g = t / "scripts" / "dashboard.py"
            g.write_bytes(g.read_bytes().replace(b"DESK_BATCHES_2026_12_11", b"DESK_BATCHES_X"))
            r = subprocess.run(pat, cwd=td, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("does not carry DESK_BATCHES_2026_12_11", r.stdout)
            self.assertNotIn(MARK.encode(), (t / "scripts" / "dashboard_static.html").read_bytes(), "all or nothing")


if __name__ == "__main__":
    unittest.main()
