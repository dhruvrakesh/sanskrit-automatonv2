#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
elsewhere.py  (2026-12-11)  TRANSLATED_ELSEWHERE_2026_12_11

One translation per passage, as far as it can be found (the owner, 11 Dec: "WE HAVE A SUBSTANTIAL SHATAPATHA BRAHMANA
TRANSLATION .. WHY ARE WE DISREGARDING THAT .. rather than repeating texts"): which of a text's passages without
English are in a full English already elsewhere on the desk? GRETIL's Satapatha (satapatha_madhyandina__w_gretil,
kandas 1-11, 13 and 14) and the scan of its Kanda 14.4-14.9 with Sayana's bhashya (2015_405693_Shatpath-Brahmanam, in
English) are two texts to translate_passages.py's one-translation rule (GRETIL_FIRST_P0_2026_12_11 pairs a scan only
with its own witness, <scan>__w_<site>); this finds the passages themselves, whatever the texts are called. Free and
read-only: no model is called, the database is opened read-only and nothing in it is written.

  English      full English only: a passage's translation (not the lacuna token alone) whose translation_qa, where
               set, is 0.7 or more (QA_FULL: text_filters' 0.9 and 0.7 are an English over 3.5 and 5 times the
               Sanskrit) and which is as long as its own Sanskrit or longer (EN_RAW 1.0: text_filters' "short" bands,
               0.85 and 0.6, are under it; a full page's English is about 2.2 times its Sanskrit), or its scholarly
               English (scholar_translations, its latest version passed, as long; flagged or doubted is not English
               here). A passage of this text with its own passed scholarly English is left out with no matching
               ("scholar_translations:<doc>"); one with a translation_history row (cleared by a heal: heal_lowqa
               fills it again) never is
  the letters  as witness_first.py reads both sides (flat: the sandhi spacing folded) and source_fidelity.py folds
               them (norm: spaces, dandas, numbers, accents, avagraha dropped, a nasal before a consonant and a final
               m read as the anusvara, ..., and cha read as ca: GRETIL's Satapatha lost every ch), counted in aksharas
               (sf.AKSHARA); then, alike on both sides, what an edition or an OCR changes and a translation does not
               see: the anusvara and the visarga dropped, a long i, u or r-vowel read short, b read v, the retroflex
               n read n, a doubled consonant read single (dharmma, sattva; ddh as dh)
  an anchor    7 aksharas running (K). A passage's anchors are its distinct ones; one met in more than 25 (COMMON)
               of the text's own passages without English is a formula and is not counted; a passage with fewer than
               3 (MIN_ANCHORS) anchors is too short to judge (a span may still cover it)
  found        (1) at least 25% (SHARE) of its anchors, and 3 at least, lie in passages with full English of ONE
               other text, within 3 (WINDOW) of its pages running (the place: the passage there with the most);
               (2) aligned there: 70% (ALIGNED) of its aksharas in runs of 3 or more alike within 2 pages of the place
               (a mantra a Brahmana quotes in a longer kandika is not the kandika); (3) that English long enough: the
               English of the passages its anchors met there is 0.5 (EN_FACTOR) times the letters of all the passages
               whose place it is, or more (one sentence of English for six verses is not their translation);
               (4) another of the 3 (NEIGHBOUR) passages on either side found in the same text within 3 (NEAR_PAGES)
               pages (witness_first.py's keep_neighbours: a lone find is a formula met by chance)
  a span       12 (SPAN_GAP) passages or fewer not found between two found in the same text, these within 12
               (SPAN_PAGES) of its pages, are inside a translated span and left out too, when every passage of that
               text between the two has full English, their English is 0.5 times the run's letters and their letters
               0.7 (SPAN_LETTERS) of the run's, or more, and a span passage of 12 (SPAN_MIN) aksharas or more aligns
               half (SPAN_ALIGNED) of its aksharas in that English over the span (there, not only room for it; a page
               marker or a heading may stay with its span). A longer run is a gap (the Markandeya's adhyayas 16-18,
               214 passages, and 32-80, 2,392) and is translated
  calibrated   11 Dec, on the backup of that day (python scripts\\elsewhere.py --doc A --among B, with
               --every-passage where both have English), recall / precision of what is left out:
               the Satapatha's 14.4-14.9 in its scan 510 of 541 (94.3%) / 100% (none of 14.1-14.3, which the scan
               lacks); the Markandeya's adhyayas 1-15 in its scan 1,078 of 1,216 (88.7%) / 100%; the Manu's segmented
               scan in its witness 2,517 of 2,550 (98.7%); the Nirukta's witness in its scan 280 of 648 (43%, much of
               its English partial) / 100%; the Natyasastra's scan in its witness 97% of what source_fidelity's
               aligner pairs, in the other edition 78%; a smriti against a purana, the Satapatha against the
               Mahabharata, the Astadhyayi against the Nirukta: 0 left out; the Satapatha against the two Yajurveda
               samhitas: 9 and 7 kandikas that are 70% or more a quoted mantra. What is not found is translated again
  the text     elsewhere.text_level: the text-level rule (GRETIL_FIRST_P0) still holds when the text's own scan or
               witness has English on 80% (HOLD_SHARE) of its passages and letters enough to hold it all, and more
               than 2% (HOLD_LEFT) of this text's passages without English are not explained here
  elsewhere    every other text with English: its own scan or e-text witness counts too (the one-translation rule
               then holds passage by passage), except when the caller passes exclude (translate_passages.py and
               witness_batch.py with --both: the text's own scan and witnesses do not count). Noise and front matter
               are left out on both sides
  fast         the text's passages without English are indexed by their anchors (a dict of hashed anchors); the
               passages with English of the other texts are read once, each looked up anchor by anchor; only the
               passages found are aligned. Several texts are found in one reading (for_docs, --witnesses, --largest)

  python scripts\\elsewhere.py --doc satapatha_madhyandina__w_gretil               per other text: counts, pages
  python scripts\\elsewhere.py --doc satapatha_madhyandina__w_gretil --list        each one: where, the first letters
                                                                                   of both, the English's length
  python scripts\\elsewhere.py --doc 476948-Rgveda-samhita_Vol-ii__w_gretil --include-from sama_veda_sama_veda
                                                                                   one source's English not counted
  python scripts\\elsewhere.py --doc satapatha_madhyandina__w_gretil --chapters 1  and kanda by kanda (1: the
                                                                                   chapter's first part; 0: whole)
  python scripts\\elsewhere.py --witnesses --largest 10                            every e-text witness and the 10
                                                                                   texts with most passages without
                                                                                   English, one line each
  python scripts\\elsewhere.py --doc X --db D:\\backups\\context_20261211.db --immutable   (a backup; nothing kept)

The map of a text is kept in data\\elsewhere\\<doc>.json with the database's stamp (its file's and its -wal file's
time and size) and its as_of; it is found again when the stamp, the rules or the database differ, or with --fresh. A
backup (--immutable) and --no-write keep none. witness_batch.py leaves these passages out of a batch (its plan says
how many and where) and translate_passages.py out of a whole-text English run; both then translate the rest
without the text-level refusal unless text_level holds; --include-elsewhere (or SA_INCLUDE_ELSEWHERE=1) restores the
text-level rule as it was. The last lines are VERDICT:, NEXT: and ALSO:, as the desk's other
scripts print them.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sqlite3
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

MARK = "TRANSLATED_ELSEWHERE_2026_12_11"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import source_fidelity as sf   # noqa: E402  norm (the folding), AKSHARA (the aksharas)
import witness_first as wf     # noqa: E402  flat (the sandhi spacing folded), GEMINATE, ASPIRATE

# ---------------------------------------------------------------- the rules (each a constant and a flag)
K = 7                  # an anchor: this many aksharas running (--k)
SHARE = 0.25           # a passage is found when this share of its anchors ... (--share; calibrated, see above)
MIN_ANCHORS = 3        # ... and this many at least (a passage with fewer anchors is not judged) (--min-anchors)
WINDOW = 3             # ... lie within this many pages of ONE other text (--window)
COMMON = 25            # an anchor in more of the text's own passages than this is a formula: not counted (--common)
NEIGHBOUR = 3          # a find is kept when one of the passages this near on either side ... (--neighbour)
NEAR_PAGES = 3         # ... is found in the same text within this many pages of it (--near-pages)
ALIGNED = 0.70         # the second step: this share of its aksharas aligned in runs there (--aligned; 0: no step)
MIN_RUN = 3            # a run of this many aksharas alike, at least, counts in the alignment
QA_FULL = 0.7          # an English is full when its translation_qa is this or more (or not set) (--qa-full): the
                       # heuristic's 0.9 and 0.7 are an English over 3.5 and 5 times the Sanskrit (long, as with a
                       # commentary), its 0.6 one under 0.6 of it (partial); --qa-full 1 counts only the 1.0s
EN_RAW = 1.0           # ... and its characters are this many times its own Sanskrit's, or more (--en-raw: below it
                       # text_filters scores an English 0.85 or 0.6, the "short" bands: a partial English)
EN_FACTOR = 0.5        # ... and its characters are this many times the letters of all mapped to it (--en-factor)
SPAN_GAP = 12          # passages not found between two found in the same text, at most this many running ... (--span-gap)
SPAN_PAGES = 12        # ... the two found within this many of that text's pages: inside a translated span (--span-pages),
SPAN_LETTERS = 0.7     # when that text has, from the one to the other, this share of the run's letters (--span-letters)
SPAN_ALIGNED = 0.5     # and a span passage of SPAN_MIN aksharas or more aligns this share there (--span-aligned)
SPAN_MIN = 12          # (a shorter one, a page marker or a heading, is left out with its span)
HOLD_SHARE = 0.80      # the text-level rule holds when its own scan or witness has English on this share ... (hold)
HOLD_LEFT = 0.02       # ... and more than this share of its passages without English is not explained here (hold;
                       # with --qa-full 1 the Manu's segmented scan leaves 123 of 2,550, 4.8%, unexplained though its
                       # witness has English on 3,055 of 3,057: the matcher's misses, not untranslated text)
SCHOLAR = "scholar_translations"   # the scholarly English (scholar_translate.py): English when its latest is passed
FOLD_CH = True         # cha read as ca on both sides (GRETIL's Satapatha lost every ch; source_fidelity --fold-ch)
FETCH = 2000           # rows read at a time
SKIP_TYPES = ("noise", "frontmatter")
LACUNA = re.compile(r"\[\s*(?:illegible|\u0905\u0938\u094d\u092a\u0937\u094d\u091f)\s*\]", re.I)
NOT_WORD = re.compile(r"[\W_]+")
LOOSE = str.maketrans({"\u0902": None, "\u0903": None,                       # the anusvara, the visarga: dropped
                       "\u0940": "\u093f", "\u0942": "\u0941", "\u0944": "\u0943",   # long vowel signs: short
                       "\u0908": "\u0907", "\u090a": "\u0909", "\u0960": "\u090b",   # long vowels: short
                       "\u092c": "\u0935", "\u0923": "\u0928"})                      # b: v; the retroflex n: n
DOUBLED = re.compile("([\u0915-\u0939])\u094d(?=\\1)")                       # kk, tt, mm: one


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _aspirate(m) -> str:
    return m.group(2) if wf.ASPIRATE.get(m.group(1)) == m.group(2) else m.group(0)


def letters(text: str) -> str:
    """The passage's letters as they are compared (see above): the same on both sides."""
    s = sf.norm(wf.flat(text or ""), FOLD_CH)
    s = DOUBLED.sub("", s)
    s = wf.GEMINATE.sub(_aspirate, s)
    return s.translate(LOOSE)


def anchors_of(s: str, k: int = K) -> set:
    """The distinct anchors (k aksharas running), hashed, of letters s."""
    sp = [m.span() for m in sf.AKSHARA.finditer(s)]
    if len(sp) < k:
        return set()
    return {hash(s[sp[i][0]:sp[i + k - 1][1]]) for i in range(len(sp) - k + 1)}


def anchors(text: str, k: int = K) -> set:
    """The passage's distinct anchors, hashed."""
    return anchors_of(letters(text), k)


def bare(translation: str) -> bool:
    """An English that is nothing but the lacuna token and punctuation: not English."""
    return not NOT_WORD.sub("", LACUNA.sub("", translation or ""))


def _scope(con) -> tuple:
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    scope = (" AND COALESCE(p.text_type,'mula') NOT IN (%s)" % ",".join("'%s'" % t for t in SKIP_TYPES)
             if "text_type" in cols else "")
    return scope, ("p.chapter" if "chapter" in cols else "NULL"), \
        ("p.translation_qa" if "translation_qa" in cols else "NULL")


def _table(con, name: str) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone())


def partners(con, doc: str) -> list:
    """The text's own copies, as translate_passages.py's one-translation rule pairs them: a scan X and its e-text
    witnesses X__w_<site>."""
    scan = doc.split("__w_")[0]
    rows = con.execute("SELECT code FROM docs WHERE code = ? OR substr(code, 1, ?) = ?",
                       (scan, len(scan) + 4, scan + "__w_")).fetchall()
    return sorted(c for (c,) in rows if c != doc)


def rules(k=K, share=SHARE, min_anchors=MIN_ANCHORS, window=WINDOW, common=COMMON, neighbour=NEIGHBOUR,
          near_pages=NEAR_PAGES, aligned=ALIGNED, qa_full=QA_FULL, en_factor=EN_FACTOR, span_gap=SPAN_GAP,
          span_pages=SPAN_PAGES, span_letters=SPAN_LETTERS, en_raw=EN_RAW, span_aligned=SPAN_ALIGNED, exclude=()) -> dict:
    return {"k": int(k), "share": float(share), "min_anchors": int(min_anchors), "window": int(window),
            "common": int(common), "neighbour": int(neighbour), "near_pages": int(near_pages),
            "aligned": float(aligned), "min_run": MIN_RUN, "qa_full": float(qa_full), "en_factor": float(en_factor),
            "span_gap": int(span_gap), "span_pages": int(span_pages), "span_letters": float(span_letters),
            "en_raw": float(en_raw), "span_aligned": float(span_aligned), "span_min": SPAN_MIN,
            "fold_ch": FOLD_CH, "scholar": "passed",
            "exclude": sorted(exclude or ())}


def scholar_english(con) -> dict:
    """{passage id: characters of its scholarly English} of the passages whose latest scholar_translations version is
    passed and not empty (a flagged or doubted one is not English here)."""
    if not _table(con, SCHOLAR):
        return {}
    last = {}
    for pid, ver, st, n in con.execute("SELECT passage_id, version, status, LENGTH(TRIM(COALESCE(translation,''))) "
                                       "FROM %s" % SCHOLAR):
        if pid not in last or (ver or 0) >= last[pid][0]:
            last[int(pid)] = (ver or 0, st, int(n or 0))
    return {pid: n for pid, (ver, st, n) in last.items() if st == "passed" and n > 0}


def healed_ids(con) -> set:
    """The passages with a row in translation_history (translated once, cleared since: heal_lowqa fills them again):
    never left out here."""
    if not _table(con, "translation_history"):
        return set()
    return {int(r[0]) for r in con.execute("SELECT DISTINCT passage_id FROM translation_history")}


def english_len(translation, qa, pid, sch: dict, qa_full: float = QA_FULL, raw: str = "", en_raw: float = EN_RAW) -> int:
    """The characters of a passage's full English, 0 when it has none: its translation, when not the lacuna token
    alone, its translation_qa (where set) is qa_full or more and it is en_raw times its own Sanskrit (raw) or longer;
    else its passed scholarly English, as long."""
    t = (translation or "").strip()
    need = en_raw * len((raw or "").strip())
    if t and not bare(t) and (qa is None or float(qa) >= qa_full) and len(t) >= need:
        return len(t)
    n = sch.get(pid, 0)
    return n if n >= need else 0


def aligned_share(u: str, S: str, min_run: int = MIN_RUN) -> float:
    """The share of u's aksharas (letters()) that lie in runs of min_run or more alike in S (difflib's matcher)."""
    tu, ts = sf.aksharas(u), sf.aksharas(S)
    if not tu or not ts:
        return 0.0
    m = SequenceMatcher(None, tu, ts, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks() if b.size >= min_run) / float(len(tu))


# ---------------------------------------------------------------- finding
def _place(lst: list, need: float, window: int):
    """lst: [(page, idx, anchor)] of one other text. (the most distinct anchors within `window` pages running, the
    passage (page, idx) there with the most of them, the passages there with 2 of them or more), or None when it
    is fewer than need."""
    lst.sort(key=lambda h: (h[0], h[1]))
    cnt, lo, best, p0 = {}, 0, 0, None
    for hi in range(len(lst)):
        g = lst[hi][2]
        cnt[g] = cnt.get(g, 0) + 1
        while lst[hi][0] - lst[lo][0] >= window:
            y = lst[lo][2]
            cnt[y] -= 1
            if not cnt[y]:
                del cnt[y]
            lo += 1
        if len(cnt) > best:
            best, p0 = len(cnt), lst[lo][0]
    if best < need:
        return None
    per = {}
    for page, idx, g in lst:
        if p0 <= page < p0 + window:
            per.setdefault((page, idx), set()).add(g)
    (page, idx), _ = max(per.items(), key=lambda kv: (len(kv[1]), -kv[0][0], -kv[0][1]))
    return best, page, idx, frozenset(key for key, gs in per.items() if len(gs) >= 2) | {(page, idx)}


def find_many(con, docs: list, exclude: dict = None, k: int = K, share: float = SHARE, min_anchors: int = MIN_ANCHORS,
              window: int = WINDOW, common: int = COMMON, neighbour: int = NEIGHBOUR, near_pages: int = NEAR_PAGES,
              aligned: float = ALIGNED, qa_full: float = QA_FULL, en_factor: float = EN_FACTOR,
              span_gap: int = SPAN_GAP, span_pages: int = SPAN_PAGES, span_letters: float = SPAN_LETTERS,
              en_raw: float = EN_RAW, span_aligned: float = SPAN_ALIGNED, among=None, every_passage: bool = False,
              scores: bool = False) -> dict:
    """{doc: result} for each text in docs, in one reading of the passages with English. A result:
    {"doc", "map": {passage rowid: (other text, its page_no, its idx, how)}: how "found" (its own words there),
    "span" (between two found in that text: idx None, the page the first one's), "scholar" (its own scholarly
    English); "counts": {other text: {"n", "found", "span", "pages": [first, last] there, "here": [first, last] of
    this text's pages, "chapters": [first, last] of this text's}}; "candidates" (passages without English), "judged"
    (with min_anchors anchors or more), "found", "scholar", "span", "healed" (with translation_history: not left
    out), "lone" (no neighbour agreed), "unaligned", "short" (that text's English too short for what was mapped to
    it): left in; "by_chapter": {chapter: [candidates, left out]}, "english" (passages with full English read),
    "seconds", "rules"}. exclude: {doc: [texts whose English does not count for it]}; the text itself never counts
    (but a passage's own scholarly English does).
    For calibration (--among, --every-passage; scores for a script): among, only these texts' English;
    every_passage, the text's passages with English too are candidates (and its scholarly English is not taken as
    found); scores, "scores": {rowid: [anchors there, anchors, other text or None, its page, its idx, chapter, page
    here]} of every passage judged (the best text, before the share, the alignment and the neighbours)."""
    t0 = time.time()
    exclude = exclude or {}
    scope, chap, qcol = _scope(con)
    sch = scholar_english(con)
    healed = healed_ids(con) if not every_passage else set()
    cand, ranges, index, own = [], [], {}, {}
    for t, doc in enumerate(docs):
        rows = con.execute("SELECT p.rowid, p.page_no, p.idx, %s, p.text FROM passages p JOIN docs d ON d.id = p.doc_id "
                           "WHERE d.code = ?%s%s ORDER BY p.page_no, p.idx" % (
                               chap, "" if every_passage else " AND TRIM(COALESCE(p.translation,'')) = ''", scope),
                           (doc,)).fetchall()
        lets = [letters(r[4]) for r in rows]
        per = [anchors_of(x, k) for x in lets]
        df = {}
        for gs in per:
            for g in gs:
                df[g] = df.get(g, 0) + 1
        start = len(cand)
        for r, gs, x in zip(rows, per, lets):
            keep = [g for g in gs if df[g] <= common]
            c = len(cand)
            pid = int(r[0])
            cand.append((t, pid, r[1], r[2], r[3], len(keep), len(x)))
            if pid in healed:
                continue          # cleared by a heal: heal_lowqa fills it again
            if not every_passage and pid in sch:
                own[c] = True     # its own scholarly English: found, no matching
                continue
            if len(keep) >= min_anchors:
                for g in keep:
                    v = index.get(g)
                    if v is None:
                        index[g] = c
                    elif type(v) is int:
                        index[g] = [v, c]
                    else:
                        v.append(c)
        ranges.append((start, len(cand)))
        del per, df, rows, lets
    skip = [set([doc]) | set(exclude.get(doc) or ()) for doc in docs]
    every = set.intersection(*skip) if skip else set()
    names, hits, n_en, en_len = {}, {}, 0, {}
    english = "(TRIM(COALESCE(p.translation,'')) <> ''%s)" % (
        " OR p.id IN (SELECT passage_id FROM %s)" % SCHOLAR if sch else "")
    if index:
        only, args = "", ()
        if among is not None:
            only, args = " AND d.code IN (%s)" % ",".join("?" * len(among)), tuple(among)
        q = con.execute("SELECT d.code, p.page_no, p.idx, p.text, p.translation, %s, p.id FROM passages p JOIN docs d "
                        "ON d.id = p.doc_id WHERE %s%s%s" % (qcol, english, scope, only), args)
        while True:
            part = q.fetchmany(FETCH)
            if not part:
                break
            for code, page, idx, text, tr, qa, pid in part:
                if code in every:
                    continue
                n = english_len(tr, qa, pid, sch, qa_full, text, en_raw)
                if not n:
                    continue
                n_en += 1
                o = None
                for g in anchors(text, k):
                    v = index.get(g)
                    if v is None:
                        continue
                    for c in ((v,) if type(v) is int else v):
                        if code in skip[cand[c][0]]:
                            continue
                        if o is None:
                            o = names.setdefault(code, len(names))
                            en_len[(o, page, idx)] = n
                        hits.setdefault(c, []).append((o, page, idx, g))
    best_of = {}
    for c, hs in hits.items():
        by = {}
        for o, page, idx, g in hs:
            by.setdefault(o, []).append((page, idx, g))
        best = None
        for o, lst in sorted(by.items(), key=lambda kv: -len({h[2] for h in kv[1]})):
            if len({h[2] for h in lst}) < max(min_anchors, best[3] + 1 if best else 0):
                break   # this text, and every one after it, has fewer anchors than the best place already found
            p = _place(lst, min_anchors, window)
            if p and (best is None or p[0] > best[3]):
                best = (o, p[1], p[2], p[0], p[3])
        if best:
            best_of[c] = best
    del hits, index
    code_of = {v: c for c, v in names.items()}
    found = {c: b for c, b in best_of.items() if b[3] >= max(float(min_anchors), share * cand[c][5])}
    unaligned = set()
    if aligned > 0 and found:   # the second step: the passage aligned in that text's English near the place
        pages, keyed = {}, {}
        for c, b in found.items():
            keyed.setdefault(code_of[b[0]], set()).update(range(b[1] - window + 1, b[1] + window))
        for code, want in keyed.items():
            lo, hi = min(want), max(want)
            for page, idx, text, tr, qa, pid in con.execute(
                    "SELECT p.page_no, p.idx, p.text, p.translation, %s, p.id FROM passages p JOIN docs d ON d.id = "
                    "p.doc_id WHERE d.code = ? AND p.page_no BETWEEN ? AND ? AND %s%s ORDER BY p.page_no, p.idx"
                    % (qcol, english, scope), (code, lo, hi)):
                if page in want and english_len(tr, qa, pid, sch, qa_full, text, en_raw):
                    pages.setdefault((code, page), []).append(letters(text))
        for c in sorted(found):
            o, page = found[c][0], found[c][1]
            S = "".join("".join(pages.get((code_of[o], p), ())) for p in range(page - window + 1, page + window))
            u = letters(con.execute("SELECT text FROM passages WHERE rowid = ?", (cand[c][1],)).fetchone()[0])
            if aligned_share(u, S) < aligned:
                unaligned.add(c)
        for c in unaligned:
            del found[c]
        del pages
    short = set()
    if en_factor > 0 and found:   # the third: that English is long enough for all that is mapped to it (the
        load = {}                 # passages its anchors met there, of all the passages whose place it is)
        for c, b in found.items():
            load.setdefault((b[0], b[1], b[2]), []).append(c)
        for key, cs in load.items():
            there = set().union(*[found[c][4] for c in cs])
            if sum(en_len.get((key[0],) + x, 0) for x in there) < en_factor * sum(cand[c][6] for c in cs):
                short.update(cs)
        for c in short:
            del found[c]
    secs = round(time.time() - t0, 2)
    out, full_cache = {}, {}
    for t, doc in enumerate(docs):
        s, e = ranges[t]
        res = {"doc": doc, "mark": MARK, "map": {}, "counts": {}, "candidates": e - s,
               "judged": sum(1 for c in range(s, e) if cand[c][5] >= min_anchors and c not in own
                             and cand[c][1] not in healed), "found": 0, "scholar": 0, "span": 0,
               "healed": sum(1 for c in range(s, e) if cand[c][1] in healed), "lone": 0,
               "unaligned": sum(1 for c in unaligned if s <= c < e), "short": sum(1 for c in short if s <= c < e),
               "span_refused": 0, "span_unaligned": 0, "by_chapter": {}, "english": n_en, "seconds": secs,
               "rules": rules(k, share, min_anchors, window, common, neighbour, near_pages, aligned, qa_full,
                              en_factor, span_gap, span_pages, span_letters, en_raw, span_aligned, exclude.get(doc))}
        if scores:
            res["scores"] = {cand[c][1]: ([best_of[c][3], cand[c][5], code_of[best_of[c][0]], best_of[c][1],
                                           best_of[c][2]] if c in best_of else [0, cand[c][5], None, None, None])
                             + [cand[c][4], cand[c][2]] for c in range(s, e) if cand[c][5] >= min_anchors}
        kept = {}
        for c in range(s, e):
            f = found.get(c)
            if f and any(found.get(j) and found[j][0] == f[0] and abs(found[j][1] - f[1]) <= near_pages
                         for j in range(max(s, c - neighbour), min(e, c + neighbour + 1)) if j != c):
                kept[c] = (code_of[f[0]], f[1], f[2], "found")
            elif f:
                res["lone"] += 1
            elif c in own:
                kept[c] = ("%s:%s" % (SCHOLAR, doc), cand[c][2], cand[c][3], "scholar")
        if span_gap > 0:   # inside a translated span: a short run not found between two found in one text
            fs = [c for c in range(s, e) if c in kept and kept[c][3] == "found"]
            runs = [(i, j) for i, j in zip(fs, fs[1:]) if 0 < j - i - 1 <= span_gap and kept[i][0] == kept[j][0]
                    and -window <= kept[j][1] - kept[i][1] <= span_pages]
            for i, j in runs:
                a, b = kept[i], kept[j]
                run = sum(cand[c][6] for c in range(i, j + 1))
                if not _all_full(con, a[0], (a[1], a[2]), (b[1], b[2]), scope, qcol, sch, qa_full, full_cache,
                                 en_factor * run, span_letters * run, en_raw):
                    res["span_refused"] += 1   # that text has a passage between them without full English, or too
                    continue                   # little English for all that lies between them here
                sm = None
                for c in range(i + 1, j):
                    if c not in kept and cand[c][1] not in healed and c not in short:
                        u = letters(con.execute("SELECT text FROM passages WHERE rowid = ?", (cand[c][1],)).fetchone()[0])
                        tu = sf.aksharas(u)
                        if span_aligned > 0 and len(tu) >= SPAN_MIN:   # present there, not only room for it
                            if sm is None:
                                ts = sf.aksharas("".join(r[2] for r in full_cache[a[0]]
                                                         if min(a[1:3], b[1:3]) <= r[0] <= max(a[1:3], b[1:3]) and r[1]))
                                sm = SequenceMatcher(None, autojunk=False)
                                sm.set_seq2(ts)
                            sm.set_seq1(tu)
                            if sum(m.size for m in sm.get_matching_blocks() if m.size >= MIN_RUN) < span_aligned * len(tu):
                                res["span_unaligned"] += 1
                                continue
                        kept[c] = (a[0], a[1], None, "span")
        for c in range(s, e):
            ch = str(cand[c][4]) if cand[c][4] not in (None, "") else "-"
            bc = res["by_chapter"].setdefault(ch, [0, 0])
            bc[0] += 1
            v = kept.get(c)
            if not v:
                continue
            res["map"][cand[c][1]] = v
            res[v[3]] += 1
            bc[1] += 1
            cn = res["counts"].setdefault(v[0], {"n": 0, "found": 0, "span": 0, "scholar": 0, "pages": [v[1], v[1]],
                                                 "here": [cand[c][2], cand[c][2]], "chapters": [ch, ch]})
            cn["n"] += 1
            cn[v[3]] += 1
            cn["pages"] = [min(cn["pages"][0], v[1]), max(cn["pages"][1], v[1])]
            cn["here"] = [min(cn["here"][0], cand[c][2]), max(cn["here"][1], cand[c][2])]
            cn["chapters"][1] = ch
        res["left_out"] = len(res["map"])
        out[doc] = res
    return out


def _all_full(con, code: str, a: tuple, b: tuple, scope: str, qcol: str, sch: dict, qa_full: float, memo: dict,
              need: float = 0.0, need_letters: float = 0.0, en_raw: float = EN_RAW) -> bool:
    """Has every passage of code between a and b (page, idx; not themselves) a full English, and have a to b (both
    in) need characters of English and need_letters letters of Sanskrit at least? A span is not made over a passage
    there without English or with a partial one, nor over more than that English can hold or that text can have."""
    if b < a:
        a, b = b, a
    if code not in memo:
        memo[code] = [((pg, ix), english_len(tr, qa, pid, sch, qa_full, tx, en_raw), letters(tx)) for pg, ix, tr, qa, pid, tx
                      in con.execute("SELECT p.page_no, p.idx, p.translation, %s, p.id, p.text FROM passages p JOIN docs "
                                     "d ON d.id = p.doc_id WHERE d.code = ?%s ORDER BY p.page_no, p.idx"
                                     % (qcol, scope), (code,))]
    rows = [r for r in memo[code] if a <= r[0] <= b]
    return (all(r[1] for r in rows if a < r[0] < b) and sum(r[1] for r in rows) >= need
            and sum(len(r[2]) for r in rows) >= need_letters)


def text_level(con, doc: str, res: dict, share: float = HOLD_SHARE, left: float = HOLD_LEFT) -> str:
    """Why the text-level rule (GRETIL_FIRST_P0) still holds for doc, or "": its own scan or witness has English on
    `share` of its passages or more, its English passages' letters are `share` of this text's or more (it could hold
    all of it), and more than `left` of this text's passages without English (those cleared by a heal aside) are not
    explained here (found, inside a span, or scholarly): the matching, not the text, is then in doubt."""
    scope, _, _ = _scope(con)

    def tally(code):
        r = con.execute("SELECT COUNT(*), SUM(CASE WHEN TRIM(COALESCE(p.translation,'')) <> '' THEN 1 ELSE 0 END), "
                        "SUM(LENGTH(p.text)), SUM(CASE WHEN TRIM(COALESCE(p.translation,'')) <> '' THEN LENGTH(p.text) "
                        "ELSE 0 END) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ?%s" % scope,
                        (code,)).fetchone()
        return [int(x or 0) for x in r]
    n = max(0, int(res.get("candidates") or 0) - int(res.get("healed") or 0))
    if not n:
        return ""
    unexplained = max(0, n - int(res.get("left_out", res.get("found", 0)) or 0))
    if unexplained <= left * n:
        return ""
    mine = tally(doc)
    for o in partners(con, doc):
        pn, pen, _, plet = tally(o)
        if pn and pen >= share * pn and plet >= share * mine[2]:
            return ("its own %s %s has English on %d of its %d passages, and %d of this text's %d passages without "
                    "English (%.0f%%) are not found in it or elsewhere: the matching, not the text, is in doubt"
                    % ("scan" if "__w_" in doc else "witness", o, pen, pn, unexplained, n, 100.0 * unexplained / n))
    return ""


def find(con, doc: str, **kw) -> dict:
    """find_many for one text."""
    return find_many(con, [doc], **kw)[doc]


# ---------------------------------------------------------------- kept: data/elsewhere/<doc>.json
def db_stamp(db) -> list:
    """The database's stamp: its file's and its -wal file's time and size (0, 0 for one that is not there)."""
    out = []
    for p in (str(db), str(db) + "-wal"):
        try:
            st = os.stat(p)
            out += [round(st.st_mtime, 6), int(st.st_size)]
        except OSError:
            out += [0, 0]
    return out


def cache_file(cache_dir, doc: str) -> Path:
    return Path(cache_dir) / (re.sub(r"[^A-Za-z0-9_.\-]", "_", doc) + ".json")


def _same_db(a, b) -> bool:
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except OSError:
        return False


def _value(v) -> tuple:
    v = list(v) + [None] * (4 - len(v))
    return (v[0], v[1], v[2], v[3] or "found")


def read_kept(cache_dir, doc: str, db, rl: dict):
    """The kept map of doc when it is of this database, these rules, and the database's stamp (its file's and its
    -wal file's time and size) is the same as when it was made; else None."""
    try:
        r = json.loads(cache_file(cache_dir, doc).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(r, dict) or r.get("mark") != MARK or r.get("doc") != doc or r.get("rules") != rl:
        return None
    if not _same_db(r.get("db") or "", db) or r.get("db_stamp") != db_stamp(db):
        return None
    r["map"] = {int(p): _value(v) for p, v in (r.get("map") or {}).items()}
    r["kept"] = True
    return r


def keep(cache_dir, res: dict, db, stamp: list) -> Path:
    p = cache_file(cache_dir, res["doc"])
    p.parent.mkdir(parents=True, exist_ok=True)
    body = dict(res, map={str(k): list(v) for k, v in res["map"].items()}, db=str(Path(db).resolve()),
                db_stamp=stamp)
    body.pop("kept", None)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=True), encoding="utf-8")
    os.replace(tmp, p)
    return p


