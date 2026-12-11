#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_vamsa_findings_keep_2026_12_11.py  (2026-12-11)  VAMSA_FINDINGS_KEEP_2026_12_11

Reading a dynasty again (vamsa_findings.py --again) replaces all its findings, the approved ones too: on 11 Dec the
re-read of haihaya, puru, solar and turvasu replaced 11 findings approved on 19 Nov, and they left the site until the
new ones are decided. Now such a run refuses, names the dynasties and their approved findings, and says the command;
it goes on only with --replace-approved. A dynasty with none approved is read as before.

  scripts/vamsa_findings.py                        the guard and the flag
  tests/test_vamsa_findings_pin_2026_12_11.py      its failed-call test passes the flag (it replaces on purpose)

  python scripts\\patch_vamsa_findings_keep_2026_12_11.py --check
  python scripts\\patch_vamsa_findings_keep_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'VAMSA_FINDINGS_KEEP_2026_12_11'
TAG = 'findingskeep'
FILES = ['scripts/vamsa_findings.py', 'tests/test_vamsa_findings_pin_2026_12_11.py']
NEEDS = {'scripts/vamsa_findings.py': 'VAMSA_FINDINGS_PIN_2026_12_11', 'tests/test_vamsa_findings_pin_2026_12_11.py': 'VAMSA_FINDINGS_PIN_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('scripts/vamsa_findings.py', 1, '        say("nothing to read: every dynasty asked for is read", "python scripts\\\\vamsa_findings.py --report")\n        return 0\n    need = sum(estimate(p["counts"]["chars"], a.model) for p in todo)\n    if need > a.max_usd * 1.5:',
     '        say("nothing to read: every dynasty asked for is read", "python scripts\\\\vamsa_findings.py --report")\n        return 0\n    # VAMSA_FINDINGS_KEEP_2026_12_11: reading a dynasty again replaces all its findings, the approved ones too (on 11\n    # Dec it replaced 11 approved on 19 Nov); it goes on only when asked in so many words\n    if not getattr(a, "replace_approved", False):\n        kept = [(p["key"], sum(1 for f in stored(a.out, p["key"]).get("findings") or [] if f.get("status") == "approved"))\n                for p in todo]\n        kept = [(k, n) for k, n in kept if n]\n        if kept:\n            print("REFUSE: reading again replaces approved findings: %s (they leave the site until the new ones are "\n                  "approved)" % ", ".join("%s %d" % kn for kn in kept))\n            say("nothing sent", "python scripts\\\\vamsa_findings.py --dynasty %s --again --replace-approved --yes"\n                % ",".join(k for k, _n in kept))\n            return 1\n    need = sum(estimate(p["counts"]["chars"], a.model) for p in todo)\n    if need > a.max_usd * 1.5:')

edit('scripts/vamsa_findings.py', 2, '    ap.add_argument("--yes", action="store_true", help="read (the Claude credit); without it, the plan")\n    ap.add_argument("--again", action="store_true", help="read again a dynasty already read")\n    ap.add_argument("--max-usd", type=float, default=CAP_USD)\n    ap.add_argument("--model", default=MODEL)',
     '    ap.add_argument("--yes", action="store_true", help="read (the Claude credit); without it, the plan")\n    ap.add_argument("--again", action="store_true", help="read again a dynasty already read")\n    ap.add_argument("--replace-approved", action="store_true",\n                    help="VAMSA_FINDINGS_KEEP_2026_12_11: with --again, replace a dynasty\'s approved findings too")\n    ap.add_argument("--max-usd", type=float, default=CAP_USD)\n    ap.add_argument("--model", default=MODEL)')

edit('tests/test_vamsa_findings_pin_2026_12_11.py', 1, '        with tempfile.TemporaryDirectory() as d:\n            a = types.SimpleNamespace(out=d, exports=d, model=F.MODEL, effort=F.EFFORT, max_usd=3.0, again=True,\n                                      db=":memory:")\n            F.store(d, "kuru", {"dynasty": "kuru", "prompt_version": "vamsa-findings-v2", "findings": [finding(1, ["g:0"])]})\n            con = sqlite3.connect(":memory:")',
     '        with tempfile.TemporaryDirectory() as d:\n            a = types.SimpleNamespace(out=d, exports=d, model=F.MODEL, effort=F.EFFORT, max_usd=3.0, again=True,\n                                      db=":memory:", replace_approved=True)   # VAMSA_FINDINGS_KEEP_2026_12_11\n            F.store(d, "kuru", {"dynasty": "kuru", "prompt_version": "vamsa-findings-v2", "findings": [finding(1, ["g:0"])]})\n            con = sqlite3.connect(":memory:")')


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

