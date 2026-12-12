# The e-text first: translate the GRETIL texts, keep the scan as a check (GRETIL_FIRST_2026-12-11)

Asked on 11 Dec, 18:13: "having so many gretil texts and xml files of important sanskritic texts ingested in our
database already, why are we wasting so much time re ocring such texts ... our system could ocr a few parts of the text
via our own honed ocr plus vision system and if the comparison with the ingested and sourced gretil XMLs is not
different to the point of having an impact on translation, we will use the xml copies." A plan, phase by phase; each
phase is built, tested and released as the desk's other work is (a patch, its tests, a docs patch, release.ps1).

## Where things stand (read on 11 Dec from the backup context_20261211.db, data\text_path.json, data\witnesses.jsonl,
## data\source_verdicts.jsonl, exports\ocr_benchmark.json and the scripts)

- 15 e-text witnesses are on the desk, each a text of its own named <doc>__w_<site> (etext_witness.py), 14 from
  GRETIL and the Surya Siddhanta's from another e-text; MBh01 is the BORI e-text. About 30,400 witness passages have
  no English. Three witnesses are released and on the site (Markandeya, Nirukta, Surya Siddhanta).
- Four witnesses already have English but stay on the desk: Astadhyayi, Manu, the Gandharva Veda (Natyashastra) and
  Gautama, 12,410 passages, about $57 of translation. Two rules keep them there: repair_text.py --release asks for
  Hindi on nearly every passage (lines 861-862) and none has Hindi; corpus_sync.py leaves out every text whose status
  is "witness" (lines 179, 238).
- The scans keep being read again: repair_auto.py (line 230) skips only the witnesses themselves, never a scan that
  has one. Of the $10.35 of vision OCR since 1 Nov, $8.05 (78%) went to scans that have a GRETIL text (the Rgveda's
  second volume alone had 55 rounds, $5.09).
- One text was translated twice: the Gandharva Veda's scan ($18.20, 11-13 Nov) and its witness ($19.61, 17-18 Nov),
  though the asks of 11 Nov said "translate one of them, not both".
- The measures exist: benchmark_sources.py (its pick rule, PICK_F1 = 0.6, line 591, for scholarly English only),
  source_fidelity.py (letter by letter), ocr_benchmark.py. On 23 Oct vision OCR agreed with GRETIL on 85.6% of
  461,146 aksharas over ten texts (Tesseract 75.2%); much of the rest is the difference between two editions, not a
  misreading, so agreement alone does not say whether a translation would change.
- Claude translated the witnesses at $0.0053 a passage on 8-9 Dec (Astadhyayi $0.0063, Manu $0.0042); Gemini Flash
  did the Gautama witness for $0.36 (1,022 passages). claude_engine.py uses neither prompt caching nor the Batch API.
- The Claude credit: $200, until 8 Jan 2027 (.env, 11 Dec).
- Licence: published with credit under CC BY-NC-SA 4.0 (18 Oct); "local only, stop worrying about licence" (15 Nov).
  The mirror's rule was not changed after either decision.

## Phase 0: stop the waste (free; built first)

- The scan of a text whose witness is adopted, or being measured, is not read again by vision OCR in the 3-hourly
  repair (repair_auto.py), and the path chart (text_path.py) says "the e-text first" instead of "repair".
- One translation per text: the desk refuses to translate a scan whose witness has English, and the reverse, unless
  asked in so many words (the Gandharva Veda lesson).
- Reading the dynasties again keeps approved findings unless asked (VAMSA_FINDINGS_KEEP_2026_12_11, built 11 Dec).

## Phase 1: measure each pair for translation, not for letters (free: no model is called)

- witness_first.py, read only: for each scan and its witness, the passages both have are paired (the existing
  matcher), the scan's best reading taken (vision where it exists, else Tesseract), and each pair compared after the
  usual normalising (diacritics, sandhi spacing, danda, numbering). A pair "matters for translation" when a word
  differs that is not a known spelling variant (the stem differs, a word is missing or added); it is "the same" when
  only letters of one word differ in ways the translator ignores.
