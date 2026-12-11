#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_vamsa_align_fix_2026_12_11.py  (2026-12-11)  VAMSA_ALIGN_FIX_2026_12_11

The two errors of G6c's alignment (scripts/vamsa_align.py), asked on 20 Nov:

  - Kurma 1,21.4 gives Nahusa six sons, Yayati and Ayati among them, neither with a son there: both were "a name the
    other works have" (Ayati is Yayati at 0.91 of their letters) and the tie went to Ayati by his key. Now a line is
    chosen by the names shared, then its length, then the names given letter for letter: only ties change.
  - Brahmanda 2,69.5's Samksheya, Kunti's son, stood at the dynasty's end, seven generations below Kunti, by a tie of
    the alignment. Now, after the last name two lines share, a gap goes before a mismatch of the same score, so a line's
    last names stand next to the last name it shares; between two shared names the tie goes as before.

Needs the pin's patch first (patch_vamsa_findings_pin_2026_12_11.py); run python scripts\\vamsa_findings.py --pin before
python scripts\\vamsa_align.py writes the new alignment: a finding whose generations move is then held back from the
site, never shown against the wrong king.

tests/test_vamsa_wayin_2026_11_18.py: its replay leaves vamsa_align.py to this patch's test.

Anchored edits, all or nothing; a file that already carries the marker is skipped; .bak_alignfix_<date> copies.

  python scripts\\patch_vamsa_align_fix_2026_12_11.py --check
  python scripts\\patch_vamsa_align_fix_2026_12_11.py
  python scripts\\vamsa_align.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'VAMSA_ALIGN_FIX_2026_12_11'
TAG = 'alignfix'
FILES = ['scripts/vamsa_align.py', 'tests/test_vamsa_wayin_2026_11_18.py']
NEEDS = {'scripts/vamsa_align.py': 'VAMSA_ALIGN_2026_11_17', 'tests/test_vamsa_wayin_2026_11_18.py': 'VAMSA_WAYIN_2026_11_18'}
REQUIRES = {'scripts/vamsa_findings.py': 'VAMSA_FINDINGS_PIN_2026_12_11'}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('scripts/vamsa_align.py', 1, '"""\nvamsa_align.py  (2026-11-17)  VAMSA_ALIGN_2026_11_17   (G6c: one dynasty, generation by generation, across the works)\n\nAsked on 15 Nov: "authoritative genealogies of these kings ... and then use our own corelations to add to and/or comment',
     '"""\nvamsa_align.py  (2026-11-17)  VAMSA_ALIGN_2026_11_17   (G6c: one dynasty, generation by generation, across the works)\nVAMSA_ALIGN_FIX_2026_12_11: a name the other works give letter for letter goes before one only like it (Kurma\'s Yayati,\nnot his brother Ayati), and a line\'s last names, after the last name it shares, stand next to it (Brahmanda\'s Samksheya,\nKunti\'s son), not at the dynasty\'s end.\n\nAsked on 15 Nov: "authoritative genealogies of these kings ... and then use our own corelations to add to and/or comment')

edit('scripts/vamsa_align.py', 2, '\n    def named(k):\n        if k not in hit:\n            n = nkey(k[5:] if k.startswith("root:") else ps[k]["name"])\n            hit[k] = 1 if n and (n in pk or any(ratio(n, x) >= SAME for x in pk)) else 0\n        return hit[k]\n    memo = {}',
     '\n    def named(k):\n        # VAMSA_ALIGN_FIX_2026_12_11: (names shared, of them the same letters); a line is chosen by the names shared,\n        # then its length, then the names given letter for letter, then the key: only a tie of the first two changes.\n        # Kurma 1,21.4 gives Nahusa six sons, Yayati and Ayati among them, neither with a son there; both were "shared"\n        # (Ayati is Yayati at 0.91) and the tie went to Ayati by his key.\n        if k not in hit:\n            n = nkey(k[5:] if k.startswith("root:") else ps[k]["name"])\n            hit[k] = (1, 1) if n and n in pk else (1, 0) if n and any(ratio(n, x) >= SAME for x in pk) else (0, 0)\n        return hit[k]\n    memo = {}')

