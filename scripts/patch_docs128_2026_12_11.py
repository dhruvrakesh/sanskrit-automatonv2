#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_docs128_2026_12_11.py  (2026-12-11)  DOCS128_2026_12_11

The documents of 11 Dec: docs/ASKS_2026-10-22.md section 40 (the findings pinned, the aligner's two fixes, the
checker's rules; the desk since 20 Nov; the dashboards), docs/STATE_2026-10-18.md section 62, RUNBOOK.md "11 Dec".

  python scripts\\patch_docs128_2026_12_11.py --check
  python scripts\\patch_docs128_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS128_2026_12_11'
TAG = 'docs128'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS127_2026_11_20', 'docs/STATE_2026-10-18.md': 'DOCS127_2026_11_20', 'RUNBOOK.md': 'DOCS127_2026_11_20'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, '| 20 Nov | The tests | The automaton: test_entity_allowance (8), the module suite on a copy (the same 48 failing as before: 40 flask, 3 indic, 5 environment); C30b in PGlite (PostgreSQL 17.5): B1, the change, A1, the refusal for one who is not the super admin, the same answer as C30, a second paste, C30 again (its rollback) | You: python -m unittest tests.test_entity_allowance_2026_11_20 tests.test_docs127_2026_11_20 |\n',
     '| 20 Nov | The tests | The automaton: test_entity_allowance (8), the module suite on a copy (the same 48 failing as before: 40 flask, 3 indic, 5 environment); C30b in PGlite (PostgreSQL 17.5): B1, the change, A1, the refusal for one who is not the super admin, the same answer as C30, a second paste, C30 again (its rollback) | You: python -m unittest tests.test_entity_allowance_2026_11_20 tests.test_docs127_2026_11_20 |\n\n## 40. 11 Dec: the findings pinned, the aligner\'s two errors, the checker\'s rules; the desk since 20 Nov; the dashboards (DOCS128_2026_12_11)\n\nAsked on 11 Dec, 10:30, and again at 13:51 with five screens and an export: "are we done in full? give me a layperson\'s\none pager for my erp team so that they can use the features developed/solidified/triangulated over the past months",\nthe context revived from the documents, the code, the database, the edge functions and the logs, the pending work, the\nPowerShell and SQL, "do all dashboards reflect present state of implementation and our local/cloud sanskritic brain and\nwiring". Read, read only: the backups context_20261126.db and context_20261211.db (copies, immutable: usage_log,\nbudget_state, the tables\' sizes); D:\\backups\\maintenance_log.txt, backup_log.txt, the mirror\'s and the Corner worker\'s\nlogs, the dashboard\'s log of 8 Dec; the asks 1 to 39, STATE, the RUNBOOK, ARCHITECTURE.md, ADMIN_REWIRE; dashboard.py,\ndashboard_static.html, vamsa.html, hub.py; Srangam\'s App.tsx, AdminLayout.tsx, Dashboard.tsx, DeskSite.tsx,\nCorpusStartSection.tsx, CorpusHome.tsx and its 37 edge functions; data\\vamsa_read, data\\vamsa_findings; both\nrepositories\' .git.\n\n**Done in full? No.** Done: the findings pinned to the generations they were read against, the aligner\'s two fixes and\nthe checker\'s rules, built, tested and reviewed by an independent reader; the desk\'s three weeks read; the dashboards\naudited; the team\'s one-pager (https://claude.ai/artifact/836i86dFy8ucFyE5eXe2CY); C30b and C31\'s A2 confirmed on the\nsite. Left: the patches applied and released; the four dynasties whose findings move read again, once there is a\nClaude credit (the last one ended on 11 Dec); Srangam\'s Publish and its two pages seen; Raychaudhuri by person; A2, A3;\nthe dashboards\' gaps.\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 11 Dec | The findings pinned first | Built: VAMSA_FINDINGS_PIN_2026_12_11 (scripts\\patch_vamsa_findings_pin_2026_12_11.py). A reading keeps "gens" (each generation\'s name, its standing and its texts\' verses) and "aligned_at"; --pin keeps them once for the readings of 19 Nov, only when today\'s alignment is theirs (the pack\'s digest, or the alignment of 17 Nov 23:34:37 before the readings of 19 Nov 12:52 to 12:53). index_sync.py holds back a finding whose cited generation changed its name or its standing or lost a text\'s verse, or whose cited verse shows in another generation; it prints each; a reading without them, older than the alignment, is held whole. Nothing held: the rows and their hashes as before | You: the patch; python scripts\\vamsa_findings.py --pin |\n| 11 Dec | The aligner\'s two errors | Built: VAMSA_ALIGN_FIX_2026_12_11 (scripts\\patch_vamsa_align_fix_2026_12_11.py; it needs the pin\'s patch). A line is chosen by the names it shares, then its length, then the names given letter for letter: the Kurma\'s generation 3 is Yayati, not Ayati. After the last name two lines share, a gap goes before a mismatch of the same score: the Brahmanda\'s Samksheya is Kunti\'s son (generation 6 of the Haihayas, 7 of the Yadavas), no longer at the end. Run on a copy of data\\vamsa_read: 9 of 10 dynasties change, kroshtu not (a text\'s last kings now follow the last king it shares: the Magadha line\'s Sudhanvan in the Garuda and both Vishnus 9 to 5, the Pauravas\' Sudyu in the Vishnu and the Bhagavata 13 to 6, so the Pauravas run 25 to 28 generations); in all 57 agree, 39 mostly, 31 differ, 50 in one text. One step back, seen and left: three of the Linga\'s last four solar kings sit one generation lower, its Brhadashva beside the Bhagavata\'s Bhadrashva (two names alike at 0.89, above 0.82) | You: the patch, then python scripts\\vamsa_align.py |\n| 11 Dec | What the fixes do to the findings | Of the 20 approved, 4 cite a generation whose standing changed or a verse that moves: haihaya 2, puru 4, solar 5, turvasu 2. They are held off the site until those four dynasties are read again; the other 16 stay | You: once there is a Claude credit, --dynasty haihaya,puru,solar,turvasu --again --yes (about $0.30), then decide |\n| 11 Dec | The checker\'s rules | Built with the pin (VAMSA_FINDINGS_V3_2026_12_11): the prompt asks for no pack, ids, alignment or generation numbers in a finding\'s words (v3; a reading of v2 stays read, only --again reads it again); a warning, never a refusal, when a finding speaks of the desk or numbers a generation; a cited generation counts its texts\' verses as cited. On the 49 findings decided on 19 Nov it warns on 10, all dropped by a person, and on none approved | Done when the patch is applied |\n| 11 Dec | An independent review | Read by a second agent that had not seen them written: the patches replay to the files, the old rows and hashes are kept, 20,000 random alignments keep their best score (2,711 break a tie otherwise). Its fixes taken: the standing kept and compared; a verse moves only when its first generation (the one the site shows) moves (6 held became 4); a hand-made file cannot stop the sync; a failed call never overwrites a reading with findings; generation numbers kept out of the words; the son\'s order changes ties only; the aligner\'s patch needs the pin\'s patch alone | Done |\n| 11 Dec | The desk since 20 Nov | Spent $65.42: Claude Sonnet translation $58.89 (8 Dec $25.76, 9 Dec $33.13), Gemini $6.52 (vision OCR $3.32 from 20 Nov to 4 Dec, every result held as debris; translation $2.38; names $0.66; vectors $0.17). The Claude credit (claude_engine.py --credit, 13:50): $162.87 of $173.93 since 11 Nov, $11.06 left, ended on 11 Dec: nothing is sent. The cap: $180, $168.18 spent (set at the dashboard\'s start, 8 Dec 16:07:45). The names\' allowance held: "ASK (allowance)" 8 times from 9 to 11 Dec. English 36,215 to 49,287 passages; a new text (ramayana_ramayana1_bala, 141 passages, mirrored though the repair desk judges it 99.3% debris); the database grew 227.5 MB (13,072 vectors 159.6 MB). Maintenance: 7 Dec path 40,397 s, 11 Dec qa_scan 16,960 s; no backup on 23 Nov, 4 Dec, 7 Dec; drive D 87.5 GB free; 13 pre-repair backups hold 26.1 GB. The mirror: 198 of 209 runs clean, every one "equal". The Corner: no request since 29 Oct; one 401 on 11 Dec (the clock more than 5 minutes off) | You: who picked Sonnet on 8 Dec and set $180; a new Claude credit, or none |\n| 11 Dec | The site, checked by you at 13:50 | C30b applied (true). C31\'s A2: solar 4, lunar 1, yadu 0, haihaya 4, kroshtu 3, turvasu 1, druhyu 2, puru 2, kuru 2, magadha 1 (20 findings, 131 citations), law_with_words 0, synced 19 Nov 11:24 UTC. index_sync.py: "the site is current: 0 row(s)". Srangam: HEAD 808246d equal to origin after a fetch | You: Publish in Lovable; open /corpus/genealogies/vamsas and /admin/desk-site |\n| 11 Dec | "do all dashboards reflect present state" | No. The desk (127.0.0.1:5057): no page for the alignment (G6c), the findings (R1) or the site\'s sync; /vamsa draws only the indexes of October; Usage shows vamsa_read and vamsa_findings by their raw names; the tagline is of August. The site: /admin shows only the articles; /admin/desk-site does not count the findings and says "Sent every night" (it is every two hours); its AI card misses 7 functions that call AI without the ledger; the home\'s dynasty door names neither the 17 texts nor the vamsa page. No function uses Lovable\'s AI gateway (37 read) | Next: a read-only desk page for the alignment, the findings and the sync (12-hourly cache, as-of, Refresh); C30c (the findings\' count); A2, A3 |\n| 11 Dec | The team\'s one-pager | https://claude.ai/artifact/836i86dFy8ucFyE5eXe2CY (the pages, the admin, AI and money, access, where things stand, the wiring drawn) | Done |\n| 11 Dec | The tests | test_vamsa_findings_pin_2026_12_11 (15), test_vamsa_align_fix_2026_12_11 (9); test_vamsa_findings_2026_11_19 and test_vamsa_wayin_2026_11_18 told of the later patches; the module suite on a copy with the PC\'s backups beside the files (the same 48 failing: 40 flask, 3 indic, 5 environment) | You: the RUNBOOK\'s "11 Dec" |\n')