def for_docs(con, db, docs: list, cache_dir=None, fresh: bool = False, write: bool = True, exclude: dict = None,
             **kw) -> dict:
    """{doc: result}: each from cache_dir/<doc>.json (data/elsewhere) while the database's stamp is the same and the
    rules are (--fresh: found again), the others found in one reading and kept there (unless write is False). A
    result found now has "kept": False and "as_of"; a kept one "kept": True and its "as_of"."""
    cache_dir = Path(cache_dir) if cache_dir else ROOT / "data" / "elsewhere"
    exclude = exclude or {}
    out, todo = {}, []
    for doc in docs:
        rl = rules(exclude=exclude.get(doc), **kw)
        r = None if fresh else read_kept(cache_dir, doc, db, rl)
        if r is not None:
            out[doc] = r
        elif doc not in todo:
            todo.append(doc)
    if todo:
        stamp = db_stamp(db)   # before the reading: a write meanwhile makes the map stale
        got = find_many(con, todo, exclude=exclude, **kw)
        for doc in todo:
            r = got[doc]
            r["as_of"], r["kept"] = _now(), False
            if write:
                try:
                    keep(cache_dir, r, db, stamp)
                except OSError as e:
                    r["not_kept"] = str(e)
            out[doc] = r
    return out


def pages_said(by: dict) -> str:
    """'page a' or 'pages a-b' of {other: [n, first, last]}'s entry."""
    return ("page %s" % by[1]) if by[1] == by[2] else ("pages %s-%s" % (by[1], by[2]))


