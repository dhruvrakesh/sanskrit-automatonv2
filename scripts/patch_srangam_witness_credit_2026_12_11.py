#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
patch_srangam_witness_credit_2026_12_11.py  (2026-12-11)  WITNESS_RELEASE_2026_12_11 (the kit WITNESS_CREDIT)

For the SRANGAM repo (run from D:\\srangam-42267, on main, at 808246d or later, after the kit ADMIN_STATUS_C30C). The
site's side of the automaton's WITNESS_RELEASE_2026_12_11 (docs/ASKS_2026-10-22.md section 43, decision 4): an e-text
witness (<scan>__w_<site>) shows its source and licence, and a "GRETIL e-text" badge. The same files, byte for byte, as
the automaton's handover/srangam_witness_credit_2026_12_11.diff, as a kit (the one method for the site's changes):
  - src/lib/textCredit.ts, src/components/corpus/TextCredit.tsx, src/__tests__/text-credit.test.tsx: new;
  - src/lib/corpusMirror.ts: loadMirrorCredits (corpus_reader_credits, C32);
  - src/pages/corpus/CorpusDoc.tsx, src/pages/corpus/CorpusProse.tsx: a witness's credit line;
  - src/components/corpus/LibraryShelves.tsx: the badge on a witness's card;
  - docs/RELIABILITY_AUDIT.md: Phase AY appended (invariant 75).
Needs the automaton's docs/cloud/C32_WITNESS_CREDIT.sql pasted for the credits to show (until then every page shows
what it showed before). No edge function changes.
The files travel in the automaton repository, docs/srangam/WITNESS_CREDIT_2026-12-11/. A replaced file is written only
over the exact version main has (md5, line endings ignored) and keeps its own line endings; a file changed since is
refused, never overwritten; a new file is written only where none is. All-or-nothing; backups .bak_witnesscredit_<date>.
Re-running changes nothing. Do not also run git apply with the .diff: this kit is the same change.

  python "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_witness_credit_2026_12_11.py" --check
  python "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_witness_credit_2026_12_11.py"
Then: npm run typecheck ; npx vitest run ; npm run build
"""
from __future__ import annotations
import argparse, datetime, hashlib, os, shutil, sys
from pathlib import Path

MARK = "WITNESS_RELEASE_2026_12_11"
PREREQ = ("src/lib/corpusMirror.ts", "SCHOLAR_READER_2026_10_18")
HERE = Path(__file__).resolve().parent
PAYLOAD = HERE.parent / "docs" / "srangam" / "WITNESS_CREDIT_2026-12-11"
TAG = "witnesscredit"

# path -> md5 of the LF text main has (808246d)
REPLACE = {
    "src/lib/corpusMirror.ts": "a19c65c30c10984217d7bc82f95e55f1",
    "src/pages/corpus/CorpusDoc.tsx": "9b8f5b01dddcf17c1272c5ee6b7125d6",
    "src/pages/corpus/CorpusProse.tsx": "e94d0d8daef7fe9a8bf519ad81b619f9",
    "src/components/corpus/LibraryShelves.tsx": "16fe21e0bdb3e80b262575ad2e5e9ff4",
}
NEW = ["src/lib/textCredit.ts", "src/components/corpus/TextCredit.tsx", "src/__tests__/text-credit.test.tsx"]
AUDIT = "docs/RELIABILITY_AUDIT.md"
AUDIT_NEEDS = "ADMIN_STATUS_C30C_2026_12_11"
AUDIT_APPEND = "_append/RELIABILITY_AUDIT.phaseAY.md"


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
        print("REFUSE: %s has no %s (this is not the Srangam main this kit was made for). Nothing written." % PREREQ); return 1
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
        print("NOTE: %s is not in this checkout; Phase AY is not appended." % AUDIT)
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
    print('git add -- src/lib/corpusMirror.ts src/pages/corpus/CorpusDoc.tsx src/pages/corpus/CorpusProse.tsx src/components/corpus/LibraryShelves.tsx src/lib/textCredit.ts src/components/corpus/TextCredit.tsx src/__tests__/text-credit.test.tsx docs/RELIABILITY_AUDIT.md')
    print("Before it: the automaton's docs\\cloud\\C32_WITNESS_CREDIT.sql pasted (blocks 1, 2, 3, one a paste);")
    print('commit, push, Publish (never Fix or Fix all).')
    return 0


if __name__ == "__main__":
    sys.exit(main())
