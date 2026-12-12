#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
patch_docs132_2026_12_11.py  (2026-12-11)  DOCS132_2026_12_11

The documents of 11 Dec, before midnight: docs/ASKS_2026-10-22.md section 44 (the Shatapatha; one translation per
passage; the untouched texts; the screens), docs/STATE_2026-10-18.md section 66, RUNBOOK.md "11 Dec, before midnight",
and a note in docs/GRETIL_FIRST_2026-12-11.md. The inventory itself is a new file, docs/UNTOUCHED_2026-12-11.md.

  python scripts\\patch_docs132_2026_12_11.py --check
  python scripts\\patch_docs132_2026_12_11.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS132_2026_12_11'
TAG = 'docs132'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md', 'docs/GRETIL_FIRST_2026-12-11.md']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS131_2026_12_11', 'docs/STATE_2026-10-18.md': 'DOCS131_2026_12_11', 'RUNBOOK.md': 'DOCS131_2026_12_11', 'docs/GRETIL_FIRST_2026-12-11.md': 'DOCS131_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, '| 11 Dec | Phase 0: the waste stopped | repair_auto.py leaves a scan with an e-text witness out of the paid vision rounds (not its free steps) unless you confirmed "scan"; a refused translation is asked once a day, not held. translate_passages.py: one translation per text (a scan or its witness is refused while the other has the translation, unless you confirmed it, --both or SA_ALLOW_BOTH=1). text_path.py charts the e-text first | You: the patch |\n',
     '| 11 Dec | Phase 0: the waste stopped | repair_auto.py leaves a scan with an e-text witness out of the paid vision rounds (not its free steps) unless you confirmed "scan"; a refused translation is asked once a day, not held. translate_passages.py: one translation per text (a scan or its witness is refused while the other has the translation, unless you confirmed it, --both or SA_ALLOW_BOTH=1). text_path.py charts the e-text first | You: the patch |\n\n## 44. 11 Dec, before midnight: the Shatapatha; one translation per passage; the untouched texts; the screens (DOCS132_2026_12_11)\n\nAsked on 11 Dec, 21:25, with a screen of the desk\'s Library (2015_405693_Shatpath-Brahmanam: 320 pages, "path: done",\n"SC 117 - 84 passed - 29 flagged") after releasing 41f0a5a: "WE HAVE A SUBSTANTIAL SHATAPATHA BRAHMANA TRANSLATION ..\nWHY ARE WE DISREGARDING THAT.. SHOULD WE NOT FOCUS ON INGESTING THOSE DOCUMENTS THAT ARE YET TO BE TOUCHED RATHER THAN\nREPEATING TEXTS. ALSO IS LOCAL AND ONLINE UI/UX UPDATED OR ARE WE PUUSYFOOTING AROUND THAT?". Read by three agents and\nbuilt by two, read again by an agent who did not write the code; measured on the backup context_20261211.db\n(immutable). Nothing was sent to a model; nothing was written to the database.\n\n**Done in full? No.** Built and reviewed: TRANSLATED_ELSEWHERE_2026_12_11 (one translation per passage), DESK_BATCHES_2026_12_11\n(the desk\'s menus, /batches, the GRETIL chips), the site\'s two kits (ADMIN_STATUS_C30C and WITNESS_CREDIT, with\ndocs\\cloud\\C30c_admin_status_findings_2026-12-11.sql), the inventory (docs\\UNTOUCHED_2026-12-11.md). Left: you apply and\nrelease them; the free ingestion; the paid queue, a trial first; C30c, C32 and the two kits on the site; the desk\'s\nscreens for the alignment, the findings and the sync.\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 11 Dec | "WE HAVE A SUBSTANTIAL SHATAPATHA BRAHMANA TRANSLATION .. WHY ARE WE DISREGARDING THAT" | It was not counted, and it should have been. 2015_405693_Shatpath-Brahmanam is Kanda 14.4-14.9 (the Brihadaranyaka) with Vasudevabrahma\'s Vasudevaprakashika (its title page, page 1; its colophon, page 157; the running head "sayanabhashyasametam" is the series\' title): 2,441 passages, 2,230 in English. satapatha_madhyandina__w_gretil is GRETIL\'s Madhyandina, Kandas 1-11, 13 and 14 (GRETIL has no Kanda 12): 7,173 passages, none in English. Section 43\'s plan would have sent all 7,173 and paid again for Kanda 14.4-14.9 (about 540 passages). With the rule below the Satapatha sends 6,645 ($30.00, at most $34.25) and leaves out 528 that are already in English (nearly all in 14.4-14.9; a few in 11.6, Sakalya\'s dialogue, which the Brihadaranyaka also has, and Yajus mantras quoted in the Brahmana) | You: the patch; then the queue below |\n| 11 Dec | "RATHER THAN REPEATING TEXTS" | TRANSLATED_ELSEWHERE_2026_12_11: scripts\\elsewhere.py finds, for a text, the passages already in full English in ANOTHER text on the desk (7-akshara anchors on both sides folded alike, at least 25% of them within 3 pages, 70% of the aksharas aligned, a neighbour agreeing; the other English must be full: translation_qa 0.7 or more, at least as long as its own Sanskrit, and at least half the length of what it covers; scholarly English counts unless flagged), and the short runs between two such passages when they line up with that English ("inside a translated span"). witness_batch.py and translate_passages.py leave them out; the rest of a text may go without your "adopt"; a text whose own scan or witness is already translated is still refused when more than 2% would be paid again; --include-elsewhere and --include-from restore them. Measured: the Satapatha\'s 14.4-14.9 found 94.3%, the Markandeya\'s 1-15 88.7%, Manu 98.7%, the Natyashastra 78-97%; unrelated texts 0; nothing wrongly left out on these pairs. repair_auto.py reads "nothing to translate" as done for the day and still runs the Hindi step. `python scripts\\elsewhere.py --doc ... --list` shows every passage left out and where its English is | You: the patch |\n| 11 Dec | "INGESTING THOSE DOCUMENTS THAT ARE YET TO BE TOUCHED" | The disk read folder by folder: only two files were never ingested: Saradatilaka Tantra II (653 pages, Chaukhamba 2001: desk only) and the Kashi Sanskrit Series Surya Siddhanta (the download is cut off: download it again). The rest of the untouched work is texts in the database without English: the Markandeya\'s adhyayas 16-18 and 32-80 (in GRETIL only), the Samba and Saura Puranas (vision paid, not yet re-ingested, page-sized passages), the Vrddha-Harita (its 201 page PDFs sit under the old name smriti_16harita_smriti), the Padma Purana\'s Patala Khanda (words not separated: no script splits them), Lalitavistara and the Rgveda\'s Aufrecht samhita (both in GRETIL\'s local zip, not ingested). The ranked table, the overlaps and the verified commands: docs\\UNTOUCHED_2026-12-11.md | You: the free steps (RUNBOOK) |\n| 11 Dec | Paid twice before tonight | The Natyashastra is in English three times (the scan 876, its GRETIL copy 4,399, the Gaekwad volume with Abhinavagupta 2,914), the Nirukta twice (2,031 and 647). From now on the rule above leaves such passages out | None |\n| 11 Dec | Rights found on the way | ramayana_ramayana1_bala (on the site): its page 1 reads "(c) 2003 Cosmic Software ... on-line use only": withdraw it and use GRETIL\'s Ramayana (CC BY-NC-SA 4.0; all seven kandas); vision spent on it since 03:34 stops with the withdrawal. MBh01 (BORI\'s e-text, coded as a scan) still goes to signed-in readers: your decision | You: the withdrawal (RUNBOOK); MBh01 |\n| 11 Dec | "IS LOCAL AND ONLINE UI/UX UPDATED" | Not enough, and the audit says so. The desk: one new page tonight (/witness-first), in no menu; the menus last changed on 25 Oct; no screen for the batches, the credit or the genealogy alignment, findings and sync. The site: no code change since 808246d (19 Nov); only data. Built tonight: DESK_BATCHES_2026_12_11 ("E-text first" under Texts and "Batches" under Translate; /batches: the credit and its room, the ledger, the last plan with its full text and its warnings, each witness\'s next command; "Plan again (free)"; GRETIL chips on the Library rows); the site\'s ADMIN_STATUS_C30C kit (the Desk and site page: "every 2 hours", "Our findings" counted) with its SQL, and the WITNESS_CREDIT kit (the same change as the diff, in the house\'s kit form; it replaces the git apply) | You: the patch; the SQL and the two kits; Publish |\n| 11 Dec | The credit ($175 of room until 8 Jan) | The queue, texts nobody has translated first: the Markandeya\'s gap 2,840 passages $8.40 (at most $10.22); the Satapatha 6,645 $30.00 ($34.25); the Yajnavalkya 1,032 $3.03 ($3.69); the Bodhicaryavatara 777 $2.38 ($2.88); the Narasimha 3,514 $11.05 ($13.29), your call (3.3% of words estimated to differ); the Rgveda from GRETIL\'s Aufrecht samhita once ingested (free), about as much as the padapatha\'s 10,331 ($37.86, at most $44.46). All: about $93, at most about $109. The rest of the room for the Samba, Saura, Vrddha-Harita and Lalitavistara after their free ingestion. The Sama Veda, Parashara, Yama and Gandharva stay refused: their scans are already translated | You: a trial of 50 passages, then the RUNBOOK |\n')