# ---------------------------------------------------------------- the command
def _span(a, b) -> str:
    return ("%s" % a) if a == b else ("%s-%s" % (a, b))


def _group(ch: str, depth: int) -> str:
    return ch if depth <= 0 or ch == "-" else ".".join(ch.split(".")[:depth])


def missing_counts(con, docs=None) -> list:
    """[(doc, passages without English)] in scope, the most first."""
    scope, _, _ = _scope(con)
    rows = con.execute("SELECT d.code, COUNT(*) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE "
                       "TRIM(COALESCE(p.translation,'')) = ''%s GROUP BY d.code ORDER BY 2 DESC, 1" % scope).fetchall()
    return [(c, int(n)) for c, n in rows if docs is None or c in docs]


def _kind(con, doc: str, other: str) -> str:
    if other.startswith(SCHOLAR + ":"):
        return "its scholarly English"
    return "its own copy" if other in partners(con, doc) else "another work"


def print_one(r: dict, depth, con=None) -> None:
    how = ("kept %s (python scripts\\elsewhere.py --fresh finds it again)" % r.get("as_of") if r.get("kept") else
           "found now in %.1f s, %d passages with full English read" % (float(r.get("seconds") or 0),
                                                                        int(r.get("english") or 0)))
    print("%s: %s: %d passage(s) without English, %d long enough to judge (%d+ anchors); left out: %d (found %d, "
          "inside translated spans %d, scholarly %d; map %s)" % (
              MARK, r["doc"], r["candidates"], r["judged"], r["rules"]["min_anchors"], r.get("left_out", r["found"]),
              r["found"], r.get("span", 0), r.get("scholar", 0), how))
    for o, c in sorted(r["counts"].items(), key=lambda kv: (-kv[1]["n"], kv[0])):
        print("  %6d in %s (%s), its pages %s; here pages %s, chapters %s%s" % (
            c["n"], o, _kind(con, r["doc"], o) if con is not None else "", _span(*c["pages"]), _span(*c["here"]),
            _span(*c["chapters"]), ("; %d of them inside translated spans" % c.get("span", 0)) if c.get("span") else ""))
    for key, say in (("short", "found, but that English is too short for all mapped to it (partial English?)"),
                     ("unaligned", "met by the anchors but not aligned (a quotation?)"),
                     ("span_unaligned", "inside a span but not aligned in that text's English there"),
                     ("lone", "found alone (no neighbour agreed: a formula met by chance?)"),
                     ("healed", "with translation_history (cleared by a heal: heal_lowqa fills them again)")):
        if r.get(key):
            print("  %6d more %s: left to be translated" % (r[key], say))
    if depth is not None:
        groups = {}
        for ch, (n, f) in r["by_chapter"].items():
            g = groups.setdefault(_group(ch, depth), [0, 0])
            g[0] += n
            g[1] += f
        print("  by chapter%s: without English / left out" % ((" (its first %d part(s))" % depth) if depth > 0 else ""))
        for g, (n, f) in groups.items():
            print("    %-14s %6d / %6d" % (g, n, f))


