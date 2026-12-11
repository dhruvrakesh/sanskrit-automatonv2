#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_docs130_2026_12_11.py  (2026-12-11)  DOCS130_2026_12_11

The documents of 11 Dec, night: docs/ASKS_2026-10-22.md section 42 (the four dynasties read again and their
approvals replaced; the guard; the e-text first; the Professor; how a finding is made), docs/STATE_2026-10-18.md
section 64, RUNBOOK.md "11 Dec, night". tests/test_docs129_2026_12_11.py reads section 41 up to
section 42. The plan itself is a new file, docs/GRETIL_FIRST_2026-12-11.md.

  python scripts\\patch_docs130_2026_12_11.py --check
  python scripts\\patch_docs130_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS130_2026_12_11'
TAG = 'docs130'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md', 'tests/test_docs129_2026_12_11.py']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS129_2026_12_11', 'docs/STATE_2026-10-18.md': 'DOCS129_2026_12_11', 'RUNBOOK.md': 'DOCS129_2026_12_11', 'tests/test_docs129_2026_12_11.py': 'DOCS129_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, '| 11 Dec | Lovable: "1 critical finding" with "Fix" | Not opened in the screens. C30b is applied (true), so the C30 finding is answered by it; spatial_ref_sys stays as it is (C27). "Fix" and "Fix all" stay unpressed | You: open it; mark the C30 one with its reason, or say which it is |\n',
     '| 11 Dec | Lovable: "1 critical finding" with "Fix" | Not opened in the screens. C30b is applied (true), so the C30 finding is answered by it; spatial_ref_sys stays as it is (C27). "Fix" and "Fix all" stay unpressed | You: open it; mark the C30 one with its reason, or say which it is |\n\n## 42. 11 Dec, night: the four dynasties read again; their approvals replaced, and the guard; the e-text first; how a finding is made (DOCS130_2026_12_11)\n\nAsked on 11 Dec, 18:13, with seven screens and an export: "why are we wasting so much time re ocring such texts ... if\nthe comparison with the ingested and sourced gretil XMLs is not different to the point of having an impact on\ntranslation, we will use the xml copies. plan this work", and "go over our sanskritic dr. bot and see if we have\nmanaged to trace the algorithm or their collection that we are using to create original research results that we just\nrecorded along with a page for its visual representation". Read by two agents, read only: the backup\ncontext_20261211.db (immutable), data\\text_path.json, data\\witnesses.jsonl, data\\source_verdicts.jsonl,\nexports\\ocr_benchmark.json, data\\vamsa_read, data\\vamsa_findings, the scripts, both repositories\' files.\n\n**Done in full? No.** Done: the guard on reading again (built); the e-text-first plan\n(docs\\GRETIL_FIRST_2026-12-11.md); the research chain traced and drawn (the one-pager\'s tab "How findings are made").\nLeft: your decision on the 20 new findings; the guard applied; the plan\'s decisions and its Phase 0 and 1; the\ncredit\'s start date; a page on the site for the chain (later, as a Srangam kit).\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 11 Dec | The credit | Your screen: "$162.87 spent of $200.00 since 2026-11-11T11:53:00Z ... $37.13 left; it expires on 2027-01-08". SA_CLAUDE_CREDIT_SINCE kept the old credit\'s start, so the desk counts the old spend against the new $200 and stops at $37.13 more | You: SA_CLAUDE_CREDIT_SINCE=2026-12-11 (and SA_CLAUDE_CREDIT_USD=190, as before), then --credit |\n| 11 Dec | The four dynasties read again | Your screen: haihaya 5, puru 6, solar 5, turvasu 5 proposed (21, none refused, none with a warning), $0.108; solar 1 approved. The export at 17:56: the site holds 10 findings (solar 1, lunar 1, kroshtu 3, druhyu 2, kuru 2, magadha 1). The re-read replaced all the findings of those four, among them 11 approved on 19 Nov (7 on the site, 4 held): the RUNBOOK\'s step did not say so. Read side by side, the new ones cover every point of the old (the heir after Vikukshi, the split after Prithu, the name after Kunti, Rudrashrenya and Kanaka, the five Haihaya branches, Marutta, Janamejaya son of Puru, the two Janamejayas) and add the Ramayana\'s Kukshi, the Brahmanda\'s Samksheya, the Turvasu line\'s Dushmanta and the Bhimasenas | You: read exports\\vamsa_findings.md; --approve or --drop each |\n| 11 Dec | The guard | Built: VAMSA_FINDINGS_KEEP_2026_12_11 (scripts\\patch_vamsa_findings_keep_2026_12_11.py): --again refuses over approved findings, names them and gives the command; --replace-approved goes on. tests\\test_vamsa_findings_keep_2026_12_11.py | You: the patch |\n| 11 Dec | "why are we wasting so much time re ocring such texts" | 15 e-text witnesses on the desk (14 from GRETIL), about 30,400 of their passages without English; four with English (Astadhyayi, Manu, Gandharva Veda, Gautama; 12,410 passages, about $57) kept off the site by the release rule\'s Hindi (repair_text.py 861-862) and the mirror\'s rule (corpus_sync.py 179, 238). repair_auto.py (230) skips only the witnesses, not their scans: $8.05 of $10.35 of vision OCR since 1 Nov went to scans that have a GRETIL text. The Gandharva Veda was translated twice ($18.20 scan, $19.61 witness). No prompt caching, no Batch API in claude_engine.py | Plan: docs\\GRETIL_FIRST_2026-12-11.md (Phase 0 stop the waste; 1 measure each pair for translation, free; 2 translate, trials first; 3 release and publish; 4 scholarly copies for the Nartiang Foundation); four decisions are yours |\n| 11 Dec | "our sanskritic dr. bot" | The Professor (the desk\'s /ask, Gemini 2.5 Flash, dashboard.py 6764-7067): it answers from the passages, the scholarly English, claims.db and kin.db, keeps what the verses say apart from what the scholars say; its answers are not stored; last used 28 Oct (3 calls, $0.025). It does not read the alignment or the findings, and the findings never call it | Done (answered) |\n| 11 Dec | The chain that made the findings, and a page for it | Traced: the scholars\' shelf (12,211 Index kinships, 6,310 Raychaudhuri and 3,409 Law claims, $13.00); vamsa_read (11,378 verses, 10,660 statements, 9,496 verified, $11.19); vamsa_align (177 generations); vamsa_join (517 rows); vamsa_findings (pack, Sonnet, checks, a person, the pin; $0.38); index_sync every 2 hours; the vamsa page. Drawn in the one-pager\'s tab "How findings are made" with its numbers. ARCHITECTURE.md\'s "genealogies\' road" (206-232) is out of date (no shelf, no pin, "nightly") | Next: ARCHITECTURE.md brought up to date; a page on the site (Srangam kit) with the drawing, the counts and an as-of time |\n')

