#!/usr/bin/env python3
# -*- coding: ascii -*-
"""


patch_docs131_2026_12_11.py  (2026-12-11)  DOCS131_2026_12_11

The documents of 11 Dec, late: docs/ASKS_2026-10-22.md section 43 (your four decisions; the e-text first built:
GRETIL_FIRST_P0, WITNESS_FIRST, WITNESS_BATCH, WITNESS_RELEASE; one frontend), docs/STATE_2026-10-18.md section 65,
RUNBOOK.md "11 Dec, late", and the decisions answered in docs/GRETIL_FIRST_2026-12-11.md. The frontend plan itself is
a new file, docs/FRONTEND_ONE_2026-12-11.md.

  python scripts\\patch_docs131_2026_12_11.py --check
  python scripts\\patch_docs131_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS131_2026_12_11'
TAG = 'docs131'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md', 'docs/GRETIL_FIRST_2026-12-11.md']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS130_2026_12_11', 'docs/STATE_2026-10-18.md': 'DOCS130_2026_12_11', 'RUNBOOK.md': 'DOCS130_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, '| 11 Dec | The chain that made the findings, and a page for it | Traced: the scholars\' shelf (12,211 Index kinships, 6,310 Raychaudhuri and 3,409 Law claims, $13.00); vamsa_read (11,378 verses, 10,660 statements, 9,496 verified, $11.19); vamsa_align (177 generations); vamsa_join (517 rows); vamsa_findings (pack, Sonnet, checks, a person, the pin; $0.38); index_sync every 2 hours; the vamsa page. Drawn in the one-pager\'s tab "How findings are made" with its numbers. ARCHITECTURE.md\'s "genealogies\' road" (206-232) is out of date (no shelf, no pin, "nightly") | Next: ARCHITECTURE.md brought up to date; a page on the site (Srangam kit) with the drawing, the counts and an as-of time |\n',
     '| 11 Dec | The chain that made the findings, and a page for it | Traced: the scholars\' shelf (12,211 Index kinships, 6,310 Raychaudhuri and 3,409 Law claims, $13.00); vamsa_read (11,378 verses, 10,660 statements, 9,496 verified, $11.19); vamsa_align (177 generations); vamsa_join (517 rows); vamsa_findings (pack, Sonnet, checks, a person, the pin; $0.38); index_sync every 2 hours; the vamsa page. Drawn in the one-pager\'s tab "How findings are made" with its numbers. ARCHITECTURE.md\'s "genealogies\' road" (206-232) is out of date (no shelf, no pin, "nightly") | Next: ARCHITECTURE.md brought up to date; a page on the site (Srangam kit) with the drawing, the counts and an as-of time |\n\n## 43. 11 Dec, late: your four decisions; the e-text first built; one frontend, online and offline (DOCS131_2026_12_11)\n\nAsked on 11 Dec, 18:39, with an export (30 findings on the site), the .env screen (SA_CLAUDE_CREDIT_USD=190,\nSA_CLAUDE_CREDIT_SINCE=2026-12-11, SA_CLAUDE_CREDIT_EXPIRES=2027-01-08), 67b9090 pushed and the credit "$0.11 spent\nof $190.00 ... $189.89 left": "1. The rule for using the GRETIL copy ... - is it efficient and accurate? take care of\nall ui/ux/ 2. Whether Hindi is required before release. - no 3. Translation order and a spending ceiling before the\ncredit ends on 8 Jan. - we have 200 usd till Jan 8, 2027 4. Whether GRETIL texts go on the site. - common frontend\nonline and offline apps and plan well". Built by four agents on a copy of the scripts; read by two other agents who\ndid not write them; measured on the backup context_20261211.db (immutable). No model was called and nothing was sent.\n\n**Done in full? No.** Built and reviewed: Phase 0 (GRETIL_FIRST_P0_2026_12_11), Phase 1 and its desk page\n(WITNESS_FIRST_2026_12_11), Phase 2\'s batch translator (WITNESS_BATCH_2026_12_11), Phase 3\'s release to the site\n(WITNESS_RELEASE_2026_12_11, C32 and the site\'s credit line), and the plan for one frontend\n(docs\\FRONTEND_ONE_2026-12-11.md). Left: you apply and release them; you confirm, text by text, on /witness-first; C32\nand the site\'s change; a trial batch, then the order below; the offline app, in phases, later.\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 11 Dec | 1. The rule (90% of the scan, under 5% of passages that matter): "is it efficient and accurate?" | Measured on all 16 witnesses (about 90 s, free). Cheap to run, but as worded it decides nothing: it adopts none (12 "the scan stays the base", 3 unsure, 1 with no scan in the database). A whole passage counts as different when one of its 10 to 50 words is, so the share follows the passages\' length (Nirukta 81%, Yama 8.6%). By words: where both OCR readings of the print agree, the same-edition texts differ from GRETIL on 0.5 to 1.9% of words, but 5 to 13% of words are unsure (the two readings disagree), and where Tesseract also read a flagged word it confirmed the difference 13 to 40% of the time. The proposed rule, shown beside yours: at least 90% of the scan and an estimated 3% or less of words (the unsure words taken to differ at that confirmed rate): adopt 2 (Yama 1.4%, Parashara 1.8%), the scan stays 10 (Narasimha 3.3%, Surya 6.0%, Markandeya 7.2%; the other editions far above), unsure 3 (Manu and Yajnavalkya have one reading only: vision of all their pages, about $0.80 and $0.29 of Gemini; Bodhicaryavatara\'s scan is unreadable), no scan 1 (Satapatha Madhyandina). The review also found that the first "spelling only" class hid meaning changes (naraH uttamaH beside naraH adhamaH): now only named folds count as spelling | You: `--show 20` for Yama, Parashara and Narasimha, then Confirm on /witness-first. Nothing is adopted until you do |\n| 11 Dec | "take care of all ui/ux" | The desk page /witness-first (linked from /sources): for each text the coverage and the four classes as bars, both verdicts side by side ("Your rule (whole passages)", "By words (proposed)"), the reason and the edition note, the pages to read, what differs, Confirm adopt, Confirm scan and Undo, the PowerShell beside each button; "Measure again" runs as a desk job. The confirm route is local only and takes JSON from the same origin | You: the patch |\n| 11 Dec | 2. Hindi before release: "no" | repair_text.py --release: an e-text witness (a code with __w_) is released on its English (95% of its passages); a scan still needs both; it prints the rule it applied. text_path.py asks a witness for "Finish EN" only | You: the patch |\n| 11 Dec | 3. "we have 200 usd till Jan 8, 2027" | The desk counts $190 ($189.89 left on your screen). scripts\\witness_batch.py: English only, Sonnet by the Batch API (half price, up to 24 hours), the fixed prompt cached for an hour; a plan is free; a submission needs --usd and --yes, keeps $15 back, budgets as if the cache never hits, refuses within 2 days of 8 Jan, never sends a witness twice, and sends only a witness you confirmed "adopt", one you released, or one you name with --force-undecided. Estimated from 21,736 measured Sonnet calls: Yama and Parashara 1,025 passages, about $2.94 (at most $3.59); Narasimha, if you adopt it after reading, 3,585, about $11.27 (at most $13.56); the Satapatha Madhyandina (a text of its own) 7,173, about $32.26 (at most about $38); the Rgveda (GRETIL\'s padapatha, a text of its own) 10,563, about $38.67 (at most $45.41). All four: about $85, at most about $101 of the $175 room | You: a trial of 50 passages, then the RUNBOOK\'s order |\n| 11 Dec | 4. The site: "common frontend online and offline apps and plan well" | corpus_sync.py sends a witness once it is released, its licence is known and allowed (GRETIL: CC BY-NC-SA 4.0) and the site can show its credit (C32); never B. C. Law, never the Mahabharata e-text\'s Sanskrit; it never withdraws a scan by itself (it prints the command). C32 (docs\\cloud\\C32_WITNESS_CREDIT.sql): corpus.docs.credit, corpus_ingest keeps it, corpus_reader_credits. The site: a "GRETIL e-text" badge and the credit line in CorpusDoc, CorpusProse and LibraryShelves, read through src/lib only (handover\\srangam_witness_credit_2026_12_11.diff). One frontend: docs\\FRONTEND_ONE_2026-12-11.md (the same React app built twice; offline, a read-only reader pack and a loopback reader server) | You: C32, the site\'s change, then the sync. Two decisions: MBh01\'s Sanskrit (BORI\'s e-text, coded as a scan, outside this rule) and the Gandharva scan beside its witness |\n| 11 Dec | Phase 0: the waste stopped | repair_auto.py leaves a scan with an e-text witness out of the paid vision rounds (not its free steps) unless you confirmed "scan"; a refused translation is asked once a day, not held. translate_passages.py: one translation per text (a scan or its witness is refused while the other has the translation, unless you confirmed it, --both or SA_ALLOW_BOTH=1). text_path.py charts the e-text first | You: the patch |\n')

edit('docs/STATE_2026-10-18.md', 1, "| Next | the 20 findings decided; the plan's decisions, then its Phase 0 and Phase 1; ARCHITECTURE.md's road; the desk's screens |\n",
     '| Next | the 20 findings decided; the plan\'s decisions, then its Phase 0 and Phase 1; ARCHITECTURE.md\'s road; the desk\'s screens |\n\n## 65. 11 Dec, late: the e-text first built; one frontend planned (DOCS131_2026_12_11)\n\n| What | State |\n|---|---|\n| Verified | Your screens: 67b9090 pushed; the credit $0.11 of $190.00, $189.89 left, until 2027-01-08; 30 findings on the site. On a copy: the four patches, in order, and their tests; the module suite (the failures are the copy\'s: indic_transliteration not installed, no .gitignore); the measurement and the batch plan on the backup |\n| The asks | docs\\ASKS_2026-10-22.md section 43 |\n| Built | GRETIL_FIRST_P0_2026_12_11; WITNESS_FIRST_2026_12_11 (scripts\\witness_first.py, /witness-first); WITNESS_BATCH_2026_12_11 (scripts\\witness_batch.py); WITNESS_RELEASE_2026_12_11 (corpus_sync.py, C32, the site\'s credit); docs\\FRONTEND_ONE_2026-12-11.md; DOCS131 |\n| Not verified | The Batch API live (the 1-hour cache\'s ttl, a create without retries, the list); C32 on the live database (parsed only); the site\'s change in a browser (its tests could not run here); the cache\'s real hit rate |\n| To do | the RUNBOOK\'s "11 Dec, late", in order |\n| Next | the trial batch; the confirmed texts; C32 and the release; the offline app\'s Phase 0 (the reader pack); ARCHITECTURE.md\'s road; C30c |\n')

edit('RUNBOOK.md', 1, "4. The plan's four decisions (docs\\GRETIL_FIRST_2026-12-11.md, the last section).\n",
     '4. The plan\'s four decisions (docs\\GRETIL_FIRST_2026-12-11.md, the last section).\n\n## 11 Dec, late: the e-text first; your four decisions (GRETIL_FIRST_P0, WITNESS_FIRST, WITNESS_BATCH, WITNESS_RELEASE, DOCS131_2026_12_11)\n\ndocs\\ASKS_2026-10-22.md, section 43; docs\\GRETIL_FIRST_2026-12-11.md; docs\\FRONTEND_ONE_2026-12-11.md. In this order:\n\n1. From the repository\'s folder, with no desk job running:\n   `python scripts\\patch_gretil_first_p0_2026_12_11.py --check`, then without;\n   `python scripts\\patch_witness_first_page_2026_12_11.py --check`, then without;\n   `python scripts\\patch_witness_batch_2026_12_11.py --check`, then without;\n   `python scripts\\patch_witness_release_2026_12_11.py --check`, then without;\n   `python scripts\\patch_docs131_2026_12_11.py --check`, then without;\n   `python -m unittest tests.test_gretil_first_p0_2026_12_11 tests.test_witness_first_2026_12_11\n   tests.test_source_pick_2026_11_13 tests.test_witness_batch_2026_12_11 tests.test_witness_release_2026_12_11\n   tests.test_scholar_mirror_2026_10_18 tests.test_etext_witness_2026_10_11 tests.test_docs131_2026_12_11\n   tests.test_docs130_2026_12_11`;\n   release.ps1 with COMMIT_MSG_gretilfirst_20261211.txt (the dry run, then -Apply once); restart the dashboard.\n2. Measure (free): `python scripts\\witness_first.py`; open http://127.0.0.1:5057/witness-first.\n3. Decide, text by text, on the page (or here). The two the words rule adopts, and Narasimha (3.3%, just over):\n   `python scripts\\witness_first.py --doc smriti_18yama_smriti --show 20`, then\n   `python scripts\\witness_first.py --confirm smriti_18yama_smriti --as adopt`; the same for smriti_13parashara_smriti\n   and, if it reads well to you, upapurana_narasimha_purana. The Satapatha Madhyandina, a text of its own:\n   `python scripts\\witness_first.py --confirm satapatha_madhyandina__w_gretil --as adopt`. A scan whose vision repair\n   should go on as before (the rounds now leave witnessed scans out): `python scripts\\witness_first.py --confirm\n   markandeya_purana --as scan` (the same for any other whose verdict is "the scan stays the base").\n4. The credit (free): `python scripts\\claude_engine.py --credit`; the plan: `python scripts\\witness_batch.py\n   --all-adopted`.\n5. A trial (about $0.20): `python scripts\\db_backup.py "data\\context.db" "D:\\backups\\context_pre_witnessbatch_20261212.db"`;\n   `python scripts\\witness_batch.py --doc smriti_13parashara_smriti__w_gretil --limit 50 --submit --usd 1 --yes`;\n   `python scripts\\witness_batch.py --status` until it has ended (most batches end within an hour), then\n   `python scripts\\witness_batch.py --collect --yes`; read the 50 in the Library; `--status` shows the cache\'s hits.\n6. If the trial reads well: `python scripts\\witness_batch.py --all-adopted --submit --usd 60 --yes` (what you\n   confirmed "adopt": with Yama, Parashara, Narasimha and the Satapatha about $47, at most about $55), then\n   `python scripts\\witness_batch.py --collect --yes` when it has ended. The Rgveda (GRETIL\'s padapatha) as a text of\n   its own, if you want it: `python scripts\\witness_batch.py --doc 476948-Rgveda-samhita_Vol-ii__w_gretil\n   --force-undecided --submit --usd 50 --yes`. The last submission by 6 Jan 2027.\n7. The site: paste docs\\cloud\\C32_WITNESS_CREDIT.sql in the Lovable Cloud SQL editor, block 1, then block 2,\n   then block 3 (one block a paste); in D:\\srangam-42267: `git apply --check\n   "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\handover\\srangam_witness_credit_2026_12_11.diff"`, then without\n   --check; `npm test -- text-credit` (if Node is installed); commit and push; Publish in Lovable (never "Fix" or "Fix all").\n8. The release (free): `python scripts\\repair_text.py --doc Astadhyayi__w_gretil --release`, the same for\n   smriti_17gautama_smriti__w_gretil and smriti_14manu_smriti_seg__w_gretil (gandharva_veda_natya_shastra__w_gretil\n   after your decision); `python scripts\\corpus_sync.py` (read its WITNESS: lines), then `python scripts\\corpus_sync.py\n   --apply --max-mb 50` until it sends nothing; C32\'s block 3.\n')

edit('docs/GRETIL_FIRST_2026-12-11.md', 1, '4. Publishing the witnesses on the site with their GRETIL credit, or keeping them on the desk.\n',
     '4. Publishing the witnesses on the site with their GRETIL credit, or keeping them on the desk.\n\n## The decisions, 11 Dec, 18:39 (DOCS131_2026_12_11)\n\n1. The rule: asked "is it efficient and accurate?". Measured on all 16 witnesses: as worded it adopts none; by words\n   (the proposed rule, shown beside it on /witness-first) it adopts 2 (Yama, Parashara); Narasimha is just over. Nothing is adopted until the owner confirms a\n   text (data\\witness_confirmed.jsonl). docs\\ASKS_2026-10-22.md, section 43.\n2. Hindi before release: no. A witness is released on its English.\n3. The credit: $190 until 8 Jan 2027; the Batch API, a trial first, then what the owner confirms (with the texts of their own);\n   $15 kept back; the last submission by 6 Jan.\n4. The site: yes, with the GRETIL credit (C32), and one frontend for the site and an offline app\n   (docs\\FRONTEND_ONE_2026-12-11.md).\n')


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