- Per text: the share of passages that matter, the witness's coverage of the scan (pages it has), and whether it is
  the same edition or recension. Proposed rule, for the owner to confirm: adopt the witness when it covers at least
  90% of the scan and fewer than 5% of the paired passages matter; otherwise the scan stays the base and the witness
  is its check.
- Only where pairs are too few or unclear, a few pages are read again by vision (the "witness-vision-pairs" of 28 Oct,
  about $4.80 for all), never the whole text.
- Output: data\witness_decisions.json and exports\witness_first.md; a person confirms each line before Phase 2.

## Phase 2: translate the adopted witnesses well and cheaply (paid; trials first)

- English by Claude Sonnet, Hindi by Gemini Flash (as the desk does now), the witness's own verse numbers kept.
- Before any large run: prompt caching of the fixed part of the prompt and the Batch API (half price) in
  claude_engine.py, measured on a trial of 50 passages a text against today's $0.0053 a passage.
- The order, largest first, as you choose: Rgveda vol. ii (10,564 passages), Satapatha (7,173), Narasimha (3,586),
  Markandeya (5,240; scholarly English already 1,408), Yajnavalkya (1,392), Parashara (955), Bodhicaryavatara (935),
  Sama Veda (469), Yama (82). At today's rate all of them is about $161 of Claude; with the Batch API about half.
- Hindi for the four stranded (12,410 passages) by Flash: about $5 at the Gautama's rate.

## Phase 3: release and publish

- Release each adopted witness (repair_text.py --release) once its English and Hindi are in; the scan is retired in its
  favour (retire_doc.py --supersedes) and stays on the desk as a check.
- The mirror's rule changed so a released witness goes to the site with its GRETIL credit (CC BY-NC-SA 4.0), as the
  three already there do; STATE's "local until their licence is decided" corrected.

## Phase 4: scholarly copies for the Nartiang Foundation

- The scholarly edition (the desk's /desk/<doc>/edition, publish_editions.py) built on the adopted witness: the
  Sanskrit (GRETIL), IAST, English, Hindi, notes, and an apparatus of variants where the printed scan reads otherwise
  (Phase 1's "matters" list becomes the footnotes). Each edition priced before it is made, as now.

## Decisions for the owner

1. The adoption rule (90% coverage, under 5% that matters) or another.
2. Hindi before release, or English alone for a witness.
3. The order and a ceiling for Phase 2 within the Claude credit (until 8 Jan 2027).
4. Publishing the witnesses on the site with their GRETIL credit, or keeping them on the desk.

## The decisions, 11 Dec, 18:39 (DOCS131_2026_12_11)

1. The rule: asked "is it efficient and accurate?". Measured on all 16 witnesses: as worded it adopts none; by words
   (the proposed rule, shown beside it on /witness-first) it adopts 2 (Yama, Parashara); Narasimha is just over. Nothing is adopted until the owner confirms a
   text (data\witness_confirmed.jsonl). docs\ASKS_2026-10-22.md, section 43.
2. Hindi before release: no. A witness is released on its English.
3. The credit: $190 until 8 Jan 2027; the Batch API, a trial first, then what the owner confirms (with the texts of their own);
   $15 kept back; the last submission by 6 Jan.
4. The site: yes, with the GRETIL credit (C32), and one frontend for the site and an offline app
   (docs\FRONTEND_ONE_2026-12-11.md).

## One translation per passage, 11 Dec before midnight (DOCS132_2026_12_11)

Phase 2 sends only what is in English nowhere on the desk (TRANSLATED_ELSEWHERE_2026_12_11, scripts\elsewhere.py):
passages already in full English in another text, and short runs inside such a span, are left out; a text whose own
scan or witness is already translated stays refused. The untouched texts come first (docs\UNTOUCHED_2026-12-11.md).
