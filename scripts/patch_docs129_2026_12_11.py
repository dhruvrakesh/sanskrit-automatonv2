#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_docs129_2026_12_11.py  (2026-12-11)  DOCS129_2026_12_11

The documents of 11 Dec, evening: docs/ASKS_2026-10-22.md section 41 (released and sent; what the findings say;
"nothing to publish?"; the Claude credit; Lovable's critical finding) and section 40's totals put right (62 agree,
35 mostly, 33 differ, 47 in one work); docs/STATE_2026-10-18.md section 63; RUNBOOK.md's totals put right and
"11 Dec, evening"; tests/test_docs128_2026_12_11.py reads section 40 up to section 41.

  python scripts\\patch_docs129_2026_12_11.py --check
  python scripts\\patch_docs129_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS129_2026_12_11'
TAG = 'docs129'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md', 'tests/test_docs128_2026_12_11.py']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS128_2026_12_11', 'docs/STATE_2026-10-18.md': 'DOCS128_2026_12_11', 'RUNBOOK.md': 'DOCS128_2026_12_11', 'tests/test_docs128_2026_12_11.py': 'DOCS128_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, '|---|---|---|---|\n| 11 Dec | The findings pinned first | Built: VAMSA_FINDINGS_PIN_2026_12_11 (scripts\\patch_vamsa_findings_pin_2026_12_11.py). A reading keeps "gens" (each generation\'s name, its standing and its texts\' verses) and "aligned_at"; --pin keeps them once for the readings of 19 Nov, only when today\'s alignment is theirs (the pack\'s digest, or the alignment of 17 Nov 23:34:37 before the readings of 19 Nov 12:52 to 12:53). index_sync.py holds back a finding whose cited generation changed its name or its standing or lost a text\'s verse, or whose cited verse shows in another generation; it prints each; a reading without them, older than the alignment, is held whole. Nothing held: the rows and their hashes as before | You: the patch; python scripts\\vamsa_findings.py --pin |\n| 11 Dec | The aligner\'s two errors | Built: VAMSA_ALIGN_FIX_2026_12_11 (scripts\\patch_vamsa_align_fix_2026_12_11.py; it needs the pin\'s patch). A line is chosen by the names it shares, then its length, then the names given letter for letter: the Kurma\'s generation 3 is Yayati, not Ayati. After the last name two lines share, a gap goes before a mismatch of the same score: the Brahmanda\'s Samksheya is Kunti\'s son (generation 6 of the Haihayas, 7 of the Yadavas), no longer at the end. Run on a copy of data\\vamsa_read: 9 of 10 dynasties change, kroshtu not (a text\'s last kings now follow the last king it shares: the Magadha line\'s Sudhanvan in the Garuda and both Vishnus 9 to 5, the Pauravas\' Sudyu in the Vishnu and the Bhagavata 13 to 6, so the Pauravas run 25 to 28 generations); in all 57 agree, 39 mostly, 31 differ, 50 in one text. One step back, seen and left: three of the Linga\'s last four solar kings sit one generation lower, its Brhadashva beside the Bhagavata\'s Bhadrashva (two names alike at 0.89, above 0.82) | You: the patch, then python scripts\\vamsa_align.py |\n| 11 Dec | What the fixes do to the findings | Of the 20 approved, 4 cite a generation whose standing changed or a verse that moves: haihaya 2, puru 4, solar 5, turvasu 2. They are held off the site until those four dynasties are read again; the other 16 stay | You: once there is a Claude credit, --dynasty haihaya,puru,solar,turvasu --again --yes (about $0.30), then decide |\n| 11 Dec | The checker\'s rules | Built with the pin (VAMSA_FINDINGS_V3_2026_12_11): the prompt asks for no pack, ids, alignment or generation numbers in a finding\'s words (v3; a reading of v2 stays read, only --again reads it again); a warning, never a refusal, when a finding speaks of the desk or numbers a generation; a cited generation counts its texts\' verses as cited. On the 49 findings decided on 19 Nov it warns on 10, all dropped by a person, and on none approved | Done when the patch is applied |',
     '|---|---|---|---|\n| 11 Dec | The findings pinned first | Built: VAMSA_FINDINGS_PIN_2026_12_11 (scripts\\patch_vamsa_findings_pin_2026_12_11.py). A reading keeps "gens" (each generation\'s name, its standing and its texts\' verses) and "aligned_at"; --pin keeps them once for the readings of 19 Nov, only when today\'s alignment is theirs (the pack\'s digest, or the alignment of 17 Nov 23:34:37 before the readings of 19 Nov 12:52 to 12:53). index_sync.py holds back a finding whose cited generation changed its name or its standing or lost a text\'s verse, or whose cited verse shows in another generation; it prints each; a reading without them, older than the alignment, is held whole. Nothing held: the rows and their hashes as before | You: the patch; python scripts\\vamsa_findings.py --pin |\n| 11 Dec | The aligner\'s two errors | Built: VAMSA_ALIGN_FIX_2026_12_11 (scripts\\patch_vamsa_align_fix_2026_12_11.py; it needs the pin\'s patch). A line is chosen by the names it shares, then its length, then the names given letter for letter: the Kurma\'s generation 3 is Yayati, not Ayati. After the last name two lines share, a gap goes before a mismatch of the same score: the Brahmanda\'s Samksheya is Kunti\'s son (generation 6 of the Haihayas, 7 of the Yadavas), no longer at the end. Run on a copy of data\\vamsa_read: 9 of 10 dynasties change, kroshtu not (a text\'s last kings now follow the last king it shares: the Magadha line\'s Sudhanvan in the Garuda and both Vishnus 9 to 5, the Pauravas\' Sudyu in the Vishnu and the Bhagavata 13 to 6, so the Pauravas run 25 to 28 generations); in all 62 agree, 35 mostly, 33 differ, 47 in one text (put right on 11 Dec, evening: DOCS129_2026_12_11). One step back, seen and left: three of the Linga\'s last four solar kings sit one generation lower, its Brhadashva beside the Bhagavata\'s Bhadrashva (two names alike at 0.89, above 0.82) | You: the patch, then python scripts\\vamsa_align.py |\n| 11 Dec | What the fixes do to the findings | Of the 20 approved, 4 cite a generation whose standing changed or a verse that moves: haihaya 2, puru 4, solar 5, turvasu 2. They are held off the site until those four dynasties are read again; the other 16 stay | You: once there is a Claude credit, --dynasty haihaya,puru,solar,turvasu --again --yes (about $0.30), then decide |\n| 11 Dec | The checker\'s rules | Built with the pin (VAMSA_FINDINGS_V3_2026_12_11): the prompt asks for no pack, ids, alignment or generation numbers in a finding\'s words (v3; a reading of v2 stays read, only --again reads it again); a warning, never a refusal, when a finding speaks of the desk or numbers a generation; a cited generation counts its texts\' verses as cited. On the 49 findings decided on 19 Nov it warns on 10, all dropped by a person, and on none approved | Done when the patch is applied |')

edit('docs/ASKS_2026-10-22.md', 2, '| 11 Dec | The tests | test_vamsa_findings_pin_2026_12_11 (15), test_vamsa_align_fix_2026_12_11 (9); test_vamsa_findings_2026_11_19 and test_vamsa_wayin_2026_11_18 told of the later patches; the module suite on a copy with the PC\'s backups beside the files (the same 48 failing: 40 flask, 3 indic, 5 environment) | You: the RUNBOOK\'s "11 Dec" |\n',
     '| 11 Dec | The tests | test_vamsa_findings_pin_2026_12_11 (15), test_vamsa_align_fix_2026_12_11 (9); test_vamsa_findings_2026_11_19 and test_vamsa_wayin_2026_11_18 told of the later patches; the module suite on a copy with the PC\'s backups beside the files (the same 48 failing: 40 flask, 3 indic, 5 environment) | You: the RUNBOOK\'s "11 Dec" |\n\n## 41. 11 Dec, evening: released and sent; what the findings say; the totals put right; the credit (DOCS129_2026_12_11)\n\nAsked on 11 Dec, 17:02, with nine screens (the release, the plan and the send, the Claude Console, Lovable, the\none-pager): "nothing to publish? are there any findings all this research and corelation led us to? are we done in\nfull?", the one-pager for the features of the past 3 to 5 days "IN READABLE ENGLISH AND HINGLISH", the standing prompt.\n\n**Done in full? No.** Done: the pin, the aligner\'s two fixes and the checker\'s rules released (68a32f1, then 6024a6a for\nthe new aligned.json) and sent (10 vamsa rows; the site\'s genealogies equal the desk\'s); 16 findings on the site, 4\nheld; the one-pager in English and Hinglish with what the research found; section 40\'s totals put right. Left: the new\nClaude credit set on the desk, then the four dynasties read again and decided; the two pages seen live; Lovable\'s\ncritical finding read (not "Fix"); Raychaudhuri by person; A2, A3; the desk\'s screens.\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 11 Dec | The release and the send | Your screens: 68a32f1 (26 files) pushed, verified equal to origin; the plan: "held back: solar finding 5: g:9 (Mandhata) was most, now differ; haihaya finding 2: g:6 (Sahamjit) was most, now differ; turvasu finding 2: g:5 (Marutta) was agree, now most; puru finding 4: v:hv:HV 23.109 was in generation 13, now 16"; "sent 10 row(s) (10 changed), deleted 0; the site\'s genealogies equal the desk\'s (10 tables)". vamsa_align.py run again at 16:58 (the same counts), its aligned.json released as 6024a6a and sent again (10 rows) | Done |\n| 11 Dec | Section 40\'s totals put right | vamsa_align.py on the PC: "10 dynasties aligned: 62 generations agree, 35 mostly, 33 differ, 47 in one work only", each dynasty as measured on the copy. Section 40 and the RUNBOOK had 57, 39, 31 and 50: the totals of an earlier version of the fix (a gap before every tied mismatch), not of the one released. Put right in both | Done |\n| 11 Dec | "nothing to publish?" | Nothing in Srangam\'s code changed since 808246d (19 Nov): the findings and the alignment go to the database by index_sync.py and the page reads them as they are, with no Publish. Lovable\'s Publish matters only if 808246d was never published: its dialog then offers it | You: Publish only if offered; open /corpus/genealogies/vamsas and /admin/desk-site |\n| 11 Dec | "are there any findings all this research and corelation led us to?" | Of 177 generations in 10 lines across 14 texts: 62 agree, 35 mostly, 33 differ, 47 in one text. The 20 approved findings, in short: firm ground (Ikshvaku son of Manu, Kuru son of Samvarana, Janamejaya son of Puru, Rishabha son of Kushagra, Kroshtu\'s son Vrjinivat, the Haihaya line from Sahasrajit); where the texts part (the heir after Vikukshi: Bana, Puranjaya or Kakutstha, the last two perhaps one king by Law\'s account and the Index; after Prithu the solar lists split and rejoin at Yuvanashva; which of Kuru\'s sons is heir, Parikshit or Jahnu (Law names Sudhanvan); the Kroshtu line\'s third and fourth generations; after Shashabindu); one king, two spellings (the Matsya\'s Rudrashrenya and Kanaka); two people, one name (Puru\'s son Janamejaya and Raychaudhuri\'s Janamejaya, Parikshit\'s son); the scholars\' lists of the five Haihaya branches, which differ in one name (Talajanghas, Sharyatas); an open question (the Bhojas and Gandhara, two branches of Druhyu or two traditions). Leads for a historian, approved by a person, not settled history | Done (the one-pager) |\n| 11 Dec | The one-pager in readable English and Hinglish | https://claude.ai/artifact/836i86dFy8ucFyE5eXe2CY: "New this week (7 to 11 Dec)" and "What the research found" added; the status table as it stands tonight; a second tab in Hinglish with the same sections. A second agent read both tabs against data\\vamsa_findings, aligned.json, the asks and the budget log: 16 slips, put right the same evening (C30b applied, not waiting; the cap a running total, not monthly; passages, not verses; 85 active texts, not 88; the research table\'s sources and wording; the Bala Kanda on the site, 99.3% debris) | Done |\n| 11 Dec | The Claude credit | claude_engine.py --credit at 13:50: $162.87 of $173.93 since 11 Nov, $11.06 left, ended on 11 Dec: nothing is sent. The Console at 17:00: organization credits $200.00, this month\'s spend $58.91 (the Sonnet translation of 8 and 9 Dec). The desk counts a credit only by .env\'s SA_CLAUDE_CREDIT_USD, SA_CLAUDE_CREDIT_SINCE and SA_CLAUDE_CREDIT_EXPIRES (claude_engine.py), never read here | You: the three lines (the RUNBOOK\'s "11 Dec, evening"), then --credit |\n| 11 Dec | Lovable: "1 critical finding" with "Fix" | Not opened in the screens. C30b is applied (true), so the C30 finding is answered by it; spatial_ref_sys stays as it is (C27). "Fix" and "Fix all" stay unpressed | You: open it; mark the C30 one with its reason, or say which it is |\n')

edit('docs/STATE_2026-10-18.md', 1, '| Next | a Claude credit, then the four dynasties read again and decided; a desk page for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n',
     '| Next | a Claude credit, then the four dynasties read again and decided; a desk page for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n\n## 63. 11 Dec, evening: released and sent; the totals put right (DOCS129_2026_12_11)\n\n| What | State |\n|---|---|\n| Verified | Your screens: 68a32f1 and 6024a6a pushed; 10 vamsa rows sent twice, the site equal to the desk; 4 findings held, 16 on the site; vamsa_align.py: 62 agree, 35 mostly, 33 differ, 47 in one work |\n| The asks | docs\\ASKS_2026-10-22.md section 41 |\n| Built | DOCS129 (section 40\'s totals put right; section 41; STATE 63; the RUNBOOK\'s "11 Dec, evening"); the one-pager\'s Hinglish tab |\n| Not verified | The new Claude credit\'s end date; Srangam\'s Publish; Lovable\'s critical finding |\n| To do | the RUNBOOK\'s "11 Dec, evening", in order |\n| Next | the four dynasties read again and decided; the desk\'s screens for the alignment, the findings and the sync; C30c; Raychaudhuri by person; A2 and A3 |\n')

edit('RUNBOOK.md', 1, '   --pin` (10 pinned); `python scripts\\index_sync.py --dynasty-works every` (the plan: nothing held, the site current).\n3. `python scripts\\patch_vamsa_align_fix_2026_12_11.py --check`, then without; `python scripts\\vamsa_align.py` (10\n   dynasties: 57 agree, 39 mostly, 31 differ, 50 in one work); `python scripts\\index_sync.py --dynasty-works every`\n   (4 findings held: haihaya 2, puru 4, solar 5, turvasu 2).\n4. `python scripts\\patch_docs128_2026_12_11.py --check`, then without; `python -m unittest',
     '   --pin` (10 pinned); `python scripts\\index_sync.py --dynasty-works every` (the plan: nothing held, the site current).\n3. `python scripts\\patch_vamsa_align_fix_2026_12_11.py --check`, then without; `python scripts\\vamsa_align.py` (10\n   dynasties: 62 agree, 35 mostly, 33 differ, 47 in one work; DOCS129_2026_12_11 put this right); `python scripts\\index_sync.py --dynasty-works every`\n   (4 findings held: haihaya 2, puru 4, solar 5, turvasu 2).\n4. `python scripts\\patch_docs128_2026_12_11.py --check`, then without; `python -m unittest')

edit('RUNBOOK.md', 2, '   `--drop` each; step 5 again.\n',
     '   `--drop` each; step 5 again.\n\n## 11 Dec, evening: the new Claude credit; the four dynasties read again (DOCS129_2026_12_11)\n\ndocs\\ASKS_2026-10-22.md, section 41. In this order:\n\n1. `python scripts\\patch_docs129_2026_12_11.py --check`, then without; `python -m unittest tests.test_docs129_2026_12_11\n   tests.test_docs128_2026_12_11`; release.ps1 with COMMIT_MSG_docs129_20261211.txt (the dry run, then -Apply once).\n2. The Claude credit: in .env (Notepad; no line is read here) set SA_CLAUDE_CREDIT_USD=190 (the $200 less the $10 kept\n   back, as before), SA_CLAUDE_CREDIT_SINCE=2026-12-11 and SA_CLAUDE_CREDIT_EXPIRES to the end date the Console\'s\n   Billing page gives this credit; then `python scripts\\claude_engine.py --credit` (it should say about $190 left and\n   not "EXPIRED").\n3. `python scripts\\vamsa_findings.py --dynasty haihaya,puru,solar,turvasu --again --yes` (about $0.30); `python\n   scripts\\vamsa_findings.py --report`; read exports\\vamsa_findings.md; `--approve` / `--drop` each new finding.\n4. `python scripts\\index_sync.py --dynasty-works every`, then with `--apply`; C31\'s A2.\n5. Lovable: open the critical finding; never "Fix" or "Fix all"; Publish only if it offers changes; open\n   /corpus/genealogies/vamsas (signed in) and /admin/desk-site.\n')

edit('tests/test_docs128_2026_12_11.py', 1, '        t = self.text("docs/ASKS_2026-10-22.md")\n        s = t[t.index("## 40. 11 Dec"):]\n        self.assertIn("**Done in full? No.**", s)\n        self.assertEqual(s.count("\\n| 11 Dec |"), 10)',
     '        t = self.text("docs/ASKS_2026-10-22.md")\n        s = t[t.index("## 40. 11 Dec"):]\n        s = s[:s.index("\\n## 41.")] if "\\n## 41." in s else s   # DOCS129_2026_12_11: section 41 follows\n        self.assertIn("**Done in full? No.**", s)\n        self.assertEqual(s.count("\\n| 11 Dec |"), 10)')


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