edit('scripts/vamsa_align.py', 3, '    def down(k):\n        if k not in memo:\n            memo[k] = (0, [k])    # a guard: no person is his own ancestor (vamsa_read.persons sees to it too)\n            best = (0, [])\n            for c in kids.get(k, ()):\n                got = down(c)\n                if (got[0], len(got[1]), c) > (best[0], len(best[1]), best[1][0] if best[1] else ""):\n                    best = got\n            memo[k] = (best[0] + named(k), [k] + best[1])\n        return memo[k]\n    ak = nkey(anchor)',
     '    def down(k):\n        if k not in memo:\n            memo[k] = ((0, 0), [k])    # a guard: no person is his own ancestor (vamsa_read.persons sees to it too)\n            best = ((0, 0), [])\n            for c in kids.get(k, ()):\n                got = down(c)\n                if (got[0][0], len(got[1]), got[0][1], c) > (best[0][0], len(best[1]), best[0][1],\n                                                              best[1][0] if best[1] else ""):\n                    best = got\n            nm = named(k)\n            memo[k] = ((best[0][0] + nm[0], best[0][1] + nm[1]), [k] + best[1])\n        return memo[k]\n    ak = nkey(anchor)')

edit('scripts/vamsa_align.py', 4, '    if not starts:\n        return []\n    best = max((down(k) for k in starts), key=lambda g: (g[0], len(g[1]), g[1][0]))[1]\n    out = []\n    for k in best:',
     '    if not starts:\n        return []\n    best = max((down(k) for k in starts), key=lambda g: (g[0][0], len(g[1]), g[0][1], g[1][0]))[1]\n    out = []\n    for k in best:')

edit('scripts/vamsa_align.py', 5, '            score[i][j] = max(score[i - 1][j - 1] + s, score[i - 1][j] - 1, score[i][j - 1] - 1)\n    out, i, j = [], n, m\n    while i > 0 or j > 0:\n        if i > 0 and j > 0 and score[i][j] == score[i - 1][j - 1] + (2 if hit[i - 1][j - 1] else -1):\n            out.append((i - 1, j - 1)); i -= 1; j -= 1\n        elif i > 0 and score[i][j] == score[i - 1][j] - 1:\n            out.append((i - 1, None)); i -= 1\n        else:',
     "            score[i][j] = max(score[i - 1][j - 1] + s, score[i - 1][j] - 1, score[i][j - 1] - 1)\n    out, i, j = [], n, m\n    tail = True   # VAMSA_ALIGN_FIX_2026_12_11: back from the end, until the last name the two lines share\n    while i > 0 or j > 0:\n        # VAMSA_ALIGN_FIX_2026_12_11: after the last name two lines share, a gap in a goes before a mismatch of the same\n        # score, so a line's last names stand next to the last name it shares: Brahmanda 2,69.5's Samksheya, Kunti's\n        # son, stood at the line's end, seven generations down, by the tie; now he is Kunti's son, as the text says.\n        # Between two shared names the tie goes as before (a mismatch first, back from the end).\n        diag = i > 0 and j > 0 and score[i][j] == score[i - 1][j - 1] + (2 if hit[i - 1][j - 1] else -1)\n        up = i > 0 and score[i][j] == score[i - 1][j] - 1\n        if diag and (hit[i - 1][j - 1] or not (tail and up)):\n            tail = tail and not hit[i - 1][j - 1]\n            out.append((i - 1, j - 1)); i -= 1; j -= 1\n        elif up:\n            out.append((i - 1, None)); i -= 1\n        else:")