edit('docs/STATE_2026-10-18.md', 1, "| Next | the findings pinned to their generations; the aligner's two fixes; the checker's rules; the dynasties touched read again (about $0.25); Raychaudhuri by person; A2 and A3 |\n",
     '| Next | the findings pinned to their generations; the aligner\'s two fixes; the checker\'s rules; the dynasties touched read again (about $0.25); Raychaudhuri by person; A2 and A3 |\n\n## 62. 11 Dec: the findings pinned, the aligner\'s two fixes, the checker\'s rules (DOCS128_2026_12_11)\n\n| What | State |\n|---|---|\n| Verified | On copies: the pin (10 readings, 20 approved; none held against the alignment they were read on), the two fixes (Kurma generation 3 Yayati; Samksheya Kunti\'s son), 4 findings held after them; an independent review; the module suite, the same 48 failing. On the site (your checks, 13:50): C30b applied; C31\'s A2, 20 findings; the site current |\n| The asks | docs\\ASKS_2026-10-22.md section 40 |\n| Built | VAMSA_FINDINGS_PIN_2026_12_11 with VAMSA_FINDINGS_V3_2026_12_11 (scripts\\patch_vamsa_findings_pin_2026_12_11.py); VAMSA_ALIGN_FIX_2026_12_11 (scripts\\patch_vamsa_align_fix_2026_12_11.py); tests\\test_vamsa_findings_pin_2026_12_11.py, tests\\test_vamsa_align_fix_2026_12_11.py; DOCS128 |\n| Not verified | Who picked Sonnet on 8 Dec and set the cap to $180; Srangam 808246d published; the two pages seen live |\n| To do | the RUNBOOK\'s "11 Dec", in order |\n| Next | a Claude credit, then the four dynasties read again and decided; a desk page for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n')

