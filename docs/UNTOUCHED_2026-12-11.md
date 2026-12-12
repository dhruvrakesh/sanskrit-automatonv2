# Untouched and barely touched documents - Sanskrit desk (11 Dec 2026)

Read-only. DB: backup context_20261211.db (02:49), opened ro/immutable. Registers: source_verdicts.jsonl, text_path.json (08:30), witnesses.jsonl, source_judged, source_desk, data/gretil, configs. Prices: vision $0.00387/page; Claude Sonnet Batch $0.0025-0.0045/passage.

## Ranked (value, readiness, cost)

| # | Document | Where / evidence | Readiness | Est. passages | Vision $ | English $ | State / flags |
|---|---|---|---|---|---|---|---|
| 1 | Markandeya Purana, GRETIL adhyayas 16-18 and 32-80 | DB doc 72 markandeya_purana__w_gretil; 5,240 passages, 0 working English; 1,408 passages have scholarly English (adh. 19-31, 81-93); adh. 16-18 = 214, 32-80 = 2,392 passages have no English anywhere | ready (typed, released) | 2,606 | 0.0 | 6.5-11.7 | released |
| 2 | Samba Purana (MUM scan) | inbox 241 PDFs; raw_vision 233; raw_merged 241; DB doc 19; 776 passages (3.2/page, 91.7% whole pages), 12 English; vision 233/241 pages | vision merged, DB still Tesseract (path use_repair, free) | 2,800-3,040 | 0.03 | 7.0-13.7 | none (path use_repair) |
| 3 | Saura Purana (MUM scan) | inbox 289 PDFs; raw_vision 243; DB doc 20; 292 passages (1/page, 100% whole pages), 9 English | vision merged for 243 pages (use_repair) | 3,350-3,880 | 0.18 | 8.4-17.5 | none (path use_repair) |
| 4 | Rgveda, GRETIL padapatha (all 10 mandalas) | DB doc 86 476948-Rgveda-samhita_Vol-ii__w_gretil; 10,564 passages, 0 English; mandala 1: 2,869, 2-5: 2,114 (overlap the scan, mandalas 2-5 with Sayana), 6-10: 5,581 | ready; padapatha (word-split) - GRETIL's samhita text (Aufrecht, sa_Rgveda-edAufrecht.txt, 1.49 MB) is in the local zip, not ingested | 10,564 | 0.0 | 26.4-47.5 | witness (local only) |
| 5 | Satapatha Brahmana, GRETIL kandas 1-11, 13 and 14.1-14.3 | DB doc 75 satapatha_madhyandina__w_gretil; 7,173 passages, 0 English; per kanda 835/548/859/649/470/529/398/437/402/369/437/-/430/810; 14.4-14.9 (541) duplicate the translated scan; no kanda 12 anywhere | ready; GRETIL lost every 'ch' (gacati) - kept local until restored (FIDELITY 5.3) | 6,632 | 0.0 | 16.6-29.8 | witness (local only) |
| 6 | Narasimha Purana, GRETIL | DB doc 79; 3,586 passages, 0 English | ready; 'just over' the proposed adoption rule (GRETIL_FIRST decisions) | 3,586 | 0.0 | 9.0-16.1 | witness |
| 7 | Vrddha-Harita Smrti (smriti_16harita_smriti_seg) | DB doc 61; page PDFs in inbox as smriti_16harita_smriti_0001-0201 (retired code); 2,477 passages (all 'prose' type), 59 English; raw_vision has 0 pages for it | Tesseract 2.20% misread; desk says 'scan is not here' but its 201 PDFs are in the inbox under the retired code | 2,418 | 0.78 | 6.0-10.9 | none (path source) |
| 8 | Padma Purana, Patala Khanda (Venkateshwar 1895) | inbox 364 PDFs; raw_vision 297; DB doc 60; 20,014 passages, 0 English, 6.7% noise; Marathi captions on plates | segment BLOCKED (27.7% of words >20 chars, not word-separated); over-split: 55.7 passages/page, 36 chars each | 6,500-8,400 | 0.26 | 16.2-37.8 | none (path translate, $27.89 quoted on 18,675 passages) |
| 9 | Saradatilaka Tantra, Part II (patalas 11-25), Laksmana Desikendra, with Raghavabhatta's Padarthadarsa and Hindi 'Sudha', ed. Sudhakar Malaviya, Chaukhamba Sanskrit Pratishthan, Delhi 2001 (Vrajajivan Prachyabharati 100) | inbox/sharada_tilaka_tantra_ii_0001.pdf (125 MB, 653 pages, image-only); pdfinfo 653 pages; title pages OCR'd (eng) 11 Dec; (c) Chaukhamba 2001 | not split, not OCR'd; text_path: path ingest | 3,000-6,200 | 2.53 | 7.5-27.9 | none; modern edition in copyright: treat like edition_rights.json (withhold editor's matter and Hindi); mula and Raghavabhatta are old |
| 10 | Lalitavistara (better source) | sources/gretil/1_sanskr.zip: sa_lalitavistara.txt (699,540 B; Vaidya 1958, CC BY-NC-SA 4.0); DB doc 4 is the damaged scan; scan: 4,335 passages, 47 English; GRETIL match 'possible, by name' | free etext_witness from the local zip | 4,300-5,800 | 0.0 | 10.8-26.1 | none (path source: Tesseract 5.77% misread, scan PDFs absent) |
| 11 | Yajnavalkya, Parasara, Yama smrtis - GRETIL witnesses | DB docs 81, 80, 83; 1,392 + 955 + 82 passages, 0 English | ready; Parasara and Yama pass the proposed rule | 2,429 | 0.0 | 6.1-10.9 | witness |
| 12 | Bodhicaryavatara - GRETIL witness | DB doc 84; 935 passages, 0 English; scan has 824 English on damaged text | ready | 935 | 0.0 | 2.3-4.2 | witness; scan withdrawn |
| 13 | Ramayana, Balakanda | inbox 140 PDFs; raw_vision 116; DB doc 88; GRETIL sa_rAmAyaNa.txt (2.4 MB) and ram_01_u.htm in local zip; 141 passages (1/page), 0 English; page 1 carries '(c) 2003 Cosmic Software and Vedic Engineering ... on-line use only' | scan Tesseract 1.42% misread; GRETIL text is free | 1,900-1,960 | 0.09 | 4.8-8.8 | none (path repair); MUM scan carries a no-redistribution notice |
| 14 | Kapila and Parasara Upapuranas (MUM scans) | inbox 85 + 72 PDFs; DB docs 15, 18; 85 passages/69 English and 75/10 English, all whole pages | Kapila vision 4/85, Parasara 51/72 | 2,100 | 0.39 | 5.2-9.4 | none (path repair) |
| 15 | Surya Siddhanta, Kashi Sanskrit Series 144 (Kapileshwar Shastri) | inbox/Surya_Siddhanta_of_Pt_Shri_Kapileshwar_Shastri_144_-_Kashi_Sanskrit_Series_0001.pdf (135.7 MB); pdfinfo and qpdf fail; JPEG streams extracted 11 Dec | truncated download: no xref/trailer/%%EOF; 320 page objects, 319 complete JPEGs, last cut | 0 | 1.24 | 0.0-0.0 | none (text_path: ingest); rights of the commentary not read |