edit('docs/STATE_2026-10-18.md', 1, "| Next | the four dynasties read again and decided; the desk's screens for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n",
     '| Next | the four dynasties read again and decided; the desk\'s screens for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n\n## 64. 11 Dec, night: the guard on reading again; the e-text first (DOCS130_2026_12_11)\n\n| What | State |\n|---|---|\n| Verified | Your screens: 9f1df04 pushed; the four dynasties read again ($0.108, 21 proposed); the site at 10 findings (17:56). On a copy: the guard, its tests, the module suite |\n| The asks | docs\\ASKS_2026-10-22.md section 42 |\n| Built | VAMSA_FINDINGS_KEEP_2026_12_11 (scripts\\patch_vamsa_findings_keep_2026_12_11.py); docs\\GRETIL_FIRST_2026-12-11.md; DOCS130 |\n| Not verified | Who picked Sonnet on 8 Dec; Lovable\'s critical finding |\n| To do | the RUNBOOK\'s "11 Dec, night", in order |\n| Next | the 20 findings decided; the plan\'s decisions, then its Phase 0 and Phase 1; ARCHITECTURE.md\'s road; the desk\'s screens |\n')

edit('RUNBOOK.md', 1, '   /corpus/genealogies/vamsas (signed in) and /admin/desk-site.\n',
     "   /corpus/genealogies/vamsas (signed in) and /admin/desk-site.\n\n## 11 Dec, night: the guard; the credit's start; the 20 findings (VAMSA_FINDINGS_KEEP_2026_12_11, DOCS130_2026_12_11)\n\ndocs\\ASKS_2026-10-22.md, section 42; the plan in docs\\GRETIL_FIRST_2026-12-11.md. In this order:\n\n1. `python scripts\\patch_vamsa_findings_keep_2026_12_11.py --check`, then without; `python scripts\\patch_docs130_2026_12_11.py\n   --check`, then without; `python -m unittest tests.test_vamsa_findings_keep_2026_12_11\n   tests.test_vamsa_findings_pin_2026_12_11 tests.test_vamsa_findings_2026_11_19 tests.test_docs130_2026_12_11`;\n   release.ps1 with COMMIT_MSG_findingskeep_20261211.txt (the dry run, then -Apply once).\n2. In .env: SA_CLAUDE_CREDIT_SINCE=2026-12-11 and SA_CLAUDE_CREDIT_USD=190; `python scripts\\claude_engine.py\n   --credit` (about $190 left, until 2027-01-08).\n3. Read exports\\vamsa_findings.md. The 20 proposed are solar:2-5, haihaya:1-5, turvasu:1-5 and puru:1-6; pass the\n   ones you accept to `python scripts\\vamsa_findings.py --approve` and the others to `--drop` (comma-separated, as\n   solar:2,solar:3); `--report` (0 proposed); `python scripts\\index_sync.py --dynasty-works every --apply`.\n4. The plan's four decisions (docs\\GRETIL_FIRST_2026-12-11.md, the last section).\n")

edit('tests/test_docs129_2026_12_11.py', 1, '        t = self.text("docs/ASKS_2026-10-22.md")\n        s = t[t.index("## 41. 11 Dec, evening"):]\n        self.assertIn("**Done in full? No.**", s)\n        self.assertEqual(s.count("\\n| 11 Dec |"), 7)',
     '        t = self.text("docs/ASKS_2026-10-22.md")\n        s = t[t.index("## 41. 11 Dec, evening"):]\n        s = s[:s.index("\\n## 42.")] if "\\n## 42." in s else s   # DOCS130_2026_12_11: section 42 follows\n        self.assertIn("**Done in full? No.**", s)\n        self.assertEqual(s.count("\\n| 11 Dec |"), 7)')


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

