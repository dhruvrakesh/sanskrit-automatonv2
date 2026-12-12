# -*- coding: ascii -*-
"""ADMIN_STATUS_C30C_2026_12_11 and the kit WITNESS_CREDIT: what travels to the site from this repository. C30c's
function is C30b's (the super admin first, no command built at run time, the same grants) with its scheme and the
"findings" key only; the two kits' patchers name exactly the files their payloads hold; the credit kit is the
handover diff's change; ASCII. The SQL itself was run in PGlite when it was made (the chat of 11 Dec, late); the
kits' tests run in Srangam (npx vitest run)."""
import importlib.util, re, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLOUD = REPO / "docs" / "cloud"
C30B = CLOUD / "C30b_admin_status_static_2026-11-20.sql"
C30C = CLOUD / "C30c_admin_status_findings_2026-12-11.sql"
KITS = {"patch_srangam_admin_status_c30c_2026_12_11.py": "ADMIN_STATUS_C30C_2026-12-11",
        "patch_srangam_witness_credit_2026_12_11.py": "WITNESS_CREDIT_2026-12-11"}


def fn_of(sql):
    a = sql.index("CREATE OR REPLACE FUNCTION public.corpus_admin_status()")
    return sql[a:sql.index("END $$;", a) + 7]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(C30C.exists() and C30B.exists(), "C30b or C30c is not here")
class C30c(unittest.TestCase):
    def test_the_function_is_c30bs_with_the_findings(self):
        b, c = fn_of(C30B.read_text(encoding="ascii")), fn_of(C30C.read_text(encoding="ascii"))
        i = c.index("  -- C30C_ADMIN_STATUS_FINDINGS_2026_12_11")
        j = c.index("    WHERE v.n > 0));\n", i) + len("    WHERE v.n > 0));\n")
        self.assertEqual((c[:i] + c[j:]).replace("'admin-status.3'", "'admin-status.2'"), b)
        self.assertNotIn("EXECUTE", c)
        self.assertLess(c.index("PERFORM rbac._require_super();"), c.index("jsonb_build_object('mirror'"))
        self.assertIn("SECURITY DEFINER SET search_path = ''", c)

    def test_the_blocks_and_the_grants(self):
        s = C30C.read_text(encoding="ascii")
        for k in ("-- B1 (before)", "-- THE CHANGE", "BEGIN;", "COMMIT;", "-- A1 (after)", "-- A2 (after",
                  "Rollback (one paste): the change of docs/cloud/C30b_admin_status_static_2026-11-20.sql again",
                  "RAISE EXCEPTION 'C30c: C30b and C31 come first. Nothing was changed.'"):
            self.assertIn(k, s)
        g = lambda t: re.findall(r"EXECUTE format\('(?:REVOKE|GRANT)[^']*'", t)
        self.assertEqual(sorted(set(g(s))), sorted(set(g(C30B.read_text(encoding="ascii")))))
        self.assertTrue(C30C.read_bytes().isascii())


class TheKits(unittest.TestCase):
    def test_each_patcher_names_what_its_payload_holds(self):
        for name, kit in KITS.items():
            p = REPO / "scripts" / name
            if not p.exists():
                self.skipTest("%s is not here" % name)
            self.assertTrue(p.read_bytes().isascii(), name)
            m = load(p)
            self.assertEqual(m.PAYLOAD, REPO / "docs" / "srangam" / kit)
            held = sorted(str(x.relative_to(m.PAYLOAD)).replace("\\", "/") for x in m.PAYLOAD.rglob("*") if x.is_file())
            self.assertEqual(held, sorted(list(m.REPLACE) + list(m.NEW) + [m.AUDIT_APPEND]), name)
            for rel in list(m.REPLACE) + list(m.NEW):
                self.assertIn(m.MARK.encode(), (m.PAYLOAD / rel).read_bytes(), rel)
            self.assertIn(m.MARK.encode(), (m.PAYLOAD / m.AUDIT_APPEND).read_bytes())

    def test_the_credit_kit_is_the_handover_diff(self):
        diff = REPO / "handover" / "srangam_witness_credit_2026_12_11.diff"
        kit = REPO / "docs" / "srangam" / "WITNESS_CREDIT_2026-12-11"
        if not diff.exists() or not kit.exists():
            self.skipTest("the diff or the kit is not here")
        d = diff.read_text(encoding="utf-8")
        for f in re.findall(r"^\+\+\+ b/(\S+)", d, re.M):
            added = [ln[1:] for ln in d.split("+++ b/" + f, 1)[1].split("\n--- ", 1)[0].splitlines()
                     if ln.startswith("+")]
            body = (kit / f).read_text(encoding="utf-8")
            for ln in added:
                self.assertIn(ln, body, f)

    def test_the_c30c_page_says_every_2_hours(self):
        p = REPO / "docs" / "srangam" / "ADMIN_STATUS_C30C_2026-12-11" / "src" / "pages" / "admin" / "DeskSite.tsx"
        if not p.exists():
            self.skipTest("the kit is not here")
        s = p.read_text(encoding="utf-8")
        self.assertIn("Sent every {INDEX_EVERY_H} hours by the desk's index task", s)
        self.assertNotIn("Sent every night", s)
        self.assertIn("<Findings f={s.findings} />", s)


if __name__ == "__main__":
    unittest.main()
