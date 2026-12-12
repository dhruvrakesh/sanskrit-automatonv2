#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
patch_srangam_admin_status_c30c_2026_12_11.py  (2026-12-11)  ADMIN_STATUS_C30C_2026_12_11

For the SRANGAM repo (run from D:\\srangam-42267, on main, at VAMSA_FINDINGS_SITE_2026_11_19: 808246d or later; pull
first). C30c of the automaton's docs/ASKS_2026-10-22.md (11 Dec: "/admin/desk-site does not count the findings and says
'Sent every night' (it is every two hours)"):
  - src/pages/admin/DeskSite.tsx: "Sent every 2 hours by the desk's index task"; "Our findings" counted (how many, in
    how many dynasties, their citations, by dynasty, when last changed), or said not counted yet;
  - src/__tests__/desk-site.test.tsx: the wording and the count;
  - docs/RELIABILITY_AUDIT.md: Phase AX appended (invariant 74).
Needs the automaton's docs/cloud/C30c_admin_status_findings_2026-12-11.sql pasted for the count (until then the card
says the findings are not counted here yet; nothing else changes). No edge function changes.
The files travel in the automaton repository, docs/srangam/ADMIN_STATUS_C30C_2026-12-11/. A replaced file is written
only over the exact version main has (md5, line endings ignored) and keeps its own line endings; a file changed since
is refused, never overwritten. All-or-nothing; backups .bak_c30c_<date>. Re-running changes nothing.

  python "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_admin_status_c30c_2026_12_11.py" --check
  python "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_admin_status_c30c_2026_12_11.py"
Then: npm run typecheck ; npx vitest run ; npm run build
"""
from __future__ import annotations
import argparse, datetime, hashlib, os, shutil, sys
from pathlib import Path

MARK = "ADMIN_STATUS_C30C_2026_12_11"
PREREQ = ("src/pages/admin/DeskSite.tsx", "ADMIN_STATUS_2026_11_19")
HERE = Path(__file__).resolve().parent
PAYLOAD = HERE.parent / "docs" / "srangam" / "ADMIN_STATUS_C30C_2026-12-11"
TAG = "c30c"

# path -> md5 of the LF text main has (808246d, VAMSA_FINDINGS_SITE_2026_11_19)
REPLACE = {
    "src/pages/admin/DeskSite.tsx": "6c164db1b301c3de997b81767f7539dd",
    "src/__tests__/desk-site.test.tsx": "c1a8e52990a2616abea742b9b2cfee18",
}
NEW = []
AUDIT = "docs/RELIABILITY_AUDIT.md"
AUDIT_NEEDS = "VAMSA_FINDINGS_SITE_2026_11_19"
AUDIT_APPEND = "_append/RELIABILITY_AUDIT.phaseAX.md"


def md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def lf(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n")


def crlf_style(raw: bytes) -> bool:
    return raw.count(b"\r\n") > raw.count(b"\n") // 2


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); args = ap.parse_args()
    root = Path.cwd()
    if not (root / "src" / "lib").is_dir() or not (root / "package.json").exists():
        print("FAIL: run this from the Srangam repo root (D:\\srangam-42267)."); return 2
    pre = root / PREREQ[0]
    if not pre.exists() or PREREQ[1].encode() not in pre.read_bytes():
        print("REFUSE: %s has no %s (apply the kit ADMIN_STATUS first). Nothing written." % PREREQ); return 1
    stamp = datetime.date.today().strftime("%Y%m%d")
    todo = []
    for rel, want in REPLACE.items():
        p = root / rel
        if not p.exists():
            print("REFUSE: %s is not here. Nothing written." % rel); return 1
        raw = p.read_bytes()
        data = (PAYLOAD / rel).read_bytes()
        if lf(raw) == lf(data):
            print("skip %s (already %s)" % (rel, MARK)); continue
        if md5(lf(raw)) != want:
            print("REFUSE: %s is not the version main had (md5 %s, expected %s); it changed since. Nothing written."
                  % (rel, md5(lf(raw)), want)); return 1
        out = lf(data)
        if crlf_style(raw):
            out = out.replace(b"\n", b"\r\n")
        todo.append((rel, out))
    for rel in NEW:
        p = root / rel
        data = (PAYLOAD / rel).read_bytes()
        if p.exists():
            if lf(p.read_bytes()) == lf(data):
                print("skip %s (already there)" % rel); continue
            print("REFUSE: %s exists and differs from the payload. Nothing written." % rel); return 1
        todo.append((rel, data))
    a = root / AUDIT
    if a.exists():
        raw = a.read_bytes()
        if MARK.encode() in raw:
            print("skip %s (already carries %s)" % (AUDIT, MARK))
        elif AUDIT_NEEDS.encode() not in raw:
            print("REFUSE: %s has no %s phase (apply that release first). Nothing written." % (AUDIT, AUDIT_NEEDS)); return 1
        else:
            text = (PAYLOAD / AUDIT_APPEND).read_bytes()
            nl = b"\r\n" if crlf_style(raw) else b"\n"
            body = raw if raw.endswith(b"\n") else raw + nl
            todo.append((AUDIT, body + nl + lf(text).replace(b"\n", nl)))
    else:
        print("NOTE: %s is not in this checkout; Phase AX is not appended." % AUDIT)
    if not todo:
        print("Nothing to do: %s is in place." % MARK); return 0
    if args.check:
        print("CHECK OK: %d file(s) to write. Nothing written." % len(todo))
        for rel, _d in todo:
            print("  " + rel)
        return 0
    done = []
    try:
        for rel, data in todo:
            p = root / rel
            if p.exists():
                shutil.copy2(p, p.with_name(p.name + ".bak_%s_%s" % (TAG, stamp)))
            p.parent.mkdir(parents=True, exist_ok=True)
            t = p.with_name(p.name + ".tmp_" + TAG)
            t.write_bytes(data); os.replace(t, p)
            done.append(rel)
            print("wrote %s" % rel)
    except OSError as e:
        print("FAIL while writing (%s). Restore from the .bak_%s_%s copies: %s" % (e, TAG, stamp, ", ".join(done)))
        return 3
    print('\nNext: npm run typecheck ; npx vitest run ; npm run build')
    print('git add -- src/pages/admin/DeskSite.tsx src/__tests__/desk-site.test.tsx docs/RELIABILITY_AUDIT.md')
    print("Before it: the automaton's docs\\cloud\\C30c_admin_status_findings_2026-12-11.sql (B1, the change, A1, A2) pasted;")
    print('commit, push, Publish; then open /admin/desk-site as the super admin.')
    return 0


if __name__ == "__main__":
    sys.exit(main())