edit('tests/test_vamsa_wayin_2026_11_18.py', 1, '            self.assertIn("Nothing to do", buf.getvalue())\n            for rel in files:\n                if b"VAMSA_FINDINGS_SITE_2026_11_19" in (REPO / rel).read_bytes():\n                    continue   # VAMSA_FINDINGS_SITE_2026_11_19: a later patch on top; that patch\'s test replays it\n                self.assertEqual((t / rel).read_bytes().replace(b"\\r\\n", b"\\n"),\n                                 (REPO / rel).read_bytes().replace(b"\\r\\n", b"\\n"), rel)',
     '            self.assertIn("Nothing to do", buf.getvalue())\n            for rel in files:\n                if any(m in (REPO / rel).read_bytes() for m in (b"VAMSA_FINDINGS_SITE_2026_11_19",\n                                                                 b"VAMSA_ALIGN_FIX_2026_12_11")):\n                    continue   # VAMSA_FINDINGS_SITE_2026_11_19: a later patch on top; that patch\'s test replays it\n                    # (VAMSA_ALIGN_FIX_2026_12_11 too, on vamsa_align.py)\n                self.assertEqual((t / rel).read_bytes().replace(b"\\r\\n", b"\\n"),\n                                 (REPO / rel).read_bytes().replace(b"\\r\\n", b"\\n"), rel)')


def nl_of(raw: bytes) -> str:
    return "\r\n" if raw.count(b"\r\n") > raw.count(b"\n") // 2 else "\n"


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); args = ap.parse_args()
    stamp = datetime.date.today().strftime("%Y%m%d")
    for f, m in REQUIRES.items():
        if not Path(f).exists() or m.encode() not in Path(f).read_bytes():
            print("REFUSE: %s does not carry %s (apply it first). Nothing written." % (f, m)); return 1
    plan = {}
    for f in FILES:
        p = Path(f)
        if not p.exists():
            print("REFUSE: %s is not here (run this from the repository root). Nothing written." % f); return 1
        raw = p.read_bytes()
        if MARK.encode() in raw:
            print("skip %s (already carries %s)" % (f, MARK)); continue
        need = NEEDS.get(f)
        if need and need.encode() not in raw:
            print("REFUSE: %s does not carry %s (apply that first). Nothing written." % (f, need)); return 1
        nl = nl_of(raw)
        text = raw.decode("utf-8").replace("\r\n", "\n")
        for ff, n, old, new in E:
            if ff != f:
                continue
            k = text.count(old)
            if k != 1:
                print("REFUSE: %s: anchor %d found %d times (want 1). Nothing written." % (f, n, k)); return 1
            text = text.replace(old, new)
        plan[f] = (text.replace("\n", "\r\n") if nl == "\r\n" else text).encode("utf-8")
    if not plan:
        print("Nothing to do: every file already carries %s." % MARK); return 0
    for f, data in plan.items():
        if f.endswith(".py"):
            with tempfile.TemporaryDirectory() as td:
                t = Path(td) / Path(f).name
                t.write_bytes(data)
                try:
                    py_compile.compile(str(t), cfile=str(t) + "c", doraise=True)
                except py_compile.PyCompileError as e:
                    print("FAIL: %s would not compile (%s). Nothing written." % (f, e)); return 1
    if args.check:
        print("CHECK OK: %d file(s) to write. Nothing written." % len(plan)); return 0
    done = []
    try:
        for f, data in plan.items():
            p = Path(f)
            shutil.copy2(p, p.with_name(p.name + ".bak_%s_%s" % (TAG, stamp)))
            tmp = p.with_name(p.name + ".tmp_" + TAG)
            tmp.write_bytes(data)
            os.replace(tmp, p)
            done.append(f)
            print("wrote %s" % f)
    except OSError as e:
        print("FAIL while writing (%s). Restore from the .bak_%s_%s copies: %s" % (e, TAG, stamp, ", ".join(done)))
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

