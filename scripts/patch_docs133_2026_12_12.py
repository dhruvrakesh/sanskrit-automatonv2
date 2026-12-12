#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
patch_docs133_2026_12_12.py  (2026-12-12)  DOCS133_2026_12_12

The documents of 12 Dec, morning: docs/ASKS_2026-10-22.md section 45 (the batches came back; C30c; the quality gate;
the genealogy desk), docs/STATE_2026-10-18.md section 67, RUNBOOK.md "12 Dec, morning".

  python scripts\\patch_docs133_2026_12_12.py --check
  python scripts\\patch_docs133_2026_12_12.py
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'DOCS133_2026_12_12'
TAG = 'docs133'
FILES = ['docs/ASKS_2026-10-22.md', 'docs/STATE_2026-10-18.md', 'RUNBOOK.md']
NEEDS = {'docs/ASKS_2026-10-22.md': 'DOCS132_2026_12_11', 'docs/STATE_2026-10-18.md': 'DOCS132_2026_12_11', 'RUNBOOK.md': 'DOCS132_2026_12_11'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('docs/ASKS_2026-10-22.md', 1, "| 11 Dec | The credit ($175 of room until 8 Jan) | The queue, texts nobody has translated first: the Markandeya's gap 2,840 passages $8.40 (at most $10.22); the Satapatha 6,645 $30.00 ($34.25); the Yajnavalkya 1,032 $3.03 ($3.69); the Bodhicaryavatara 777 $2.38 ($2.88); the Narasimha 3,514 $11.05 ($13.29), your call (3.3% of words estimated to differ); the Rgveda from GRETIL's Aufrecht samhita once ingested (free), about as much as the padapatha's 10,331 ($37.86, at most $44.46). All: about $93, at most about $109. The rest of the room for the Samba, Saura, Vrddha-Harita and Lalitavistara after their free ingestion. The Sama Veda, Parashara, Yama and Gandharva stay refused: their scans are already translated | You: a trial of 50 passages, then the RUNBOOK |\n",
     '| 11 Dec | The credit ($175 of room until 8 Jan) | The queue, texts nobody has translated first: the Markandeya\'s gap 2,840 passages $8.40 (at most $10.22); the Satapatha 6,645 $30.00 ($34.25); the Yajnavalkya 1,032 $3.03 ($3.69); the Bodhicaryavatara 777 $2.38 ($2.88); the Narasimha 3,514 $11.05 ($13.29), your call (3.3% of words estimated to differ); the Rgveda from GRETIL\'s Aufrecht samhita once ingested (free), about as much as the padapatha\'s 10,331 ($37.86, at most $44.46). All: about $93, at most about $109. The rest of the room for the Samba, Saura, Vrddha-Harita and Lalitavistara after their free ingestion. The Sama Veda, Parashara, Yama and Gandharva stay refused: their scans are already translated | You: a trial of 50 passages, then the RUNBOOK |\n\n## 45. 12 Dec, morning: the batches came back; C30c live; the quality gate; the genealogy desk (DOCS133_2026_12_12)\n\nAsked on 12 Dec, 08:42, with seven screens and four exports of the Lovable SQL editor (C30c\'s B1, A1 twice and A2),\nafter running the RUNBOOK\'s "11 Dec, before midnight": the standing prompt ("are we done in full? ... the one-pager\n... revive context ... proceed with pending work ... powershell and / or sql commands ... run multiple agents").\nRead by an agent, read only: both repositories\' files and .git logs, data\\witness_batches.jsonl, data\\source_verdicts.jsonl,\ndata\\elsewhere\\, D:\\backups (the corpus mirror\'s log and the backups), the newest backup (immutable). Built by two\nagents and read again by two others who did not write the code.\n\n**Done in full? No.** Done this morning (your screens and the files): ad5a082 released and pushed (06:33); the\nRamayana Bala Kanda withdrawn and retired on the site; the Lalitavistara and the Rgveda\'s Aufrecht samhita in as\ne-text witnesses; the Saradatilaka II split and withdrawn; the Samba Purana re-ingested; five batches sent and\ncollected; C30c pasted and checked; the two site kits applied and built. Built: scripts\\witness_quality.py (the free\ngate before a release) and DESK_GENEALOGY_2026_12_12 (the desk\'s /genealogy). Left: the five open batches collected; a\nbackup after the collect; the gate; the site\'s two kits committed, pushed and published; C32; the releases; the next\ntexts.\n\n| Date | Ask | Done (the evidence) | Left (its state) |\n|---|---|---|---|\n| 12 Dec | The batches | data\\witness_batches.jsonl: sent 06:56-06:57, collected 08:02-08:05: the Satapatha 6,627 written (18 empty), the Yajnavalkya 1,031 (4), the Bodhicaryavatara 771 (6), the Narasimha 3,507 (7), the Markandeya\'s trial 50. Metered $19.42 for 11,986 passages: $0.00162 a passage, 36% of the plan\'s $54.28 ceiling (the plan\'s estimate is a ceiling: no cache hit counted). The empties: 33 caught by the chatter filter, 2 by the refusal filter (translate_outcomes.jsonl); 43 more salvaged. Your credit screen: $19.53 of $190 (12,023 calls), $170.47 left | Open since 08:05-08:06: the Markandeya 2,694 and the four retries (18, 4, 6, 7), $8.97 estimated |\n| 12 Dec | The backup | The newest is context_pre_witnessbatch_20261212_070806.db (07:12), taken before the collect: the 11,986 new passages are in no backup until tomorrow\'s 04:00 one | You: a backup now (RUNBOOK) |\n| 12 Dec | C30c | Your exports: B1 c30 true, c30c false, c31_findings true, anon false, builds false, signed in true; A1 c30 true, anon false, c30c true, definer and stable true, super admin first true, builds false, signed in true; A2: 30 approved, 9 dynasties, 199 citations, by dynasty druhyu 2, haihaya 5, kroshtu 3, kuru 2, lunar 1, magadha 1, puru 6, solar 5, turvasu 5, last changed 11 Dec 13:07 UTC. The kits: DeskSite.tsx and its test written 08:09, the credit kit\'s seven files and RELIABILITY_AUDIT.md 08:14, dist 08:16; D:\\srangam-42267 still at 808246d (19 Nov), nothing committed | You: npx vitest run, commit, push, Publish |\n| 12 Dec | Rights and new texts | ramayana_ramayana1_bala withdrawn 06:37; the mirror retired 1 text and 190 passages; verify: 357 groups equal. LalitaVistara__w_gretil: 2,364 passages. 476948-Rgveda-samhita_Vol-ii__w_gretilsam registered 06:46. sharada_tilaka_tantra_ii: 653 page PDFs, withdrawn 06:53; Tesseract not yet run. The Samba Purana re-ingested (the 08:32 mirror sent 898 of its passages). Not done: the Saura\'s re-ingest, GRETIL\'s Ramayana | You: the free steps (RUNBOOK) |\n| 12 Dec | A gate before release | scripts\\witness_quality.py: per witness, the batch\'s English (from data\\witness_batches\\ .done ids), the release rule as repair_text.py counts it (English on 95% of 90% of the passages: about 85.5% of all), qa bands, length ratios, empties, echo, Devanagari left, chatter, truncation, duplicates, verses quoted back in IAST, samples and the worst 20; its NEXT is the release or the fix. On older Claude English it passes Manu (qa 0.7 or more on 100%), the Gandharva Veda, the Astadhyayi and Gautama. markandeya_purana__w_gretil is already released (19 Oct): after C32 the mirror would send its new English with no gate, so the gate runs before C32. Two will fall short of the release rule because of the passages left out as translated elsewhere: the Yajnavalkya needs 1,189 English and can reach 1,035 (356 have English on its scan\'s pages), the Bodhicaryavatara needs 798 and can reach 777 (157): the gate prints both choices: fill them for the site (about $0.46 and $0.18 at this morning\'s rate) or release with the gaps (--force). Its re-asks use the engine anthropic:claude-sonnet-5-5@high: the same model and effort, but a cache key of its own, so mt_cache does not hand back the same English | You: the gate on the live database |\n| 12 Dec | The genealogy screens (open since 19 Nov) | DESK_GENEALOGY_2026_12_12: /genealogy under Ask: the alignment (aligned 11 Dec 16:58: 62 agree, 35 mostly, 33 differ, 47 in one work), the findings (49: 30 approved, 19 dropped, none held back), the sync (the 2-hourly task\'s log: last run 08:33, rc 0, sent 0; the 06:32 run sent 728 rows), three free plans as buttons (align, findings report, sync plan) | You: the patch |\n| 12 Dec | Noticed | The maintenance rounds retry HAYASHIRSHA_PANCARATRA every 3 hours ("0/1 translated, quality-skipped"): idle, free | A later fix |\n')

edit('docs/STATE_2026-10-18.md', 1, "| Next | the free ingestion; the trial batch and the queue; the site's SQL and kits; the desk's screens for the alignment, the findings and the sync; ARCHITECTURE.md's road |\n",
     '| Next | the free ingestion; the trial batch and the queue; the site\'s SQL and kits; the desk\'s screens for the alignment, the findings and the sync; ARCHITECTURE.md\'s road |\n\n## 67. 12 Dec, morning: the batches came back; the gate; the genealogy desk (DOCS133_2026_12_12)\n\n| What | State |\n|---|---|\n| Verified | ad5a082 pushed; the batch ledger (11,986 passages written, $19.42 metered); C30c\'s B1, A1, A2 (your exports); the site\'s kits applied and built, not committed; the mirror\'s log (every run rc 0); the backups (the newest before the collect) |\n| The asks | docs\\ASKS_2026-10-22.md section 45 |\n| Built | scripts\\witness_quality.py; DESK_GENEALOGY_2026_12_12 (scripts\\patch_desk_genealogy_2026_12_12.py); DOCS133 |\n| Not verified | the gate on the collected English (no backup holds it yet); the site\'s vitest; Lovable\'s deploy |\n| To do | the RUNBOOK\'s "12 Dec, morning", in order |\n| Next | the releases with their credit; the next texts (Lalitavistara, the Rgveda samhita, the Samba and Saura in verses, GRETIL\'s Ramayana); the offline app\'s reader pack |\n')

edit('RUNBOOK.md', 1, '   /admin/desk-site.\n',
     '   /admin/desk-site.\n\n## 12 Dec, morning: collect, back up, the gate, the site, the releases (WITNESS_QUALITY, DESK_GENEALOGY_2026_12_12, DOCS133_2026_12_12)\n\ndocs\\ASKS_2026-10-22.md, section 45. From the repository\'s folder, with no desk job running. In this order:\n\n1. Collect: `python scripts\\witness_batch.py --status`; when every batch has ended, `python scripts\\witness_batch.py\n   --collect --yes`; `python scripts\\witness_batch.py --status` (0 open).\n2. Back up now (the new English is in no backup): `python scripts\\db_backup.py "D:\\Sanksrit Automatons\\sanskrit-automatonv2\\data\\context.db"\n   "D:\\backups\\context_post_batches_20261212.db"`.\n3. The patch and the documents: `python scripts\\patch_desk_genealogy_2026_12_12.py --check`, then without;\n   `python scripts\\patch_docs133_2026_12_12.py --check`, then without; `python -m unittest tests.test_witness_quality_2026_12_12\n   tests.test_desk_genealogy_2026_12_12 tests.test_desk_batches_2026_12_11 tests.test_witness_first_2026_12_11\n   tests.test_docs133_2026_12_12 tests.test_docs132_2026_12_11`; release.ps1 with COMMIT_MSG_quality_20261212.txt (the dry\n   run, then -Apply once); `powershell -ExecutionPolicy Bypass -File scripts\\restart_dashboard.ps1`; open\n   http://127.0.0.1:5057/genealogy and /batches.\n4. The gate (free): `python scripts\\witness_quality.py --batches`; read exports\\witness_quality_2026-12-12.md. Each\n   witness\'s NEXT says release or fix. Before C32: `python scripts\\witness_quality.py --doc markandeya_purana__w_gretil`\n   (it is released already; if the gate fails, its ALSO gives the hold).\n5. The site, in D:\\srangam-42267: `npm run typecheck`; `npx vitest run`; `git add -- src/pages/admin/DeskSite.tsx\n   src/__tests__/desk-site.test.tsx src/lib/corpusMirror.ts src/pages/corpus/CorpusDoc.tsx src/pages/corpus/CorpusProse.tsx\n   src/components/corpus/LibraryShelves.tsx src/lib/textCredit.ts src/components/corpus/TextCredit.tsx\n   src/__tests__/text-credit.test.tsx docs/RELIABILITY_AUDIT.md`; `git commit -m "Admin: genealogies every 2 hours, our\n   findings counted (ADMIN_STATUS_C30C_2026_12_11); e-text witness credit (WITNESS_RELEASE_2026_12_11)"`; `git push`;\n   Publish in Lovable (never "Fix" or "Fix all"); open /admin/desk-site.\n6. C32, after the gate passes: paste docs\\cloud\\C32_WITNESS_CREDIT.sql, blocks 1, 2 and 3, one a paste.\n7. The releases the gate passed: `python scripts\\repair_text.py --doc satapatha_madhyandina__w_gretil --release`;\n   `python scripts\\repair_text.py --doc upapurana_narasimha_purana__w_gretil --release`; for\n   smriti_06yagyavalkya_smriti__w_gretil and Bodhicaryavatara__w_gretil, the choice the gate prints (fill the passages\n   whose English is on the scan\'s pages, or release with the gaps); then `python scripts\\corpus_sync.py` (read its WITNESS: lines) and `python scripts\\corpus_sync.py --apply --max-mb 50`\n   until it sends nothing.\n8. The next texts (plans first, free): `python scripts\\witness_batch.py --doc LalitaVistara__w_gretil`; `python\n   scripts\\witness_batch.py --doc 476948-Rgveda-samhita_Vol-ii__w_gretilsam`; each NEXT line gives its ceiling.\n   The free steps left in docs\\UNTOUCHED_2026-12-11.md: the Saura\'s re-ingest, the Samba and Saura into verses, GRETIL\'s\n   Ramayana, the Saradatilaka\'s Tesseract.\n')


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