edit('docs/STATE_2026-10-18.md', 1, "| Next | the trial batch; the confirmed texts; C32 and the release; the offline app's Phase 0 (the reader pack); ARCHITECTURE.md's road; C30c |\n",
     '| Next | the trial batch; the confirmed texts; C32 and the release; the offline app\'s Phase 0 (the reader pack); ARCHITECTURE.md\'s road; C30c |\n\n## 66. 11 Dec, before midnight: one translation per passage; the untouched texts; the screens (DOCS132_2026_12_11)\n\n| What | State |\n|---|---|\n| Verified | Your screens: 41f0a5a released and pushed (read from .git); the Library\'s Shatapatha row. On a copy: the patches in order, their tests, the module suite (the same environment failures as before: indic_transliteration not installed, no .gitignore in the copy); the plans and the overlaps on the backup |\n| The asks | docs\\ASKS_2026-10-22.md section 44 |\n| Built | TRANSLATED_ELSEWHERE_2026_12_11 (scripts\\elsewhere.py; witness_batch.py, translate_passages.py, repair_auto.py, bench_mitra.py); DESK_BATCHES_2026_12_11; the ADMIN_STATUS_C30C and WITNESS_CREDIT kits and docs\\cloud\\C30c_admin_status_findings_2026-12-11.sql; docs\\UNTOUCHED_2026-12-11.md; DOCS132 |\n| Not verified | translate_passages.py on the live database (tests only); the site\'s vitest (it cannot run here); the Batch API live; C30c and C32 on the live database |\n| To do | the RUNBOOK\'s "11 Dec, before midnight", in order |\n| Next | the free ingestion; the trial batch and the queue; the site\'s SQL and kits; the desk\'s screens for the alignment, the findings and the sync; ARCHITECTURE.md\'s road |\n')