edit('RUNBOOK.md', 1, '4. Publish Srangam (808246d); open /corpus/genealogies/vamsas (signed in) and /admin/desk-site (the super admin).\n',
     "4. Publish Srangam (808246d); open /corpus/genealogies/vamsas (signed in) and /admin/desk-site (the super admin).\n\n## 11 Dec: the findings pinned, the aligner's two fixes (VAMSA_FINDINGS_PIN_2026_12_11, VAMSA_ALIGN_FIX_2026_12_11, DOCS128_2026_12_11)\n\ndocs\\ASKS_2026-10-22.md, section 40. In this order (the pin before the new alignment):\n\n1. A copy first: data\\vamsa_findings and data\\vamsa_read\\aligned.json to D:\\backups\\vamsa_20261211.\n2. `python scripts\\patch_vamsa_findings_pin_2026_12_11.py --check`, then without; `python scripts\\vamsa_findings.py\n   --pin` (10 pinned); `python scripts\\index_sync.py --dynasty-works every` (the plan: nothing held, the site current).\n3. `python scripts\\patch_vamsa_align_fix_2026_12_11.py --check`, then without; `python scripts\\vamsa_align.py` (10\n   dynasties: 57 agree, 39 mostly, 31 differ, 50 in one work); `python scripts\\index_sync.py --dynasty-works every`\n   (4 findings held: haihaya 2, puru 4, solar 5, turvasu 2).\n4. `python scripts\\patch_docs128_2026_12_11.py --check`, then without; `python -m unittest\n   tests.test_vamsa_findings_pin_2026_12_11 tests.test_vamsa_align_fix_2026_12_11 tests.test_vamsa_findings_2026_11_19\n   tests.test_vamsa_findings_site_2026_11_19 tests.test_vamsa_wayin_2026_11_18 tests.test_docs128_2026_12_11`;\n   release.ps1 with COMMIT_MSG_alignfix_20261211.txt (the dry run, then -Apply once).\n5. `python scripts\\index_sync.py --dynasty-works every --apply` (or the mirror's next run); C31's A2 (solar 3, lunar 1,\n   haihaya 3, kroshtu 3, druhyu 2, puru 1, kuru 2, magadha 1; yadu and turvasu none: 16).\n6. Only with a Claude credit (`python scripts\\claude_engine.py --credit`): `python scripts\\vamsa_findings.py\n   --dynasty haihaya,puru,solar,turvasu` (the plan), then with `--again --yes` (about $0.30); `--report`; `--approve` /\n   `--drop` each; step 5 again.\n")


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