def _head(text: str, n: int = 60) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:n]


def print_list(con, r: dict, limit: int) -> None:
    """--list: each passage left out, this page.idx -> the other text's page.idx, how, the first 60 letters of both,
    the English's length."""
    rows = sorted(r["map"].items(), key=lambda kv: kv[0])
    print("  this page.idx -> there page.idx (how; the kind of text)   here | there | English characters")
    for n, (pid, v) in enumerate(rows):
        if limit and n >= limit:
            print("  ... and %d more (--limit 0: all)" % (len(rows) - limit))
            break
        me = con.execute("SELECT page_no, idx, text FROM passages WHERE rowid = ?", (pid,)).fetchone() or (0, 0, "")
        other, page, idx, how = _value(v)
        if how == "scholar":
            there, en = me[2], (con.execute("SELECT LENGTH(translation) FROM %s WHERE passage_id = ? ORDER BY version "
                                            "DESC LIMIT 1" % SCHOLAR, (pid,)).fetchone() or (0,))[0]
            where = "itself"
        elif how == "span":
            there, en, where = "", 0, "%s p%s (inside a translated span)" % (other, page)
        else:
            t = con.execute("SELECT p.text, LENGTH(p.translation) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE "
                            "d.code = ? AND p.page_no = ? AND p.idx = ?", (other, page, idx)).fetchone() or ("", 0)
            there, en, where = t[0], t[1], "%s %s.%s" % (other, page, idx)
        print("  %s.%s -> %s (%s; %s)\n      here:  %s\n      there: %s | English %s" % (
            me[0], me[1], where, how, _kind(con, r["doc"], other), _head(me[2]), _head(there) or "-", en or 0))


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="TRANSLATED_ELSEWHERE_2026_12_11: a text's passages without English that "
                                             "are in English already elsewhere on the desk (free, read-only)")
    ap.add_argument("--doc", action="append", default=[], help="a text (more than one: --doc A --doc B)")
    ap.add_argument("--witnesses", action="store_true", help="every e-text witness (__w_) with passages without English")
    ap.add_argument("--largest", type=int, default=0, metavar="N", help="the N texts with most passages without English")
    ap.add_argument("--chapters", type=int, nargs="?", const=0, default=None, metavar="DEPTH",
                    help="and chapter by chapter (DEPTH: the chapter's first parts; 0, the default: the whole chapter)")
    ap.add_argument("--list", action="store_true", help="with one --doc: each passage left out, where, both texts' "
                                                        "first letters, the English's length")
    ap.add_argument("--limit", type=int, default=50, help="with --list: at most this many (0: all)")
    ap.add_argument("--include-from", action="append", default=[], metavar="DOC",
                    help="this text's English does not count (another work's verses are translated here again)")
    ap.add_argument("--db", default="", help="the database (data\\context.db), opened read-only")
    ap.add_argument("--immutable", action="store_true", help="the database is a backup: open it immutable; keep no map")
    ap.add_argument("--root", default=str(ROOT), help="the repository (data\\elsewhere is there)")
    ap.add_argument("--cache-dir", default="", help="where the maps are kept (data\\elsewhere)")
    ap.add_argument("--fresh", action="store_true", help="find them again, though a kept map is as new as the database")
    ap.add_argument("--no-write", action="store_true", help="keep no map")
    ap.add_argument("--k", type=int, default=K, help="aksharas an anchor (%d)" % K)
    ap.add_argument("--share", type=float, default=SHARE, help="share of a passage's anchors (%.2f)" % SHARE)
    ap.add_argument("--min-anchors", type=int, default=MIN_ANCHORS, help="anchors at least (%d)" % MIN_ANCHORS)
    ap.add_argument("--window", type=int, default=WINDOW, help="pages of the other text running (%d)" % WINDOW)
    ap.add_argument("--common", type=int, default=COMMON, help="an anchor in more of the text's passages: a formula "
                                                              "(%d)" % COMMON)
    ap.add_argument("--neighbour", type=int, default=NEIGHBOUR, help="passages on either side (%d)" % NEIGHBOUR)
    ap.add_argument("--near-pages", type=int, default=NEAR_PAGES, help="pages from a neighbour's place (%d)" % NEAR_PAGES)
    ap.add_argument("--aligned", type=float, default=ALIGNED, help="the second step: share of the passage's aksharas "
                                                                  "aligned there (%.2f; 0: no second step)" % ALIGNED)
    ap.add_argument("--qa-full", type=float, default=QA_FULL, help="an English is full from this translation_qa "
                                                                  "(%.2f)" % QA_FULL)
    ap.add_argument("--en-factor", type=float, default=EN_FACTOR, help="its characters, times the letters mapped to it "
                                                                      "(%.2f; 0: no check)" % EN_FACTOR)
    ap.add_argument("--span-gap", type=int, default=SPAN_GAP, help="passages not found between two found: inside a "
                                                                  "translated span (%d; 0: no spans)" % SPAN_GAP)
    ap.add_argument("--span-pages", type=int, default=SPAN_PAGES, help="the two found within this many pages there "
                                                                      "(%d)" % SPAN_PAGES)
    ap.add_argument("--span-letters", type=float, default=SPAN_LETTERS, help="that text's letters from the one found to "
                    "the other, times the run's (%.2f)" % SPAN_LETTERS)
    ap.add_argument("--en-raw", type=float, default=EN_RAW, help="a full English: its characters, times its own "
                    "Sanskrit's (%.2f)" % EN_RAW)
    ap.add_argument("--span-aligned", type=float, default=SPAN_ALIGNED, help="a span passage's aksharas aligned in that "
                    "text over the span (%.2f; 0: no check)" % SPAN_ALIGNED)
    ap.add_argument("--among", default="", help="calibration: only these texts' English (A,B); keeps no map")
    ap.add_argument("--every-passage", action="store_true", help="calibration: the passages with English are "
                                                                 "candidates too; keeps no map")
    a = ap.parse_args(argv)
    if not (a.doc or a.witnesses or a.largest):
        ap.error("--doc <code>, --witnesses or --largest N")
    if a.list and (len(a.doc) != 1 or a.witnesses or a.largest):
        ap.error("--list with one --doc")
    if a.k < 2 or not 0.0 < a.share <= 1.0 or a.min_anchors < 1 or a.window < 1 or a.common < 1 or a.neighbour < 0 \
            or a.near_pages < 0 or not 0.0 <= a.aligned <= 1.0 or a.en_factor < 0 or a.span_gap < 0 or a.span_pages < 0:
        ap.error("--k 2+, --share in (0, 1], --min-anchors, --window and --common 1+, --neighbour, --near-pages, "
                 "--en-factor, --span-gap and --span-pages 0+, --aligned in [0, 1]")
    root = Path(a.root).resolve()
    db = str(Path(a.db or root / "data" / "context.db").resolve())
    if not Path(db).exists():
        print("REFUSE: %s not found" % db)
        print("VERDICT: no database")
        print("NEXT: python scripts\\elsewhere.py --doc <code> --db <the database>")
        return 1
    con = sqlite3.connect(Path(db).as_uri() + ("?mode=ro&immutable=1" if a.immutable else "?mode=ro"), uri=True,
                          timeout=30)
    kw = dict(k=a.k, share=a.share, min_anchors=a.min_anchors, window=a.window, common=a.common,
              neighbour=a.neighbour, near_pages=a.near_pages, aligned=a.aligned, qa_full=a.qa_full,
              en_factor=a.en_factor, span_gap=a.span_gap, span_pages=a.span_pages, span_letters=a.span_letters,
              en_raw=a.en_raw, span_aligned=a.span_aligned)
    try:
        docs = []
        for d in a.doc:
            if not con.execute("SELECT 1 FROM docs WHERE code = ?", (d,)).fetchone():
                print("REFUSE: %s is not in the database" % d)
                print("VERDICT: nothing was found")
                print("NEXT: python scripts\\elsewhere.py --largest 10")
                return 1
            docs.append(d)
        if a.witnesses or a.largest:
            many = missing_counts(con)
            if a.witnesses:
                docs += [c for c, _ in many if "__w_" in c and c not in docs]
            if a.largest:
                docs += [c for c, _ in many[:a.largest] if c not in docs]
        if not docs:
            print("VERDICT: no text with passages without English")
            print("NEXT: ")
            return 0
        ex = {d: list(a.include_from) for d in docs} if a.include_from else None
        calibrate = bool(a.among or a.every_passage)
        write = not (a.immutable or a.no_write or calibrate)
        if calibrate:   # not the desk's map: found now, kept nowhere
            res = find_many(con, docs, exclude=ex, among=[x for x in a.among.split(",") if x] or None,
                            every_passage=a.every_passage, **kw)
        else:
            res = for_docs(con, db, docs, cache_dir=a.cache_dir or root / "data" / "elsewhere", fresh=a.fresh,
                           write=write, exclude=ex, **kw)
        if len(docs) == 1:
            print_one(res[docs[0]], a.chapters, con)
            if a.list:
                print_list(con, res[docs[0]], a.limit)
        else:
            for d in docs:
                r = res[d]
                print("  %-56s without English %6d  judged %6d  left out %6d%s" % (
                    d, r["candidates"], r["judged"], r.get("left_out", r["found"]),
                    ("  (" + ", ".join("%s %d%s, its pages %s" % (o, c["n"], (" [%d in spans]" % c["span"]) if
                                                                c.get("span") else "", _span(*c["pages"]))
                                       for o, c in sorted(r["counts"].items(), key=lambda kv: -kv[1]["n"])) + ")")
                    if r["counts"] else ""))
            if a.chapters is not None:
                for d in docs:
                    if res[d]["found"]:
                        print_one(res[d], a.chapters, con)
    finally:
        con.close()
    tot = sum(res[d].get("left_out", res[d]["found"]) for d in docs)
    cands = sum(res[d]["candidates"] for d in docs)
    others = sorted({o for d in docs for o in res[d]["counts"]})
    fresh = [float(res[d].get("seconds") or 0) for d in docs if not res[d].get("kept")]
    print("VERDICT: %d of %d passage(s) without English in %d text(s) are left out, in English already elsewhere on "
          "the desk (%d source(s)); witness_batch.py and translate_passages.py leave them out by default%s" % (
              tot, cands, len(docs), len(others), (" (found in %.1f s)" % max(fresh)) if fresh else ""))
    if len(docs) == 1:
        print("NEXT: python scripts\\elsewhere.py --doc %s --list   (each one, and where)" % docs[0]
              if not a.list else ("NEXT: python scripts\\witness_batch.py --doc %s   (the plan without them; free)"
                                  % docs[0] if "__w_" in docs[0] else
                                  "NEXT: python scripts\\translate_passages.py --doc %s   (leaves them out)" % docs[0]))
    else:
        print("NEXT: python scripts\\elsewhere.py --doc <code> --list   (one text: each one, and where)")
    print("ALSO: --include-elsewhere (witness_batch.py, translate_passages.py; or SA_INCLUDE_ELSEWHERE=1) translates "
          "them as well; --include-from <text> lets one source's back in%s" % (
              "" if write else "; no map was kept (%s)" % ("a backup" if a.immutable else
                                                            "calibration" if (a.among or a.every_passage)
                                                            else "--no-write")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