edit('RUNBOOK.md', 1, "   --apply --max-mb 50` until it sends nothing; C32's block 3.\n",
     '   --apply --max-mb 50` until it sends nothing; C32\'s block 3.\n\n## 11 Dec, before midnight: one translation per passage; the screens; the untouched texts (TRANSLATED_ELSEWHERE, DESK_BATCHES, ADMIN_STATUS_C30C, WITNESS_CREDIT, DOCS132_2026_12_11)\n\ndocs\\ASKS_2026-10-22.md, section 44; docs\\UNTOUCHED_2026-12-11.md. It replaces steps 5 to 8 of "11 Dec, late"\n(the batches as planned there, and the git apply of the site\'s diff). In this order:\n\n1. The desk, from the repository\'s folder, with no desk job running:\n   `python scripts\\patch_translated_elsewhere_2026_12_11.py --check`, then without;\n   `python scripts\\patch_desk_batches_2026_12_11.py --check`, then without;\n   `python scripts\\patch_docs132_2026_12_11.py --check`, then without;\n   `python -m unittest tests.test_translated_elsewhere_2026_12_11 tests.test_witness_batch_2026_12_11\n   tests.test_gretil_first_p0_2026_12_11 tests.test_bench_desk_2026_10_16 tests.test_desk_batches_2026_12_11\n   tests.test_c30c_witness_credit_2026_12_11 tests.test_docs132_2026_12_11 tests.test_docs131_2026_12_11`;\n   release.ps1 with COMMIT_MSG_elsewhere_20261211.txt (the dry run, then -Apply once);\n   `powershell -ExecutionPolicy Bypass -File scripts\\restart_dashboard.ps1`.\n2. Free checks: `python scripts\\witness_first.py`; `python scripts\\elsewhere.py --doc satapatha_madhyandina__w_gretil\n   --list --limit 40`; open http://127.0.0.1:5057/batches and press "Plan again (free)"; open /witness-first.\n3. Rights (free): `python scripts\\repair_text.py --doc ramayana_ramayana1_bala --withdraw "the scan\'s page 1: (c) 2003\n   Cosmic Software and Vedic Engineering, for on-line use only, distribution prohibited; GRETIL\'s Ramayana (CC BY-NC-SA\n   4.0) instead"`; `python scripts\\corpus_sync.py`, then `python scripts\\corpus_sync.py --apply`.\n4. The untouched texts, free (docs\\UNTOUCHED_2026-12-11.md, the commands part, with its backup first): the Samba and\n   Saura Puranas (merge, re-ingest, then into verses), the Lalitavistara and the Rgveda\'s Aufrecht samhita from the\n   local zip (gretil_library.py --extract, then etext_witness.py), GRETIL\'s Ramayana, the Saradatilaka II (split,\n   withdraw first, Tesseract), the Vrddha-Harita\'s old pages (about $0.34-0.78 of vision).\n5. The paid queue (Batch API, English only; the credit keeps $15 back; the last submission by 6 Jan 2027):\n   `python scripts\\db_backup.py "data\\context.db" "D:\\backups\\context_pre_witnessbatch_20261212.db"`;\n   a trial: `python scripts\\witness_batch.py --doc markandeya_purana__w_gretil --limit 50 --submit --usd 1 --yes`;\n   `python scripts\\witness_batch.py --status` until it has ended, then `python scripts\\witness_batch.py --collect\n   --yes`; read the 50 in the Library. Then, each with its plan first (the same line without --submit):\n   `python scripts\\witness_batch.py --doc markandeya_purana__w_gretil --submit --usd 11 --yes`;\n   `python scripts\\witness_batch.py --doc satapatha_madhyandina__w_gretil --submit --usd 36 --yes`;\n   `python scripts\\witness_batch.py --doc smriti_06yagyavalkya_smriti__w_gretil --submit --usd 4 --yes`;\n   `python scripts\\witness_batch.py --doc Bodhicaryavatara__w_gretil --submit --usd 3 --yes`;\n   if you accept it: `python scripts\\witness_batch.py --doc upapurana_narasimha_purana__w_gretil --submit --usd 14 --yes`;\n   the Rgveda once its samhita is in: `python scripts\\witness_batch.py --doc 476948-Rgveda-samhita_Vol-ii__w_gretilsam`\n   (its plan gives the ceiling). --collect --yes after each batch has ended.\n6. The site: paste docs\\cloud\\C30c_admin_status_findings_2026-12-11.sql (B1, the change, A1, A2: one block a paste); in\n   D:\\srangam-42267 `git pull --ff-only`; `python "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_admin_status_c30c_2026_12_11.py"\n   --check`, then without; paste docs\\cloud\\C32_WITNESS_CREDIT.sql (blocks 1, 2, 3); `python "D:\\Sanksrit\n   Automatons\\sanskrit-automatonv2\\scripts\\patch_srangam_witness_credit_2026_12_11.py" --check`, then without (not the\n   git apply of the diff: the kit is the same change); `npm run typecheck`, `npx vitest run`, `npm run build`; git add\n   the files the two patchers printed; commit, push; Publish in Lovable (never "Fix" or "Fix all"); open\n   /admin/desk-site.\n')

edit('docs/GRETIL_FIRST_2026-12-11.md', 1, '   (docs\\FRONTEND_ONE_2026-12-11.md).\n',
     '   (docs\\FRONTEND_ONE_2026-12-11.md).\n\n## One translation per passage, 11 Dec before midnight (DOCS132_2026_12_11)\n\nPhase 2 sends only what is in English nowhere on the desk (TRANSLATED_ELSEWHERE_2026_12_11, scripts\\elsewhere.py):\npassages already in full English in another text, and short runs inside such a span, are left out; a text whose own\nscan or witness is already translated stays refused. The untouched texts come first (docs\\UNTOUCHED_2026-12-11.md).\n')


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

