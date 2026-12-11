# -*- coding: ascii -*-
"""VAMSA_FINDINGS_KEEP_2026_12_11: reading a dynasty again (--again) replaces all its findings; when some are
approved the run refuses, names them and says the command, unless --replace-approved. A dynasty with none approved is
read as before. No API: a stand-in client counts the calls."""
import io, sqlite3, sys, tempfile, types, unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))
import vamsa_findings as F                  # noqa: E402
import test_vamsa_findings_2026_11_19 as T  # noqa: E402

MARK = "VAMSA_FINDINGS_KEEP_2026_12_11"


class Count:
    def __init__(self):
        self.calls = 0

    def create(self, *a, **k):
        self.calls += 1
        raise RuntimeError("stand-in: no call is made")


class TheGuard(unittest.TestCase):
    def run_it(self, d, status, **kw):
        F.store(d, "kuru", {"dynasty": "kuru", "prompt_version": "vamsa-findings-v3",
                            "findings": [{"n": 1, "kind": "agreement", "text": "x" * 60, "cites": ["g:0"],
                                          "status": status}]})
        a = types.SimpleNamespace(out=d, exports=d, model=F.MODEL, effort=F.EFFORT, max_usd=3.0, again=True,
                                  db=":memory:", **kw)
        c, con, buf = Count(), sqlite3.connect(":memory:"), io.StringIO()
        try:
            with redirect_stdout(buf):
                rc = F.do_run(a, [F.pack_of(T.VAM, T.INP)], set(), client=c, con=con)
        finally:
            con.close()
        return rc, buf.getvalue(), c.calls

    def test_refuses_over_approved(self):
        with tempfile.TemporaryDirectory() as d:
            rc, out, calls = self.run_it(d, "approved")
            self.assertEqual((rc, calls), (1, 0))
            self.assertIn("REFUSE: reading again replaces approved findings: kuru 1", out)
            self.assertIn("--again --replace-approved --yes", out)
            self.assertEqual(F.stored(d, "kuru")["findings"][0]["status"], "approved")

    def test_goes_when_asked_or_none_approved(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_it(d, "approved", replace_approved=True)[2], 1)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_it(d, "dropped")[2], 1)

    def test_the_flag_and_ascii(self):
        b = (REPO / "scripts" / "vamsa_findings.py").read_bytes()
        self.assertIn(b"--replace-approved", b)
        for f in (REPO / "scripts" / "vamsa_findings.py", Path(__file__)):
            data = f.read_bytes()
            self.assertTrue(all(x < 128 for x in data), f.name)
            self.assertIn(MARK.encode(), data)


if __name__ == "__main__":
    unittest.main()