Next step per row:

1. translate adh. 16-18, 32-80 only (not 1-15: the scan's English covers them)
2. merge_ocr_sources.py --apply, reingest_pages.py --apply, re-segment to verses, then English
3. as Samba; 46 pages vision first
4. mandalas 1 and 6-10 first (8,450 passages, $21-38); consider the Aufrecht samhita as the reading text
5. translate kandas 1-11, 13, 14.1-14.3 only
6. adopt witness, translate it; do not translate the scan
7. vision 201 pages ($0.78) under the retired stem, re-ingest, then English
8. re-segment to verses before any paid run (estimate by 85 chars/verse); 67 pages vision
9. split_pdf_pages.py into <doc>_NNNN.pdf, Tesseract (free), vision ($2.53), ingest; Hindi passages excluded
10. etext_witness.py --doc LalitaVistara --file <extracted txt/htm> (preview, --write, --ingest), then English
11. translate the witnesses, retire the scans' page-English
12. translate the witness
13. prefer GRETIL's Bala kanda as the text (whole Ramayana ~20,000 passages, ~$50-90)
14. vision, re-segment, English (Kapila's 69 page-English is partly a repeat)
15. re-download, or rebuild from the 319 JPEGs; vision $1.24; commentary passages not estimated

## Held, withdrawn, private, or not ingestible

| Document | DB | State | Evidence | Note |
|---|---|---|---|---|
| Yoga Vasistha with Lala Baijnath's Hindi bhasha-tika (Thakur Prasad) | Thakur_Prasad_Dwivedi_Lala_Baijnath_Yoga_vasistha | WITHDRAWN (bilingual; Sanskrit to be separated first) | 70,292 passages, 0 English, 8,485 frontmatter, 3% noise; inbox 1,982 PDFs, raw 1,649, DB 1,542 pages (333 pages never OCR'd) | if separated, ~28,000 verses (traditional count, unverified): ~$70-126; GRETIL Moksopaya (3.1 MB) is a different recension |
| Daivat-Samhita (Satavalekar) | Daivat-Sanhita | WITHDRAWN: protected in India to end 2028 | 13,887 passages, 0 English; 1,084 PDFs; sources/Daivat-Sanhita/DaivatSanhita_201702.pdf 27 MB | Vedic mantras by deity: overlaps the Rgveda anyway |
| bodhyana (eGangotri manuscript, Dharmartha Trust J&K) | bodhyana | SET ASIDE: needs a better scan | 278 passages, 16 English, OCR illegible | identity not confirmed; GRETIL Baudhayanadharmasutra (170 KB) is local but may be a different work |
| B. C. Law, Ancient Indian Tribes (Lahore 1926) | (claims.db, not context.db) | PRIVATE: never on the site (in copyright in India to end 2029) | data/shelf/law1926/2015.78161.Ancient-Indian-Tribes.epub; 195 pages read, 3,409 claims (ASKS s.18) | not a translation candidate |
| Panchatantra | (none) | no source on disk | D:\Sanksrit Automatons\Panchatantra.pdf (81 pp, 'Microsoft Print to PDF') and .html (105 scan pages) are exports of the v1 automaton; not in the backup DB nor in either query_snapshot DB | cannot be ingested until its scan is found |
| Satapatha, Samasrami (Bibliotheca Indica 1903-1911) | (sources/satapatha_samasrami, 8 text layers) | not for translation (FIDELITY 5.4: 49-55% agreement) | vols 1 (k.1), 2 (k.2), 3 (k.3), 4 (44 KB layer, unmeasured), 5 (k.5), 6 (k.6), 7 (k.6-7), 9 (k.9); vol 8 absent | useful only as page images for the 'ch' (D1b) |
| 2015_405693_Shatpath-Brahmanam__w_gretil | id 74 | witness registered, 0 passages | DB and text_path: 0 passages | an empty shell; GRETIL kanda 14 already lives in doc 75 |

## Overlap groups (translate one side only)

**Satapatha Brahmana**
- 2015_405693_Shatpath-Brahmanam: kanda 14 = Brhadaranyaka 14.4-14.9, with Vasudevabrahma's Vasudevaprakasika bhasya (title page in DB: Lakshmi-Venkateshwar Press, Kalyan-Bombay, samvat 1996 = 1939) - NOT Sayana; 2,441 passages, 2,230 EN, 2,247 HI; complete
- satapatha_madhyandina__w_gretil: GRETIL kandas 1-11, 13, 14 (no 12, 'ch' lost); 7,173 passages, 0 EN; its 14.4-14.9 (541) duplicate the scan, 14.1-14.3 (269) do not
- 2015_405693_Shatpath-Brahmanam__w_gretil: empty
- sources/satapatha_samasrami: archive.org text layers of Samasrami's ed. with Sayana; vols 1,2,3,5,6,7,9 measured (kandas 1,2,3,5,6,6-7,9), vol 4 tiny, vol 8 absent; not ingested; not for translation
- kanda 12: nowhere

**Natyasastra (translated three times)**
- gandharva_veda_natya_shastra (MUM scan, 507 pages, 892 passages, 876 EN - page-sized passages)
- gandharva_veda_natya_shastra__w_gretil (GRETIL ch. 1-16, 18-30, 33, 35-37; 4,423 passages, 4,399 EN)
- 2015_368408_Natyasastra-With (GOS LXVIII, with Abhinavagupta's commentary, ed. M. Ramakrishna Kavi, vol. II, 1934; 3,007 passages, 2,914 EN, 264 HI) - the commentary is its unique part

**Rgveda**
- 476948-Rgveda-samhita_Vol-ii (Vaidika Samshodhana Mandala, Pune, vol. II = mandalas 2-5 with Sayana, saka 1858; 12,112 passages, 0 EN; vision 855/1064 merged, not re-ingested)
- 476948-Rgveda-samhita_Vol-ii__w_gretil (GRETIL padapatha, mandalas 1-10, 10,564 passages, 0 EN; 2,114 of them are mandalas 2-5)
- Daivat-Sanhita (withdrawn): mantras by deity, overlapping
- GRETIL Aufrecht samhita in local zip: not ingested

**Markandeya Purana**
- markandeya_purana scan: adh. 1-15, 1,276 passages, 1,258 EN, 1,244 HI
- markandeya_purana__w_gretil: adh. 1-93, 5,240 passages, 0 working EN, 1,408 scholarly EN (19-31, 81-93); adh. 1-15 (1,226) duplicate the scan

**Surya Siddhanta**
- jyotish_surya_siddhanta scan (55 pages, 75 passages, 17 EN, in repair)
- jyotish_surya_siddhanta__w_etext (515 passages, 503 EN, 503 HI, released)
- inbox KSS 144 PDF (untouched, damaged)

**Nirukta (translated twice)**
- nirukta scan: 2,125 passages, 2,031 EN, 1,987 HI
- nirukta__w_gretil: 649 passages, 647 EN, 643 HI (released)

**Astadhyayi**
- scan: 571, 0 EN (use_repair)
- witness: 3,947, 3,938 EN

**Manu**
- smriti_14manu_smriti_seg: 2,568, 18 EN
- witness: 3,058, 3,055 EN
- retired smriti_14manu_smriti: 208 PDFs + 208 vision pages still in inbox/raw_vision

**Gautama**
- scan: 108, 0 EN now (in repair; site keeps 85)
- witness: 1,023, 1,018 EN

**Sama Veda**
- scan: 530, 510 EN
- witness: 469, 0 EN - do not translate again

**Narasimha, Yajnavalkya, Parasara, Yama, Bodhicaryavatara**
- scans hold page-sized English (13, 52, 50, 6, 824 on damaged text); witnesses 0 EN - translate one side only

**Nilamata**
- nilamata_seg: 1,400, 1,380 EN; desk says scan absent, but inbox holds upapurana_nilamata_purana_0001-0109 (retired code)

## Totals

- Ranked candidates 1-15: about 53,120-60,550 passages; vision $5.5; English $132.8-272.3 (Batch).
- DB: 88 docs, 82 with passages; 212,753 passages, 49,287 English, 18,086 Hindi. No passages: shiva_dhanur_veda-RETIRED, vasishtha_dhanur_veda-RETIRED, upapurana_nilamata_purana-RETIRED, smriti_14manu_smriti-RETIRED, smriti_16harita_smriti-RETIRED, 2015_405693_Shatpath-Brahmanam__w_gretil.
- Inbox: 11,715 page PDFs in 67 stems; only 2 stems are not in the DB (KSS 144 Surya, Saradatilaka II); 3 retired stems still hold pages (smriti_14manu_smriti 208; smriti_16harita_smriti 201; upapurana_nilamata_purana 109).
- data/raw, raw_vision, raw_merged: every stem matches a DB doc (or a retired one); nothing waiting there.
- Parent folder: hold\ = held code (vamsa_pages_20261117, 6 files), not a text; vidyut-data\ = Vidyut linguistic data (chandas, cheda, kosha, prakriya, sandhi), not texts; srangam-hub\ = the hub UI; query_snapshot\context.db (23 Aug) and repo query_snapshot.db hold older subsets of the same docs; benchmarks\ = bm1-3 and mitrasamgraha-dataset.
- sources\gretil\1_sanskr.zip + 6_sres.zip: 1,181 catalogued texts (801 CC BY-NC-SA, 380 legacy 'reference only'); 15 used as desk texts; the vamsa pipeline read only the dynasty chapters of 13 Puranas/epics. Next series ready to ingest free: dharmasutras/smrtis (Baudhayana, Vasistha, Apastamba DhS, Visnu, Narada, Katyayana, Brhaspati, Angirasa), Arthasastra, Harivamsa, Visnu Purana (crit.); MBh parvans 2-18 are legacy 'reference only' and the site rule says never the Mahabharata.

## Per-doc DB table

| id | code | passages | EN | HI | noise | pages | pass/page | register | path |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Bodhicaryavatara | 1677 | 824 | 835 | 0.044 | 259 | 6.5 | withdrawn | source |
| 2 | shiva_dhanur_veda-RETIRED | 0 | 0 | 0 | None | 0 | None |  | done |
| 3 | bodhyana | 278 | 16 | 3 | 0.115 | 48 | 5.8 | set_aside | source |
| 4 | LalitaVistara | 4335 | 47 | 0 | 0.009 | 644 | 6.7 |  | source |
| 5 | vasishtha_dhanur_veda-RETIRED | 0 | 0 | 0 | None | 0 | None |  | done |
| 6 | markandeya_purana | 1276 | 1258 | 1244 | 0.042 | 100 | 12.8 |  | done |
| 7 | nirukta | 2125 | 2031 | 1987 | 0.002 | 224 | 9.5 |  | translate |
| 8 | shiksha_amoghanandini_shiksha | 19 | 19 | 7 | 0.0 | 13 | 1.5 |  | translate |
| 9 | shiksha_apishali_shiksha | 9 | 9 | 0 | 0.0 | 9 | 1.0 |  | repair |
| 10 | shiksha_aranya_shiksha | 12 | 12 | 0 | 0.0 | 12 | 1.0 |  | repair |
| 11 | shiksha_atreya_shiksha | 1 | 1 | 0 | 0.0 | 1 | 1.0 |  | repair |
| 12 | shiksha_avasananirnaya_shiksha | 4 | 4 | 0 | 0.0 | 4 | 1.0 |  | repair |
| 13 | shiksha_bharadvaja_shiksha | 16 | 16 | 1 | 0.0 | 16 | 1.0 |  | translate |
| 14 | shiksha_lomashi_shiksha | 8 | 8 | 0 | 0.0 | 8 | 1.0 |  | repair |
| 15 | upapurana_kapila_purana | 85 | 69 | 0 | 0.0 | 85 | 1.0 |  | repair |
| 16 | upapurana_narasimha_purana | 445 | 13 | 0 | 0.002 | 309 | 1.4 |  | use_repair |
| 17 | upapurana_nilamata_purana-RETIRED | 0 | 0 | 0 | None | 0 | None |  | done |
| 18 | upapurana_parashara_purana | 75 | 10 | 10 | 0.0 | 72 | 1.0 |  | repair |
| 19 | upapurana_samba_purana | 776 | 12 | 0 | 0.01 | 241 | 3.2 |  | use_repair |
| 20 | upapurana_saura_purana | 292 | 9 | 0 | 0.0 | 289 | 1.0 |  | use_repair |
| 21 | yajur_veda_shukla_yajur_veda | 1224 | 1208 | 0 | 0.001 | 295 | 4.1 | in_repair | in_repair |
| 22 | yajur_veda_taittiriya_krishna_yajur_veda | 2274 | 2216 | 0 | 0.0 | 496 | 4.6 | in_repair | in_repair |
| 23 | MBh01 | 6957 | 6957 | 720 | 0.0 | 225 | 30.9 |  | translate |
| 24 | harita_caturtha_sthanam | 17 | 17 | 17 | 0.0 | 6 | 2.8 |  | repair |
| 25 | harita_dvitiya_sthanam | 34 | 34 | 34 | 0.0 | 26 | 1.3 |  | repair |
| 26 | harita_pancamam_kalpa_sthanam | 11 | 11 | 11 | 0.0 | 11 | 1.0 |  | repair |
| 27 | harita_prathama_sthanam | 112 | 112 | 110 | 0.0 | 75 | 1.5 |  | repair |
| 28 | harita_shashtham_sharira_sthanam | 14 | 14 | 14 | 0.0 | 9 | 1.6 |  | repair |
| 29 | harita_tritiya_sthanam | 249 | 248 | 247 | 0.0 | 220 | 1.1 |  | repair |
| 30 | smriti_01angirasa_smriti | 6 | 6 | 0 | 0.0 | 6 | 1.0 |  | repair |
| 31 | smriti_02vyasa_smriti | 20 | 19 | 18 | 0.0 | 20 | 1.0 |  | repair |
| 32 | smriti_03apastamba_smriti | 18 | 14 | 2 | 0.0 | 17 | 1.1 |  | translate |
| 33 | smriti_04daksha_smriti | 18 | 17 | 1 | 0.0 | 18 | 1.0 |  | translate |
| 34 | smriti_05vishnu_smriti | 21 | 18 | 10 | 0.048 | 10 | 2.1 |  | translate |
| 35 | smriti_06yagyavalkya_smriti | 82 | 52 | 0 | 0.0 | 82 | 1.0 |  | repair |
| 36 | smriti_07likhita_smriti | 8 | 7 | 1 | 0.0 | 8 | 1.0 |  | translate |
| 37 | smriti_08samvartta_smriti | 38 | 35 | 20 | 0.026 | 18 | 2.1 |  | translate |
| 38 | smriti_09shankha_smriti | 32 | 31 | 1 | 0.0 | 32 | 1.0 |  | translate |
| 39 | smriti_10brihaspati_smriti | 7 | 5 | 1 | 0.0 | 7 | 1.0 |  | translate |
| 40 | smriti_11atri_smriti | 26 | 26 | 14 | 0.0 | 13 | 2.0 |  | translate |
| 41 | smriti_12katyayana_smriti | 43 | 29 | 0 | 0.0 | 43 | 1.0 |  | repair |
| 42 | smriti_13parashara_smriti | 51 | 50 | 0 | 0.0 | 47 | 1.1 |  | translate |
| 43 | smriti_14manu_smriti-RETIRED | 0 | 0 | 0 | None | 0 | None |  | done |
| 44 | smriti_15aushanasa_smriti | 5 | 4 | 1 | 0.0 | 5 | 1.0 |  | translate |
| 45 | smriti_17gautama_smriti | 108 | 0 | 0 | 0.0 | 27 | 4.0 | in_repair | in_repair |
| 46 | smriti_18yama_smriti | 7 | 6 | 1 | 0.0 | 7 | 1.0 |  | translate |
| 47 | smriti_16harita_smriti-RETIRED | 0 | 0 | 0 | None | 0 | None |  | done |
| 48 | tantric_texts_series_edited_by_arthur_av | 3864 | 2824 | 2647 | 0.261 | 208 | 18.6 | restored | translate |
| 49 | nilamata_seg | 1400 | 1380 | 1379 | 0.0 | 109 | 12.8 |  | source |
| 50 | dhanur_veda_niti_prakashika | 44 | 40 | 0 | 0.0 | 44 | 1.0 |  | translate |
| 51 | dhanur_veda_shiva_dhanur_veda | 25 | 22 | 22 | 0.0 | 19 | 1.3 |  | translate |
| 52 | dhanur_veda_vasishtha_dhanur_veda | 39 | 38 | 7 | 0.0 | 32 | 1.2 |  | translate |
| 53 | gandharva_veda_natya_shastra | 892 | 876 | 0 | 0.009 | 507 | 1.8 |  | translate |
| 54 | jyotish_surya_siddhanta | 75 | 17 | 0 | 0.08 | 55 | 1.4 | in_repair | in_repair |
| 55 | HAYASHIRSHA_PANCARATRA | 1706 | 1447 | 1440 | 0.111 | 189 | 9.0 | released | judge |
| 56 | 2015_405693_Shatpath-Brahmanam | 2441 | 2230 | 2247 | 0.075 | 320 | 7.6 | complete | done |
| 57 | AphorismsOfSandilya | 598 | 456 | 454 | 0.013 | 202 | 3.0 |  | done |
| 58 | 2015_368408_Natyasastra-With | 3007 | 2914 | 264 | 0.005 | 538 | 5.6 |  | translate |
| 59 | Karan_Aagama_by_Prof_Rama_Chandra_Pandey_4_-_Shaiva_Bharati_Varanasi | 1909 | 856 | 825 | 0.003 | 182 | 10.5 | restored | translate |
| 60 | SP_4214_Pataal_Khanda_from_Padma_Puran_1895_-_Sri_Venkateshwar_Press | 20014 | 0 | 0 | 0.067 | 359 | 55.7 |  | translate |
| 61 | smriti_16harita_smriti_seg | 2477 | 59 | 0 | 0.0 | 201 | 12.3 |  | source |
| 62 | smriti_14manu_smriti_seg | 2568 | 18 | 0 | 0.0 | 208 | 12.3 |  | source |
| 63 | Mallapurana | 1091 | 993 | 993 | 0.04 | 137 | 8.0 | complete | done |
| 64 | 476948-Rgveda-samhita_Vol-ii | 12112 | 0 | 0 | 0.045 | 1055 | 11.5 |  | use_repair |
| 65 | Ganita_Yukti_Bhasa_of_Jyesthadeva_Sarma_K_V | 2365 | 2119 | 1352 | 0.001 | 339 | 7.0 | restored | translate |
| 66 | siddhanta_shiromani | 842 | 639 | 0 | 0.232 | 177 | 4.8 |  | translate |
| 67 | Daivat-Sanhita | 13887 | 0 | 0 | 0.0 | 1083 | 12.8 | withdrawn | source |
| 68 | Astadhyayi | 571 | 0 | 0 | 0.0 | 132 | 4.3 |  | use_repair |
| 69 | sama_veda_sama_veda | 530 | 510 | 0 | 0.0 | 257 | 2.1 |  | translate |
| 70 | AkashBhairavaKalpam | 3037 | 2795 | 0 | 0.013 | 321 | 9.5 |  | translate |
| 71 | Thakur_Prasad_Dwivedi_Lala_Baijnath_Yoga_vasistha | 70292 | 0 | 0 | 0.03 | 1542 | 45.6 | withdrawn | source |
| 72 | markandeya_purana__w_gretil | 5240 | 0 | 0 | 0.002 | 780 | 6.7 | released | translate |
| 73 | jyotish_surya_siddhanta__w_etext | 515 | 503 | 503 | 0.021 | 28 | 18.4 | released | judge |
| 74 | 2015_405693_Shatpath-Brahmanam__w_gretil | 0 | 0 | 0 | None | 0 | None | witness | in_repair |
| 75 | satapatha_madhyandina__w_gretil | 7173 | 0 | 0 | 0.0 | 761 | 9.4 | witness | in_repair |
| 76 | nirukta__w_gretil | 649 | 647 | 643 | 0.0 | 54 | 12.0 | released | done |
| 77 | smriti_14manu_smriti_seg__w_gretil | 3058 | 3055 | 0 | 0.0 | 683 | 4.5 | witness | in_repair |
| 78 | sama_veda_sama_veda__w_gretil | 469 | 0 | 0 | 0.0 | 25 | 18.8 | witness | in_repair |
| 79 | upapurana_narasimha_purana__w_gretil | 3586 | 0 | 0 | 0.0 | 228 | 15.7 | witness | in_repair |
| 80 | smriti_13parashara_smriti__w_gretil | 955 | 0 | 0 | 0.0 | 624 | 1.5 | witness | in_repair |
| 81 | smriti_06yagyavalkya_smriti__w_gretil | 1392 | 0 | 0 | 0.0 | 537 | 2.6 | witness | in_repair |
| 82 | smriti_17gautama_smriti__w_gretil | 1023 | 1018 | 0 | 0.0 | 70 | 14.6 | witness | in_repair |
| 83 | smriti_18yama_smriti__w_gretil | 82 | 0 | 0 | 0.0 | 5 | 16.4 | witness | in_repair |
| 84 | Bodhicaryavatara__w_gretil | 935 | 0 | 0 | 0.0 | 62 | 15.1 | witness | in_repair |
| 85 | Astadhyayi__w_gretil | 3947 | 3938 | 0 | 0.0 | 210 | 18.8 | witness | in_repair |
| 86 | 476948-Rgveda-samhita_Vol-ii__w_gretil | 10564 | 0 | 0 | 0.0 | 2682 | 3.9 | witness | in_repair |
| 87 | gandharva_veda_natya_shastra__w_gretil | 4423 | 4399 | 0 | 0.0 | 286 | 15.5 | witness | in_repair |
| 88 | ramayana_ramayana1_bala | 141 | 0 | 0 | 0.0 | 140 | 1.0 |  | repair |


---

# Free and near-free ingestion steps: commands (read and checked 11 Dec 2026; nothing was run)

Run from `D:\Sanksrit Automatons\sanskrit-automatonv2`, with one dashboard open and no job running. A step marked
**NO SCRIPT** has no existing script; the line says what is missing. Sources: the scripts' argparse and docstrings
(file:line), RUNBOOK.md, data/text_path.json (08:30), the backup context_20261211.db.

```powershell
Set-Location "D:\Sanksrit Automatons\sanskrit-automatonv2"
# Backup first (RUNBOOK.md:1482-1486; db_backup.py takes <src> <dst>, db_backup.py:41-44)
python scripts\db_backup.py "D:\Sanksrit Automatons\sanskrit-automatonv2\data\context.db" "D:\backups\context_pre_ingest_$(Get-Date -Format yyyyMMdd_HHmm).db"
```
reingest_pages.py --apply and etext_witness.py --ingest also make their own backups (reingest_pages.py:17;
etext_witness.py docstring, "ingested"). ingest_jsonl_fast.py, resegment_doc.py and retire_doc.py do not, so take the
backup above before them.

## 2. Samba and Saura Puranas (free, plus about $0.21 of vision)
Vision is already merged for both (Samba: 241 merged, 233 read by vision; Saura: 289 merged, 243 read). These are the
desk's own next steps from text_path.json:
```powershell
python scripts\merge_ocr_sources.py --doc upapurana_samba_purana --apply          # merge_ocr_sources.py:179,183
python scripts\reingest_pages.py --doc upapurana_samba_purana                       # the plan (free); reingest_pages.py:423-428
python scripts\reingest_pages.py --doc upapurana_samba_purana --apply --replace 3   # --replace = the English it removes (text_path: 3; use the number the plan prints)
python scripts\merge_ocr_sources.py --doc upapurana_saura_purana --apply
python scripts\reingest_pages.py --doc upapurana_saura_purana
python scripts\reingest_pages.py --doc upapurana_saura_purana --apply              # add --replace N if the plan asks
# the pages vision has not read (Samba 8, Saura 46): repair_text.py:30-31, 797, 813; then the plan and --apply again
python scripts\repair_text.py --doc upapurana_samba_purana --repair --max-usd 1.00
python scripts\repair_text.py --doc upapurana_saura_purana --repair --max-usd 1.00
```
**Pages into verses: the script exists.** resegment_doc.py splits page blobs at a verse number at the end of a line
(resegment_doc.py:4-27, 39-40). The vision text has these: data\raw_merged\upapurana_samba_purana_0050.jsonl has 13 of
29 lines ending in a verse number, and upapurana_saura_purana_0050.jsonl 12 of 30. It writes a NEW text; the old one
is retired after the check (the nilamata_seg precedent, diag_resegment_yield.py:26-31). The new codes do not begin
with the old ones, so the dashboard's `<doc>_*.jsonl` glob (dashboard.py:1277) cannot pick up the other text's files.
```powershell
python scripts\diag_resegment_yield.py --doc upapurana_samba_purana --doc upapurana_saura_purana   # read-only; diag_resegment_yield.py:95
python scripts\resegment_doc.py --src-doc upapurana_samba_purana --new-doc samba_purana_seg --dry-run   # resegment_doc.py:76-83
python scripts\resegment_doc.py --src-doc upapurana_samba_purana --new-doc samba_purana_seg --yes
python scripts\ingest_jsonl_fast.py --doc samba_purana_seg --glob "data/raw/samba_purana_seg_*.jsonl" --source given --category purana --no-segment   # ingest_jsonl_fast.py:293-299
python scripts\classify_doc.py --doc samba_purana_seg --apply
python scripts\diag_retire_check.py --src upapurana_samba_purana --keep samba_purana_seg            # diag_retire_check.py:120-121
python scripts\retire_doc.py --doc upapurana_samba_purana --supersedes samba_purana_seg --dry-run   # retire_doc.py:96-103
python scripts\retire_doc.py --doc upapurana_samba_purana --supersedes samba_purana_seg --yes
# Saura: the same seven lines with upapurana_saura_purana and saura_purana_seg
```
Read the dry-run preview before running `--yes`. resegment_doc.py strips the publisher header only from the first verse
of the whole text (resegment_doc.py:41-43, 70-72). Every MUM page begins "[Sāmba Purāṇa] साम्बपुराणम् MAHARISHI
UNIVERSITY OF MANAGEMENT / VEDIC LITERATURE COLLECTION", so that header can stick to the first verse of each page.
Retiring the scan drops its 12 and 9 English, which were made from Tesseract's text. Also add the new codes to
configs\collections.json on the Shelf page.

## 1. Vrddha-Harita (doc 61): its 201 PDFs under the old stem (about $0.34-0.78 of vision)
**NO SCRIPT** maps an old page stem to another text: there is no --pdf-stem flag. repair_text.py finds pages with
`^<doc>_(\d{4})` (repair_text.py:115-123), and the desk itself says so: "its scan's pages are under
smriti_16harita_smriti (retired): a vision repair there would need its re-segmentation again" (text_path.json).
ocr_consensus.py works from files and never writes the database (docstring; ocr_consensus.py:515-533, 566-567), so
the chain below is built from existing scripts. The middle text gets a new code because retire_doc renames a text to
`<code>-RETIRED` (retire_doc.py:188-189), and `smriti_16harita_smriti-RETIRED` already exists.
```powershell
python scripts\ocr_consensus.py --doc smriti_16harita_smriti --threshold 101 --include-unassessed                      # plan (RUNBOOK.md:2508-2509 form)
python scripts\ocr_consensus.py --doc smriti_16harita_smriti --threshold 101 --include-unassessed --yes --max-usd 0.80   # vision + merge -> data\raw_merged\smriti_16harita_smriti_NNNN.jsonl
python scripts\repair_text.py --doc smriti_16harita_smriti_vpages --withdraw "vision pages of the Vrddha-Harita scan, only for its re-segmentation; not for the site"   # precaution: keeps the middle text out of the mirror (corpus_sync.py:535,543)
python scripts\ingest_jsonl_fast.py --doc smriti_16harita_smriti_vpages --glob "data/raw_merged/smriti_16harita_smriti_*.jsonl" --source given --category smriti --no-segment
python scripts\resegment_doc.py --src-doc smriti_16harita_smriti_vpages --new-doc smriti_16harita_smriti_vseg --dry-run
python scripts\resegment_doc.py --src-doc smriti_16harita_smriti_vpages --new-doc smriti_16harita_smriti_vseg --yes
python scripts\ingest_jsonl_fast.py --doc smriti_16harita_smriti_vseg --glob "data/raw/smriti_16harita_smriti_vseg_*.jsonl" --source given --category smriti --no-segment
python scripts\classify_doc.py --doc smriti_16harita_smriti_vseg --apply
python scripts\diag_retire_check.py --src smriti_16harita_smriti_seg --keep smriti_16harita_smriti_vseg
python scripts\retire_doc.py --doc smriti_16harita_smriti_seg --supersedes smriti_16harita_smriti_vseg --dry-run
python scripts\retire_doc.py --doc smriti_16harita_smriti_seg --supersedes smriti_16harita_smriti_vseg --yes
python scripts\retire_doc.py --doc smriti_16harita_smriti_vpages --supersedes smriti_16harita_smriti_vseg --yes
```
Retiring doc 61 drops its 59 English, made from Tesseract's text. Next, translation (paid):
translate_passages.py --doc smriti_16harita_smriti_vseg.

## 3. Padma Purana, Patala Khanda: what blocks it
- **The block:** automaton.py:485-488, LONGWORD_BLOCK = 25.0 (automaton.py:188). Recomputed on the backup's current
  text (16,084 vision rows, 3,930 tesseract-fallback rows): 28.0% of 55,335 words are longer than 20 characters.
  The 1895 print sets words without spaces (page 150: "भजामिनान्द्यमनसाताहैर्जेविद्यंनृपः ॥"), so more OCR will not
  clear it. The doc_stage row dates from 27 Sep.
- **NO SCRIPT** separates the words: sandhi_split.py's safe mode splits only at dandas and spaces
  (sandhi_split.py:14-24), and Vidyut's cheda is marked experimental (ling_kosha.py:12-30).
- **NO SCRIPT** joins the half-verse rows: resegment_doc.py needs a number at the end of a line, but on page 150 only
  2 of 17 lines have one ("॥ ७९ ॥" sits inside the line).
- **The block is advisory:** translate_passages.py does not read doc_stage, and text_path's path for this text is
  "translate".
- **Cheapest documented way:** finish the vision, then translate as it stands (paid; about 20,000 half-verse rows).
```powershell
python scripts\repair_text.py --doc SP_4214_Pataal_Khanda_from_Padma_Puran_1895_-_Sri_Venkateshwar_Press --repair --partial --max-usd 0.70   # 67 pages at about $0.0089/page; --partial: repair_text.py:814-815
python scripts\reingest_pages.py --doc SP_4214_Pataal_Khanda_from_Padma_Puran_1895_-_Sri_Venkateshwar_Press
python scripts\reingest_pages.py --doc SP_4214_Pataal_Khanda_from_Padma_Puran_1895_-_Sri_Venkateshwar_Press --apply
```

## 4. Saradatilaka Tantra II (free: split and Tesseract; desk only)
Code `sharada_tilaka_tantra_ii` (text_path.json and data\manifests already use it); category `tantra` (as doc 48).
The page splitter writes `<prefix>_0001.pdf` onward (tools\split_pdf_pages.py:98, 126). Page 1 would therefore
overwrite the unsplit file, which is itself named `..._0001.pdf`, so move it out first (the precedent is
inbox\_unsplit\siddhanta_shiromani.pdf; witness_first.py:907). The dashboard uses tools\split_pdf_pages.py
(dashboard.py:691-693).
```powershell
Move-Item "inbox\sharada_tilaka_tantra_ii_0001.pdf" "inbox\_unsplit\sharada_tilaka_tantra_ii.pdf"
python tools\split_pdf_pages.py "inbox\_unsplit\sharada_tilaka_tantra_ii.pdf" -o inbox -p sharada_tilaka_tantra_ii   # 653 pages -> inbox\sharada_tilaka_tantra_ii_0001..0653.pdf
python scripts\repair_text.py --doc sharada_tilaka_tantra_ii --withdraw "Saradatilaka Part II, Chaukhamba Sanskrit Pratishthan, Delhi, 2001, ed. and Hindi tr. Dr. Sudhakar Malaviya: in copyright; on the desk only"
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5057/api/ocr -ContentType "application/json" -Body '{"doc": "sharada_tilaka_tantra_ii"}'   # Tesseract (free): dashboard.py:1187-1225
# when the OCR job is done (take the backup again):
python scripts\ingest_jsonl_fast.py --doc sharada_tilaka_tantra_ii --glob "data/raw/sharada_tilaka_tantra_ii_*.jsonl" --category tantra
python scripts\classify_doc.py --doc sharada_tilaka_tantra_ii --apply      # the dashboard chains this after an ingest (dashboard.py:1285-1288)
```
- **Rights:** withdraw is the desk's off-the-site state (the Daivat-Sanhita precedent, RUNBOOK.md:2508). It writes
  the register without opening the database (repair_text.py:835-842), so it can go first, before anything is
  ingested. corpus_sync.py then leaves the text out (corpus_sync.py:535, 543), and so do the vision rounds
  (repair_auto.py:89).
- **Translating a withdrawn text:** translate_passages.py refuses a whole-text run on a withdrawn text unless given
  `--allow-held` (translate_passages.py:398-400).
- **NO SCRIPT for configs\edition_rights.json:** add an entry by hand, as for the six texts already there:
  edition = the above; notice "(c) Chaukhamba Sanskrit Pratishthan, first edition 2001"; evidence "the scan's pages 6
  and 7"; withhold_frontmatter true. Its "never_show" is read only for e-text witnesses (corpus_sync.py:416-426, 494).
- **Vision later (paid, about $2.53):**
  `python scripts\ocr_consensus.py --doc sharada_tilaka_tantra_ii`, then the same with `--yes --max-usd 2.60`.

## 5. Lalitavistara from the local zip (free)
etext_witness.py does not read zips (it has no zipfile import). Its `--url` fetches the file and saves it into
sources\<doc>\. The local route is gretil_library.py --extract (gretil_library.py:44-47, 634-676). The zip member
exists (927,882 bytes). Catalogue URL: https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_lalitavistara.htm
(CC BY-NC-SA 4.0; Vaidya 1958; data entry by the DSBC Input Project).
```powershell
python scripts\gretil_library.py --extract 1_sanskr/tei/transformations/html/sa_lalitavistara.htm --doc LalitaVistara
python scripts\etext_witness.py --doc LalitaVistara --file sources\LalitaVistara\sa_lalitavistara.htm          # preview, writes nothing
python scripts\etext_witness.py --doc LalitaVistara --file sources\LalitaVistara\sa_lalitavistara.htm --write
python scripts\etext_witness.py --doc LalitaVistara --ingest --witness LalitaVistara__w_gretil                  # its own backup first
```

## 6. Ramayana, Bala Kanda: withdraw the scan, use GRETIL's text (free)
Only this text carries the "Cosmic Software" notice: data\raw\ramayana_ramayana1_bala_0001.jsonl and DB page 1.
24 other texts carry MUM's "VEDIC LITERATURE COLLECTION" running head, but no notice was found in their raw pages 1-2.
```powershell
python scripts\repair_text.py --doc ramayana_ramayana1_bala --withdraw "the scan's page 1: (c) 2003 Cosmic Software and Vedic Engineering, for on-line use only, distribution prohibited; GRETIL's Ramayana (CC BY-NC-SA 4.0) instead"   # RUNBOOK.md:1751-1758
python scripts\corpus_sync.py            # the next FULL mirror run retires it on the site (RUNBOOK.md:1755-1756); then:
python scripts\corpus_sync.py --apply
python scripts\gretil_library.py --extract 1_sanskr/tei/transformations/html/sa_rAmAyaNa.htm --doc ramayana_ramayana1_bala
python scripts\etext_witness.py --doc ramayana_ramayana1_bala --file sources\ramayana_ramayana1_bala\sa_rAmAyaNa.htm
python scripts\etext_witness.py --doc ramayana_ramayana1_bala --file sources\ramayana_ramayana1_bala\sa_rAmAyaNa.htm --write
python scripts\etext_witness.py --doc ramayana_ramayana1_bala --ingest --witness ramayana_ramayana1_bala__w_gretil
```
- **The file:** sa_rAmAyaNa.htm, 4,938,140 bytes in the zip, CC BY-NC-SA 4.0, data entry by Muneo Tokunaga, from John
  Smith's Ramayana page. It is all seven kandas: no etext_witness flag limits a range (as with the Markandeya,
  adhyayas 1-93 against a scan of 1-15).
- **Do not use ram_01_u.htm:** it is a legacy file, "reference only".
- **Vision spend stops:** the withdrawal and the witness both make the vision rounds skip this scan
  (repair_auto.py:63-66, 89).

## 7. The three old inbox stems: needed, not duplicates
- smriti_16harita_smriti (201 PDFs): the only scan of doc 61, used in section 1.
- smriti_14manu_smriti (208 PDFs; 208 vision pages already paid for and merged): the only scan of
  smriti_14manu_smriti_seg. Its English is on the GRETIL copy (3,055), so the scan is the print check; the same chain
  as section 1 would bring the paid vision reading in for free.
- upapurana_nilamata_purana (109 PDFs, Tesseract only): the only scan of nilamata_seg (1,380 English). No e-text exists.

Keep all three. The only duplicates are derived files: data\raw holds both `<old>_NNNN.jsonl` and `<new>_seg_NNNN.jsonl`.

## Satapatha commentary (doc 56)
Both statements are in the print:
- **The running heads say Sayana:** 129 rows read "सायणभाष्यसमेतम्" or "सायणाभाष्यसमेतम्". For example, page 160, item 1,
  first line: "[पृ० १ खं० ११ ब्रा० ] सायणाभाष्यसमेतम् । (१५९)"; page 154: "[बृ० ३ अ०, १० ब्रा०] सायणभाष्यसमेतम् । ( १५६ )".
- **The commentary is credited to Vasudevabrahma:**
  - title, page 1, item 2: "चतुर्दशे काण्डे १४वासुदेवब्रह्मकाशिकारख्यभाष्यसमेता / बृहदारण्यकोपनिषत्"
  - page 2, item 3: "श्रीमद्वामुदेवब्रह्मभगवत्कृतं वासुदेवप्रकाशिकाख्यं भाष्यम्"
  - colophon, page 157, item 10: "इति ... श्रीवासुदेवब्रह्माणः कृतौ ... वासुदेवप्रकाशिकायां तृतीयेऽध्याये ..."
  - 38 rows name वासुदेवप्रकाशिका.
- **The editor's note on page 2, item 6** cites "श्रीमत्सायणभाष्ये" for this upanisad. Its OCR is garbled; my reading is
  that Sayana's bhasya on it was referred to but not available, so treat that as tentative.

Conclusion: the commentary printed is Vasudevabrahma's Vasudevaprakasika. The Sayana running head is the series' title.

## 8. Rgveda: GRETIL's Aufrecht samhita as a second witness of 476948-Rgveda-samhita_Vol-ii (free)
**The file:** one file holds all ten mandalas. The zip member is `1_sanskr/tei/transformations/html/sa_Rgveda-edAufrecht.htm`
(3,696,510 bytes; the plain text is 1,494,070 bytes and the TEI XML 5,075,116 bytes). From data\gretil\catalog.jsonl:
- licence: CC BY-NC-SA 4.0
- data entry: "Barend A. Van Nooten and Gary B. Holland"
- contribution: "Detlef Eichler"
- URL: https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_Rgveda-edAufrecht.htm

The other Rgveda files in the zip are legacy files marked "reference only" (rights as the source edition's):
rv_01_u..rv_10_u.htm (Aufrecht 1877, "research-only"), rv_hn01u..rv_hn10u.htm and rvh1-10u.htm.

**The witness's name:** etext_witness names a witness `<doc>__w_<slug>`. The slug defaults to the site ("gretil"),
is lowercased, and must be 1-20 letters or digits (etext_witness.py:1089-1091, 1362-1363). Without `--slug`,
`--write` refuses, because `476948-Rgveda-samhita_Vol-ii__w_gretil` (the padapatha) already has 10,564 passages:
"Wipe it first ... or choose another --slug" (etext_witness.py:1199-1205). `--witness` is read only by `--ingest`
(etext_witness.py:1338, 1260-1265), so the name is set by `--slug gretilsam` at the preview and `--write`.
```powershell
python scripts\gretil_library.py --extract 1_sanskr/tei/transformations/html/sa_Rgveda-edAufrecht.htm --doc 476948-Rgveda-samhita_Vol-ii   # -> sources\476948-Rgveda-samhita_Vol-ii\sa_Rgveda-edAufrecht.htm (+ .json); the padapatha's file there has another name
python scripts\etext_witness.py --doc 476948-Rgveda-samhita_Vol-ii --file "sources\476948-Rgveda-samhita_Vol-ii\sa_Rgveda-edAufrecht.htm" --slug gretilsam           # preview, writes nothing
python scripts\etext_witness.py --doc 476948-Rgveda-samhita_Vol-ii --file "sources\476948-Rgveda-samhita_Vol-ii\sa_Rgveda-edAufrecht.htm" --slug gretilsam --write   # data\raw_witness\476948-Rgveda-samhita_Vol-ii__w_gretilsam\; the register says "witness" (local only)
python scripts\etext_witness.py --doc 476948-Rgveda-samhita_Vol-ii --ingest --witness 476948-Rgveda-samhita_Vol-ii__w_gretilsam                                   # its own backup first, then ingest_jsonl_fast.py
```
**Numbering:** yes, mandala.sukta.rc, but it comes from the references, not from `--pages`.
- The file puts `RV_1,162.01` on the line before each verse. R_ABBR (etext_witness.py:79) and take_ref
  (etext_witness.py:433-438) read it, and norm_ref turns it into verse_ref `1.162.1`; chapter = mandala.sukta, `1.162`
  (etext_witness.py:476-479).
- The padapatha witness already in the database was read the same way: its page 1300 is verse_ref `6.61.3`,
  chapter `6.61`.
- `--pages` decides only how verses are grouped into pages. auto = verses unless the file has 5 or more form feeds
  (etext_witness.py:472). An e-text is cut into pages of `--per-page` (20) verses, and a page never crosses a sukta
  (paginate, etext_witness.py:603-612). `--pages verses` gives the same result here.

**Check in the preview:** the file is accented (U+0331 and U+030D, e.g. "a̱gnim"). etext_witness has no rule for
these marks: no U+0331 or U+030D appears in the script. They may survive into the Devanagari. The measure against the
scan uses only consonants, so it is unaffected; the displayed text and the English input are not. The padapatha
witness, from the Sansknet input, is unaccented.
