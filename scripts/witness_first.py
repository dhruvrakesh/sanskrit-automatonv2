#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
witness_first.py  (2026-12-11)  WITNESS_FIRST_2026_12_11

The e-text first (docs/GRETIL_FIRST_2026-12-11.md, Phase 1): for each scan and its e-text witness (<doc>__w_<site>,
etext_witness.py), does the witness say what the scan says, as far as a translation would notice? Free and read-only:
no model is called, the database is opened read-only (--immutable for a backup) and nothing in it is written.

  paired     the witness's passages (noise and front matter left out; its own labels, references and the variants
             it notes in brackets set aside) are found in the scan's readings by source_fidelity.py's matcher: 7-letter
             anchors unique in the witness, then aligned akshara by akshara after its folding (spaces and sandhi
             spacing, dandas, numbers, accents, avagraha and nukta dropped; a nasal before a consonant, a final m and
             the candrabindu read as the anusvara; a final consonant and the next word's vowel written as one, across a
             line's end too). A passage found far from its neighbours is not paired (a formula met by chance).
  coverage   the share of the scan's passages in the database (noise and front matter left out) at least half of
             whose letters lie inside a paired witness passage; the same of its pages, and of its letters. The scan's
             commentary, notes and translation are not in the witness and count against it.
  readings   the scan's first reading is vision's (data/raw_vision) where vision read the page, else Tesseract's
             (data/raw); the second, Tesseract's, where vision is the first. Neither: the database's passages.
  classed    word by word (the witness's words), each pair is
               same      every word as the witness has it
               spelling  a word differs only by these folds, each named: a consonant doubled after r or in a cluster
                         (dharmma, sattva), an unaspirated stop before its aspirate (ddh, cch), b and v, n and its
                         retroflex, the old na glyph both OCRs read as ra, a long or short i, u or r-vowel inside the word
                         (not in its last akshara, where the ending is), and sandhi at a word's edge (a final visarga,
                         -o for -ah, a voiced final stop, a stop or s before the next word's consonant, a nasal)
               matters   any other difference: a word missing, a word added (two aksharas or more between two of the
                         witness's words), one akshara or more otherwise; counted only where the two readings agree with
                         each other against the witness (a single small mark, an anusvara, a vowel sign, a repha, is
                         marked: both OCRs may miss it alike)
               unsure    the first reading differs so and the second does not agree with it (the scan's own OCR error,
                         not the edition), or there is no second reading (--one-reading matters counts it as matters)
             What the scan has where its pages meet (a running head, a page number, the footnotes) is not counted.
  unreadable when fewer than half the scan's pages are readable as vision or Tesseract read them (etext_witness's
             test), its coverage is unknown and both rules say "the scan is unreadable: the witness is the text" (key
             unsure: nothing is adopted until it is confirmed).
  verdict    the owner's rule of 11 Dec (--min-coverage, --max-matters): "adopt the witness" when it has at least 90% of
             the scan and fewer than 5% of the paired passages matter even if every unsure pair did; "scan stays the
             base; witness is its check" when it has less, or 5% or more matter; otherwise "unsure: read N pages by
             vision", the pages where the unsure pairs cluster (at most 10, those vision has not read first).
             --unsure-rule sided: where the second reading has the witness's word, the print most likely has it too,
             and the pair is not a difference.
  two rules  every row carries two verdicts, each with its key, verdict and why: rule_owner (whole passages, under 5%,
             the flags given) and rule_words (proposed: an estimated 3% or less of the witness's words matter,
             est = m + u * r: m the words both readings read alike against the witness, u the words unsure, r the
             share of the flagged words read twice where the second reading agreed with the first (confirmed) rather
             than with the witness (refuted), single small marks left out of r and counted unsure; sided; the same
             coverage; scan when m alone is over 3%; unsure only with fewer than 30 decided pairs, no flagged word read
             twice, or no second reading on more than half the pairs).
             --matters-by passages (the default: your rule decides), words (the rule by words decides) or two_words
             (the share of passages where two words or more matter decides); --max-matters applies to it.

  python scripts\\witness_first.py                          every witness (data\\witnesses.jsonl)
  python scripts\\witness_first.py --doc nirukta             one text (its scan or its witness), its row put in
  python scripts\\witness_first.py --doc nirukta --show 20   and the differences, for a person to confirm the line
  python scripts\\witness_first.py --db D:\\backups\\context_20261211.db --immutable --out-dir C:\\tmp\\wf
  python scripts\\witness_first.py --confirm nirukta              confirm the measured verdict (adopt or scan)
  python scripts\\witness_first.py --confirm nirukta --as scan    confirm another (an unsure one needs --as)
  python scripts\\witness_first.py --unconfirm nirukta            undo it

The confirmations (data\\witness_confirmed.jsonl, one line each, the latest line of a scan wins) are what the Phase 0
guards and the translator read: effective(root) -> {scan: "adopt" | "scan"}, a reader to copy. Nothing is adopted
until a line is confirmed; each row of data\\witness_decisions.json carries its "confirmed" key (or null).

Writes data\\witness_decisions.json (with its "as_of") and exports\\witness_first.md, or both into --out-dir; the desk
shows them on /witness-first. The last lines are VERDICT:, NEXT: and ALSO:, as repair_text.py's, for the dashboard.
"""
from __future__ import annotations
import argparse, bisect, datetime, json, os, re, sqlite3, sys, unicodedata
from difflib import SequenceMatcher
from pathlib import Path

MARK = "WITNESS_FIRST_2026_12_11"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import source_fidelity as sf   # noqa: E402  (norm, aksharas, stream, measure: the matcher and its folding)
import etext_witness as ew     # noqa: E402  (readable: a page the scan can read, as the witness's measure counts it)

# ---------------------------------------------------------------- the rule and its thresholds (each a flag)
MIN_COVERAGE = 0.90        # the owner's rule (11 Dec): the witness has at least 90% of the scan's passages ...
MAX_MATTERS = 0.05         # ... and fewer than 5% of the paired passages differ in a way that changes the translation
MAX_WORDS = 0.03           # the rule by words (proposed, 11 Dec): an estimated 3% or less of the witness's words
                           # matter: est = m + u * r, m the words both readings read alike against the witness, u the
                           # words unsure, r = confirmed / (confirmed + refuted) over the flagged words read twice: how
                           # often a word the first reading flags is the print's own reading (not a single small mark)
UNREADABLE = 0.5           # fewer readable pages than this share of the scan's: its coverage is unknown
MATTERS_BY = "passages"    # what --max-matters measures: passages (the rule as stated), words, or two_words (the
                           # passages where two words or more matter); words makes the rule by words the verdict
COVERAGE_BY = "passages"   # or "pages", or "letters" (--coverage-by)
ONE_READING = "unsure"     # a difference that only one reading of the scan saw (--one-reading matters)
UNSURE_RULE = "owner"      # owner: readings that disagree make the pair unsure; sided: see above (--unsure-rule)
MARKS_ARE = "matters"      # a difference of one small mark both readings miss alike (an anusvara, a vowel sign, a
                           # repha): matters, as the rule counts it, or unsure (--marks unsure): OCRs miss them alike
MIN_PAIRS = 30             # fewer paired passages than this: too few to decide (--min-pairs)
COVERED = 0.5              # a scan passage (or page) is the witness's when half its letters lie in a paired passage
MIN_PAGE_LETTERS = 60      # a page with fewer folded letters is not counted by pages (etext_witness.readable's 60)
NEIGHBOUR = 3              # a paired passage has another of the 3 witness passages on either side ...
NEAR_PAGES = 2             # ... found within 2 pages of it; else it is a formula met by chance and not paired
SECOND_NEAR = 1            # the second reading's place for a passage is within a page of the first's, or it is none
SPELL_SHARE = 0.25         # agree(): the second reading within one akshara in four of the first
ADDED_MIN = 2              # the scan has two aksharas or more between two of the witness's words: a word added
LABEL_SHARE = 0.2          # a word after the last danda of a fifth of the witness's passages is its label (yajn)
PADA_SHARE = 0.6           # a danda after six words in ten or more: the witness is a padapatha
MAX_VISION_PAGES = 10      # an unsure verdict names at most this many pages
VISION_PAGE_USD = 0.00387  # Gemini Flash, a page: the metered rate of the 22 Oct pre-flight (ocr_benchmark.py)
EXAMPLES = 8               # the differences kept on each row (matters and unsure), for the desk page and --show

SAME, SPELLING, MATTERS, UNSURE = "same", "spelling", "matters", "unsure"
CLASSES = (SAME, SPELLING, MATTERS, UNSURE)
ADOPT = "adopt the witness"
SCAN_BASE = "scan stays the base; witness is its check"
UNSURE_V = "unsure: read %d pages by vision"
NOTHING = "nothing to compare: its scan is not in the database"
UNREADABLE_V = "the scan is unreadable: the witness is the text"
UNSURE_WHY = ("one_reading", "readings_disagree", "second_sides_with_witness", "small_mark")

# what the docs say of a witness's edition (read on 11 Dec); a witness's own measure (data\witnesses.jsonl) is added
EDITION_NOTES = {
    "gandharva_veda_natya_shastra": "another edition (ASKS, 11 Nov: GRETIL's Natyasastra is another edition; "
                                    "letter by letter 89.7% alike)",
    "sama_veda_sama_veda": "another recension (ASKS, 15 Nov: F1 0.47 page by page)",
    "smriti_17gautama_smriti": "another edition (DEBT, 22 Oct: GRETIL's Gautama is another edition)",
}
FOLD_CH = re.compile(r"(?i)satapatha|shatpath")   # GRETIL's Satapatha lost every ch (source_fidelity.py --fold-ch)

# the spelling folds, each named (both sides, after source_fidelity's folding): only these make a difference "spelling"
ASPIRATE = dict(zip("\u0915\u0917\u091a\u091c\u091f\u0921\u0924\u0926\u092a\u092c",
                    "\u0916\u0918\u091b\u091d\u0920\u0922\u0925\u0927\u092b\u092d"))
GEMINATE = re.compile("([\u0915-\u0939])\u094d([\u0915-\u0939])")
FOLDS = ((re.compile("\u0930\u094d([\u0915-\u0939])\u094d\\1"), "\u0930\u094d\\1"),   # rmm, rtt: doubled after r
         (re.compile("([\u0915-\u0939])\u094d\\1(?=\u094d[\u0915-\u0939])"), "\\1"),         # ttv, ddhy: doubled in a cluster
         (GEMINATE, lambda m: m.group(2) if ASPIRATE.get(m.group(1)) == m.group(2) else m.group(0)),   # ddh, cch: dh, ch
         (re.compile("\u092c"), "\u0935"),                                                # b and v
         (re.compile("\u0930\u093e?(?=[\u091f\u0920\u0921\u0922\u092f])"), "\u0902"),   # the old na glyph, read ra by
                                                                                         # both OCRs: punya, puraya
         (re.compile("\u0923"), "\u0928"),                                                # n and its retroflex (natva)
         (re.compile("([\u0917\u091c\u0921\u0926])\u094d(?=[\u0915-\u0939])"),
          lambda m: {"\u0917": "\u0915", "\u091c": "\u091a", "\u0921": "\u091f", "\u0926": "\u0924"}[m.group(1)] + "\u094d"),
                                                                                         # a stop voiced by sandhi
         (re.compile("[\u0915\u091f\u0924\u092a]\u094d(?=[\u0928\u092e])"), "\u0902"),          # tat na: tanna
         (re.compile("\u0924\u094d(?=[\u091a\u091b])"), "\u091a\u094d"),                         # tat ca: tacca
         (re.compile("[\u0936\u0937\u0938]\u094d(?=[\u091a\u091b\u091f\u0920\u0924\u0925])"), "\u0903"),  # -as t-: -ah t-
         (re.compile("\u0902\u0903"), "\u0902"),                                          # -ams c-: -am c-
         (re.compile("\u0903(?=[\u0915-\u0939])"), "\u0930\u094d"),                              # -ih b-: -ir b-
         (re.compile("\u0939\u094d(?![\u092e\u0928\u0923\u0935\u092f\u0930\u0932])"), "\u0903"))   # an e-text's h: the visarga
END_FOLDS = ((re.compile("\u0903$"), ""),                                                 # a final visarga (sandhi)
             (re.compile("\u094b$"), ""),                                                 # -o for -ah (sandhi)
             (re.compile("\u0926\u094d$"), "\u0924\u094d"), (re.compile("\u0917\u094d$"), "\u0915\u094d"),
             (re.compile("\u0921\u094d$"), "\u091f\u094d"))                               # a voiced final stop

MARKS = re.compile("[\u0901-\u0903\u093e-\u094c\u0962\u0963]|\u0930\u094d|\u094d\u0930")   # what OCRs miss alike

W_BRACKET = re.compile(r"\([^()]{0,200}\)|\[[^\[\]]{0,200}\]")   # a reference, a siglum, a noted variant
W_TAG = re.compile("[0-9\u0966-\u096f_A-Za-z\u00c0-\u024f\u1e00-\u1eff]")   # a label: yams-78v_38, 0801a, 1.41a:
DANDA = re.compile("([\u0964\u0965|])")
DANDAS = ("\u0964", "\u0965", "|")
WORD_SPLIT = re.compile("[\\s\u0964\u0965|/,;:.!?\"'`\u2018\u2019\u201c\u201d()\\[\\]{}*=+\\-]+")


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


FLAT = re.compile("[\r\n\u0964\u0965|/]")
C_JOIN = re.compile("\u094d[ \t]+(?=[\u0915-\u0939])")                    # tan me: tanme, so the nasal folds
V_JOIN = re.compile("([\u0915-\u0939])([\u093e\u093f\u0940\u0941\u0942\u0947\u094b]?)[ \t]+([\u0905-\u0914])")
M_VOWEL = re.compile("\u0902[ \t]+(?=[\u0905-\u0914])")                   # palam ekam typed palam. ekam
I_SIGN, U_SIGN = ("\u093f", "\u0940"), ("\u0941", "\u0942")


def _vowel_sandhi(m) -> str:
    """Two words, the first ending in a vowel and the next beginning with one, written as one (ucca avaca:
    uccavaca; iti api: ityapi); None of the rule: as they were."""
    c, sign, v = m.group(1), m.group(2), m.group(3)
    a_like = sign in ("", "\u093e")
    if a_like and v in "\u0905\u0906":
        out = "\u093e"
    elif a_like and v in "\u0907\u0908":
        out = "\u0947"
    elif a_like and v in "\u0909\u090a":
        out = "\u094b"
    elif a_like and v in "\u090f\u0910":
        out = "\u0948"
    elif a_like and v in "\u0913\u0914":
        out = "\u094c"
    elif a_like and v == "\u090b":
        out = "\u0930\u094d"                    # maha rsi: maharsi
    elif sign in I_SIGN and v in "\u0907\u0908":
        out = "\u0940"
    elif sign in I_SIGN and v in sf.SIGN:
        out = "\u094d\u092f" + sf.SIGN[v]
    elif sign in U_SIGN and v in "\u0909\u090a":
        out = "\u0942"
    elif sign in U_SIGN and v in sf.SIGN:
        out = "\u094d\u0935" + sf.SIGN[v]
    elif sign in ("\u0947", "\u094b") and v == "\u0905":
        out = sign
    else:
        return m.group(0)
    return c + out


def flat(t: str) -> str:
    """A text as one line, the sandhi spacing folded on both sides alike: lines and dandas are spaces; a final
    consonant and the next word's first consonant are written as one (so a nasal before it is the anusvara, as
    source_fidelity folds it within a word); two words that meet in vowels are joined as sandhi joins them. A final
    consonant and the next word's vowel are joined by sf.JOIN itself."""
    t = C_JOIN.sub("\u094d", FLAT.sub(" ", t or ""))
    t = M_VOWEL.sub("\u092e\u094d ", t)
    return V_JOIN.sub(_vowel_sandhi, t)


# ---------------------------------------------------------------- words

LONG_SHORT = str.maketrans({"\u0940": "\u093f", "\u0942": "\u0941", "\u0944": "\u0943", "\u0908": "\u0907",
                            "\u090a": "\u0909", "\u0960": "\u090b"})   # i, u, r-vowel: long as short


def fold(s: str) -> str:
    """A word as these folds make it (the same on both sides): what differs after them differs (spelling no more)."""
    for rx, to in FOLDS:
        s = rx.sub(to, s)
    aks = sf.aksharas(s)
    if len(aks) > 1:   # a long or short i, u or r-vowel inside the word; the last akshara, the ending, as it is
        s = "".join(aks[:-1]).translate(LONG_SHORT) + aks[-1]
    for rx, to in END_FOLDS:
        s = rx.sub(to, s)
    return s


def lev(a, b) -> int:
    """The edit distance of two sequences (aksharas)."""
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def classify_word(w: str, r: str):
    """(class, why) of the reading r of the witness's word w (folded letters)."""
    if w == r:
        return SAME, ""
    if not r:
        return MATTERS, "missing"
    fw, fr = fold(w), fold(r)
    if fw == fr:
        return SPELLING, "spelling"
    aw, ar = sf.aksharas(fw), sf.aksharas(fr)
    if lev(aw, ar) <= 1 and MARKS.sub("", fw) == MARKS.sub("", fr):
        return MATTERS, "mark"          # one akshara, a small mark apart (an anusvara, a vowel sign, a repha)
    return MATTERS, "different"


def agree(t: str, p: str, w: str) -> bool:
    """The second reading t agrees with the first p against the witness w: nearer p than w, and at most one akshara
    in four (one in a short word) from p."""
    at, ap, aw = (sf.aksharas(fold(x)) for x in (t, p, w))
    d = lev(at, ap)
    return d < lev(at, aw) and d <= max(1, int(SPELL_SHARE * len(ap)))


# ---------------------------------------------------------------- the witness

def strip_apparatus(text: str) -> list:
    """The witness's words, without what it adds to the text: a reference, a siglum or a variant in brackets, a label
    glued to numbers or written in Latin letters; the dandas apart."""
    t = unicodedata.normalize("NFC", text or "")
    for _ in range(4):
        t2 = W_BRACKET.sub(" ", t)
        if t2 == t:
            break
        t = t2
    return [x for x in DANDA.sub(r" \1 ", t).split() if not W_TAG.search(x)]


def end_labels(texts) -> set:
    """The witness's own label: a word after a passage's last danda that ends a fifth of its passages or more."""
    ends, n = {}, 0
    for t in texts:
        toks = strip_apparatus(t)
        if not toks:
            continue
        n += 1
        if len(toks) >= 2 and toks[-1] not in DANDAS and toks[-2] in DANDAS and len(toks[-1]) <= 12:
            ends[toks[-1]] = ends.get(toks[-1], 0) + 1
    return {w for w, c in ends.items() if n and c >= LABEL_SHARE * n}


def is_padapatha(texts) -> bool:
    words = dandas = 0
    for t in texts:
        for x in strip_apparatus(t):
            if x == "\u0964":
                dandas += 1
            elif x not in DANDAS:
                words += 1
    return words >= 50 and dandas >= PADA_SHARE * words


def witness_words(text: str, labels=(), fold_ch: bool = False):
    """(u, spans): the passage's folded letters, made as the scan's pages are (flat, then source_fidelity.norm), and
    the [a0, a1) of each of its words' aksharas in sf.aksharas(u), the words as the e-text spaces them (an akshara
    that sandhi makes of two words is the first word's)."""
    toks = strip_apparatus(text)
    while toks and (toks[-1] in labels or toks[-1] in DANDAS and len(toks) > 1 and toks[-2] in labels):
        toks.pop()
    toks = [x for x in toks if x not in DANDAS]
    u = sf.norm(flat(" ".join(toks)), fold_ch)
    parts = [sf.norm(x, fold_ch) for x in toks]
    u0 = "".join(parts)
    bounds, pos = [], 0
    for x in parts:
        bounds.append(pos)
        pos += len(x)
    to0 = [0] * len(u)                       # each letter of u, where it is in the words folded one by one
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, u, u0, autojunk=False).get_opcodes():
        for d in range(i2 - i1):
            to0[i1 + d] = j1 + d if tag == "equal" else j1
    spans, pos, last = [], 0, None
    for j, ak in enumerate(sf.aksharas(u)):
        k = bisect.bisect_right(bounds, to0[pos] if pos < len(to0) else 0) - 1
        if k != last:
            spans.append([j, j + 1])
            last = k
        else:
            spans[-1][1] = j + 1
        pos += len(ak)
    return u, [tuple(x) for x in spans]


# ---------------------------------------------------------------- the readers (read-only)

def connect(a):
    return sqlite3.connect(sf._uri(a.db, a.immutable), uri=True, timeout=10)


def doc_rows(con, code: str) -> list:
    """[(page_no, idx, verse_ref, text)] of a text's passages, noise and front matter left out."""
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        scope = " AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if "text_type" in cols else ""
        ref = "p.verse_ref" if "verse_ref" in cols else "NULL"
        return con.execute("SELECT p.page_no, p.idx, %s, p.text FROM passages p JOIN docs d ON d.id=p.doc_id "
                           "WHERE d.code=?%s ORDER BY p.page_no, p.idx" % (ref, scope), (code,)).fetchall()
    except sqlite3.Error:
        return []


def jsonl_witness(root: Path, code: str) -> list:
    """The witness's passages from its page files (data/raw_witness/<code>/), when it is not in the database."""
    return [(int(r.get("page_no") or 0), i, r.get("verse_ref"), r.get("text") or "")
            for i, r in enumerate(sf.witness_records(root, code))
            if (r.get("text_type") or "mula") not in ("noise", "frontmatter")]


def page_texts(folder: Path, doc: str, vision: bool = False) -> dict:
    """{page: text} of <folder>/<doc>_NNNN.jsonl; for vision, a page read by the Tesseract fallback or blank is left
    out (it is not a second reading)."""
    out = {}
    if not folder.is_dir():
        return out
    rx = re.compile("^" + re.escape(doc) + r"_(\d{3,5})\.jsonl$")
    for p in folder.glob("%s_[0-9]*.jsonl" % doc):
        m = rx.match(p.name)
        if not m:
            continue
        parts = []
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            eng = str(r.get("engine") or "").lower()
            if vision and ("fallback" in eng or eng == "blank" or eng.startswith("tesseract")):
                continue
            parts.append(r.get("text") or "")
        t = "\n".join(x for x in parts if x)
        if t.strip():
            out[int(m.group(1))] = t
    return out


def witness_pairs(root: Path) -> list:
    """[{doc, witness, site, opinion, measured_at}] of data/witnesses.jsonl, in its order, each once."""
    by = {}
    try:
        lines = (root / "data" / "witnesses.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            r = None
        if not r or not r.get("witness") or not r.get("doc"):
            continue
        e = by.setdefault(r["witness"], {"doc": r["doc"], "witness": r["witness"],
                                         "site": r.get("site") or r["witness"].split("__w_", 1)[-1],
                                         "opinion": "", "measured_at": ""})
        if r.get("opinion"):
            e["opinion"], e["measured_at"] = r["opinion"], str(r.get("at") or "")
    return list(by.values())


def register(root: Path) -> dict:
    """{doc: its last status} of data/source_verdicts.jsonl."""
    out = {}
    try:
        lines = (root / "data" / "source_verdicts.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            r = None
        if r and r.get("doc"):
            out[r["doc"]] = str(r.get("status") or "")
    return out


# ---------------------------------------------------------------- finding and aligning (source_fidelity's matcher)

def keep_neighbours(res: list, page_of) -> list:
    """The places of the passages that have a neighbour found near them; a lone find is a formula met by chance."""
    out = list(res)
    for i, r in enumerate(res):
        if not r:
            continue
        pg = page_of(r["page"])
        if not any(res[j] and abs(page_of(res[j]["page"]) - pg) <= NEAR_PAGES
                   for j in range(max(0, i - NEIGHBOUR), min(len(res), i + NEIGHBOUR + 1)) if j != i):
            out[i] = None
    return out


def locate(units: list, entries: list, fold_ch: bool, page_of=lambda k: k):
    """The witness's passages found in a reading ([(key, text)]): {S, starts, res}; res[i] is source_fidelity's
    place of unit i (its page the entry's key), or None."""
    entries = [(k, flat(t)) for k, t in entries]
    if not entries or not units:
        return None
    res = sf.measure(units, entries, fold_ch)
    S, starts = sf.stream(entries, fold_ch)
    return {"S": S, "starts": [s for s, _ in starts], "keys": [k for _, k in starts],
            "res": keep_neighbours(res, page_of)}


VOWEL_SIGNS = set(sf.SIGN.values()) - {""}


def edge_join(w: str, r: str, first: bool) -> bool:
    """The scan's akshara r at the passage's edge is the witness's w joined to the letter of the passage before or
    after it: a final consonant and the next passage's first vowel written as one (sf.JOIN, across a line's end), or a
    final consonant run into the next passage's first (vakca, as source_fidelity.align reads it)."""
    if first:
        if w in sf.SIGN and len(r) >= 1 and "\u0915" <= r[0] <= "\u0939":
            tail = r[1:]
            while tail[:2] and tail[0] == "\u094d" and len(tail) > 1 and "\u0915" <= tail[1] <= "\u0939":
                tail = tail[2:]
            return tail == sf.SIGN[w] or (sf.SIGN[w] == "" and tail == "")
        return len(r) > len(w) and r.endswith(w) and r[:-len(w)].endswith("\u094d")
    if w.endswith("\u094d") and r.startswith(w[:-1]):
        rest = r[len(w) - 1:]
        return rest == "" or rest in VOWEL_SIGNS or rest.startswith("\u094d")
    return False


def words_read(tu: list, spans: list, loc: dict, r: dict):
    """(words, added): what the reading has at each of the witness's words (aksharas), and what it has between two
    of them (a word added: ADDED_MIN aksharas or more); what it has where its pages meet is not counted."""
    S, at, end = loc["S"], r["at"], r["end"]
    tw = sf.aksharas(S[at:end])
    offs, pos = [], at
    for x in tw:
        offs.append(pos)
        pos += len(x)
    cuts = [p for p in loc["starts"][bisect.bisect_right(loc["starts"], at):bisect.bisect_left(loc["starts"], end)]]
    cut_ix = sorted({bisect.bisect_left(offs, c) for c in cuts})

    def furniture(j1, j2):
        k = bisect.bisect_left(cut_ix, j1)
        return k < len(cut_ix) and cut_ix[k] <= j2

    L = len(tu)
    rd, ins = [None] * L, {}
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, tu, tw, autojunk=False).get_opcodes():
        if tag == "equal":
            for d in range(i2 - i1):
                rd[i1 + d] = [tw[j1 + d]]
        elif tag == "delete":
            for i in range(i1, i2):
                rd[i] = []
        elif tag == "insert":
            if 0 < i1 < L and not furniture(j1, j2):
                ins.setdefault(i1, []).extend(tw[j1:j2])
        else:
            if j2 - j1 > i2 - i1 and furniture(j1, j2):
                for i in range(i1, i2):
                    rd[i] = [tu[i]]
                continue
            n, m = i2 - i1, j2 - j1
            for d in range(n):
                rd[i1 + d] = tw[j1 + (d * m) // n:j1 + ((d + 1) * m) // n]
    if L and tw:   # the passage's first or last letter joined to its neighbour's in the scan (sandhi): the same
        if rd[0] and rd[0][0] != tu[0] and edge_join(tu[0], rd[0][0], first=True):
            rd[0] = [tu[0]] + rd[0][1:]
        elif rd[0] == []:   # source_fidelity leaves the joined akshara out of the span: the one before it
            prev = sf.aksharas(S[max(0, at - 12):at])[-1:]
            if prev and edge_join(tu[0], prev[0], first=True):
                rd[0] = [tu[0]]
        if rd[-1] and rd[-1][-1] != tu[-1] and edge_join(tu[-1], rd[-1][-1], first=False):
            rd[-1] = rd[-1][:-1] + [tu[-1]]
        elif rd[-1] == []:
            nxt = sf.aksharas(S[end:end + 12])[:1]
            if nxt and edge_join(tu[-1], nxt[0], first=False):
                rd[-1] = [tu[-1]]
    words = []
    for a0, a1 in spans:
        got = []
        for i in range(a0, a1):
            if i > a0 and i in ins:
                got.extend(ins[i])
            got.extend(tu[i:i + 1] if rd[i] is None else rd[i])
        words.append(got)
    added = {}
    for k in range(1, len(spans)):
        x = ins.get(spans[k][0])
        if x:
            if len(x) >= ADDED_MIN:
                added[k] = x
            else:
                words[k - 1] = words[k - 1] + x
    return words, added


def word_classes(tu: list, spans: list, R) -> list:
    """[(class, why, witness word, reading)] of each word; two neighbours that differ only as sandhi joins them
    (kasman nigama: kasmat nigama) are spelling, though each alone differs."""
    out = []
    for k, (a0, a1) in enumerate(spans):
        w, r = "".join(tu[a0:a1]), "".join(R[0][k])
        out.append(list(classify_word(w, r)) + [w, r])
    for k in range(len(out) - 1):
        if MATTERS in (out[k][0], out[k + 1][0]) and out[k][3] + out[k + 1][3] and \
                fold(out[k][2] + out[k + 1][2]) == fold(out[k][3] + out[k + 1][3]):
            for x in (out[k], out[k + 1]):
                if x[0] == MATTERS:
                    x[0], x[1] = SPELLING, "sandhi"
    return out


def pair_class(tu: list, spans: list, P, T, one_reading: str = ONE_READING):
    """(the owner's class, the sided class, why unsure, events) of one pair; P and T are words_read() of the first
    and the second reading (T None when there is none)."""
    spell, confirmed, refuted, open_ = False, [], [], []
    pc = word_classes(tu, spans, P)
    tc = word_classes(tu, spans, T) if T is not None else None
    for k in range(len(spans)):
        c, why, w, p = pc[k]
        if c == SPELLING:
            spell = True
        if c != MATTERS:
            continue
        ev = {"witness": w, "first": p, "why": why}
        if T is None:
            open_.append(ev)
            continue
        t = tc[k][3]
        ev["second"] = t
        if tc[k][0] != MATTERS:
            refuted.append(ev)
        elif agree(t, p, w):
            confirmed.append(ev)
        else:
            open_.append(ev)
    for k, x in sorted(P[1].items()):
        p = "".join(x)
        ev = {"witness": "", "first": p, "why": "added", "before": "".join(tu[spans[k][0]:spans[k][1]])}
        if T is None:
            open_.append(ev)
            continue
        t = "".join(T[1].get(k) or [])
        ev["second"] = t
        if not t:
            refuted.append(ev)
        elif agree(t, p, ""):
            confirmed.append(ev)
        else:
            open_.append(ev)
    for state, evs in (("confirmed", confirmed), ("open", open_), ("refuted", refuted)):
        for ev in evs:
            ev["state"] = state          # confirmed: both readings against the witness; open: unsure; refuted: the
    events = confirmed + open_ + refuted  # second reading has the witness's word
    base = SPELLING if spell else SAME
    if confirmed:
        return MATTERS, MATTERS, "", events
    if open_:
        if T is None and one_reading == MATTERS:
            for ev in open_:
                ev["state"] = "confirmed"
            return MATTERS, MATTERS, "", events
        return UNSURE, UNSURE, ("one_reading" if T is None else "readings_disagree"), events
    if refuted:
        return UNSURE, base, "second_sides_with_witness", events
    return base, base, "", events


# ---------------------------------------------------------------- one text

def _share(x, n):
    return round(float(x) / n, 4) if n else None


def reading_cover(readings: list, texts: dict) -> dict:
    """The coverage of the scan's pages in the reading that was paired: each page as its first reading has it
    (vision where vision read it, else Tesseract, else the database), readable as etext_witness counts it, and the
    share of its letters inside a paired witness passage."""
    locs = dict(readings)
    order = [n for n in ("vision", "tesseract", "database") if n in locs]
    pages = sorted(set().union(*(set(texts.get(n) or {}) for n in order))) if order else []
    cov = {}
    for n in order:
        loc = locs[n]
        c = bytearray(len(loc["S"]))
        for r in loc["res"]:
            if r and r["end"] > r["at"]:
                c[r["at"]:r["end"]] = b"\x01" * (r["end"] - r["at"])
        cov[n] = c
    readable, got, n_pg, uncovered = set(), 0, 0, []
    for p in pages:
        name = next(n for n in order if p in (texts.get(n) or {}))
        if not ew.readable(texts[name][p])[0]:
            continue
        readable.add(p)
        loc = locs[name]
        try:
            k = loc["keys"].index(p)
        except ValueError:
            continue
        s0 = loc["starts"][k]
        e0 = loc["starts"][k + 1] if k + 1 < len(loc["starts"]) else len(loc["S"])
        if e0 - s0 < MIN_PAGE_LETTERS:
            continue
        n_pg += 1
        if cov[name][s0:e0].count(1) >= COVERED * (e0 - s0):
            got += 1
        else:
            uncovered.append(p)
    return {"pages": _share(got, n_pg), "of_pages": n_pg, "readable_pages": len(readable), "scan_pages": len(pages),
            "readable_set": readable, "uncovered_pages": uncovered,
            "unreadable": bool(pages) and len(readable) < UNREADABLE * len(pages)}


def coverage_of(units: list, scan_rows: list, fold_ch: bool, readable_in=None) -> dict:
    """The share of the scan's passages (and letters) in the database that lie in paired witness passages, on the
    pages readable in the paired reading (readable_in; else as the database's text reads)."""
    entries = [(k, r[3] or "") for k, r in enumerate(scan_rows)]
    loc = locate(units, entries, fold_ch, page_of=lambda k: int(scan_rows[k][0] or 0))
    out = {"passages": None, "pages": None, "letters": None, "of_passages": 0, "of_pages": 0, "uncovered_pages": []}
    if not loc:
        return out
    S, starts = loc["S"], loc["starts"]
    cov = bytearray(len(S))
    for r in loc["res"]:
        if r and r["end"] > r["at"]:
            cov[r["at"]:r["end"]] = b"\x01" * (r["end"] - r["at"])
    texts = {}
    for r in scan_rows:
        texts.setdefault(int(r[0] or 0), []).append(r[3] or "")
    known, good = readable_in or (set(), set())          # the pages the paired reading has, and those it reads
    readable = {p for p, v in texts.items()
                if ((p in good) if p in known else ew.readable("\n".join(v))[0])}   # as etext_witness.measure counts
    n_p = got_p = n_l = got_l = 0
    pages = {}
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(S)
        n, c = e - s, cov[s:e].count(1)
        pg = int(scan_rows[k][0] or 0)
        if pg not in readable:
            continue
        v = pages.setdefault(pg, [0, 0])
        v[0] += n
        v[1] += c
        n_l += n
        got_l += c
        if n >= sf.MIN_LETTERS:
            n_p += 1
            got_p += c >= COVERED * n
    real = {p: v for p, v in pages.items() if v[0] >= MIN_PAGE_LETTERS}
    got_pg = [p for p, v in real.items() if v[1] >= COVERED * v[0]]
    out.update(passages=_share(got_p, n_p), pages=_share(len(got_pg), len(real)),
               letters=_share(got_l, n_l), of_passages=n_p, of_pages=len(real),
               readable_pages=len(readable), scan_pages=len(texts),
               uncovered_pages=sorted(set(real) - set(got_pg)))
    return out


def measure_pair(a, con, pair: dict, status: dict) -> dict:
    """The row of one scan and its witness."""
    root = Path(a.root)
    doc, wit = pair["doc"], pair["witness"]
    row = {"doc": doc, "witness": wit, "site": pair.get("site") or "", "status": status.get(wit, ""),
           "scan_status": status.get(doc, ""), "as_of": _now(), "mark": MARK}
    scan_rows = doc_rows(con, doc)
    if not scan_rows:
        row.update(verdict=NOTHING, key="none", why="the scan (%s) has no passages in the database: the witness can only "
                   "be a text of its own" % doc, paired=0, edition_note="", confirm="", vision_pages=[],
                   counts={c: 0 for c in CLASSES}, shares={c: None for c in CLASSES}, coverage={}, examples=[])
        return row
    wrows = doc_rows(con, wit) or jsonl_witness(root, wit)
    fold_ch = a.fold_ch or bool(FOLD_CH.search(wit))
    texts = [r[3] or "" for r in wrows]
    labels = end_labels(texts)
    pada = is_padapatha(texts)
    units, spans, refs = [], [], []
    for pg, idx, ref, t in wrows:
        u, sp = witness_words(t, labels, fold_ch)
        if len(u) >= sf.MIN_LETTERS:
            units.append(u)
            spans.append(sp)
            refs.append(ref or "p%s.%s" % (pg, idx))
    vis = page_texts(root / "data" / "raw_vision", doc, vision=True)
    tes = page_texts(root / "data" / "raw", doc)
    readings, dbp = [], {}
    for pg, _i, _r, t in scan_rows:
        dbp.setdefault(int(pg or 0), []).append(t or "")
    dbp = {p: "\n".join(v) for p, v in dbp.items()}
    if vis:
        readings.append(("vision", locate(units, sorted(vis.items()), fold_ch)))
    if tes:
        readings.append(("tesseract", locate(units, sorted(tes.items()), fold_ch)))
    if not readings:
        readings.append(("database", locate(units, sorted(dbp.items()), fold_ch)))
    readings = [(n, l) for n, l in readings if l]
    loc_t = dict(readings).get("tesseract")
    counts = {c: 0 for c in CLASSES}       # passages, by the flags given (the owner's rule by default)
    other = {c: 0 for c in CLASSES}        # passages, by the other unsure rule (for comparison)
    wcls = {c: 0 for c in CLASSES}         # passages, by the rule by words' flags (sided, a single mark unsure)
    why_u = {w: 0 for w in UNSURE_WHY}
    why_m = {"missing": 0, "added": 0, "different": 0, "mark": 0}
    mark_only = two_plus = 0
    upages, upages_w, examples, firsts = {}, {}, {MATTERS: [], UNSURE: []}, {}
    paired = two = 0
    words = {"compared": 0, MATTERS: 0, UNSURE: 0}   # the witness's words, by the flags given
    words_w = {MATTERS: 0, UNSURE: 0}                # the witness's words, by the rule by words
    r_conf = r_ref = u_two = u_one = 0               # the flagged words read twice: confirmed, refuted; unsure words
    for i, tu_s in enumerate(units):
        first = next(((n, l, l["res"][i]) for n, l in readings if l["res"][i]), None)
        if not first:
            continue
        n1, l1, r1 = first
        tu = sf.aksharas(tu_s)
        P = words_read(tu, spans[i], l1, r1)
        T = None
        if n1 == "vision" and loc_t and loc_t["res"][i] and abs(loc_t["res"][i]["page"] - r1["page"]) <= SECOND_NEAR:
            T = words_read(tu, spans[i], loc_t, loc_t["res"][i])
            two += 1
        co, cs, why, events = pair_class(tu, spans[i], P, T, a.one_reading)
        conf = [e for e in events if e["state"] == "confirmed"]
        real = [e for e in conf if e["why"] != "mark"]
        marks = len(conf) - len(real)
        opn = sum(1 for e in events if e["state"] == "open")
        ref = sum(1 for e in events if e["state"] == "refuted")
        only_marks = co == MATTERS and not real
        mark_only += only_marks
        c, c2 = (cs, co) if a.unsure_rule == "sided" else (co, cs)
        if only_marks and a.marks == UNSURE:
            c = c2 = UNSURE
            why_u["small_mark"] += 1
        cw = UNSURE if only_marks else cs
        paired += 1
        firsts[n1] = firsts.get(n1, 0) + 1
        counts[c] += 1
        other[c2] += 1
        wcls[cw] += 1
        if co == UNSURE:
            why_u[why] += 1                  # the owner's unsure pairs, by their reason
        words["compared"] += len(spans[i])
        n_matter = len(real) + (marks if a.marks == MATTERS else 0)
        words[MATTERS] += n_matter
        words[UNSURE] += opn + (ref if a.unsure_rule == "owner" else 0) + (marks if a.marks == UNSURE else 0)
        words_w[MATTERS] += len(real)
        words_w[UNSURE] += opn + marks
        if T is not None:                    # r: how often the second reading agrees with the first against the
            r_conf += len(real)              # witness, over the words the first flags (not a single small mark)
            r_ref += sum(1 for e in events if e["state"] == "refuted" and e["why"] != "mark")
            u_two += opn + marks
        else:
            u_one += opn + marks
        if c == MATTERS and n_matter >= 2:
            two_plus += 1                    # two words or more differ that matter: not one slip
        if c == UNSURE:
            upages[r1["page"]] = upages.get(r1["page"], 0) + 1
        if opn + marks:
            upages_w[r1["page"]] = upages_w.get(r1["page"], 0) + opn + marks
        if c == MATTERS:
            for ev in conf:
                why_m[ev["why"]] = why_m.get(ev["why"], 0) + 1
        if c in (MATTERS, UNSURE) and len(examples[c]) < max(EXAMPLES, a.show or 0):
            examples[c].append({"ref": refs[i], "page": r1["page"], "class": c, "why": why or events[0]["why"],
                                "reading": n1, "events": events[:3]})
    set_apart = sum(1 for i in range(len(units)) if not any(l["res"][i] for _n, l in readings))
    rc = reading_cover(readings, {"vision": vis, "tesseract": tes, "database": dbp})
    known = set(vis) | set(tes) if (vis or tes) else set(dbp)
    cov = coverage_of(units, scan_rows, fold_ch, (known, rc.pop("readable_set")))
    cov.update(rc)
    if cov["unreadable"]:                    # its coverage is unknown
        cov.update(passages=None, pages=None, letters=None)
    shares = {c: _share(v, paired) for c, v in counts.items()}
    row.update(fold_ch=fold_ch, padapatha=pada, labels=sorted(labels),
               readings={"vision_pages": len(vis), "tesseract_pages": len(tes), "scan_passages": len(scan_rows),
                         "first": firsts,
                         "pages_without_vision": len({int(r[0] or 0) for r in scan_rows} - set(vis))},
               witness_passages=len(wrows), units=len(units), paired=paired, two_readings=two,
               not_found=set_apart, coverage=cov, counts=counts, shares=shares, unsure_why=why_u, matters_why=why_m,
               matters_mark_only=mark_only, matters_two_words=two_plus,
               words={"compared": words["compared"], "matters": _share(words[MATTERS], words["compared"]),
                      "unsure": _share(words[UNSURE], words["compared"])},
               other_rule={"rule": "owner" if a.unsure_rule == "sided" else "sided", "counts": other,
                           "shares": {c: _share(v, paired) for c, v in other.items()}},
               examples=examples[MATTERS] + examples[UNSURE])
    row["edition_note"] = edition_note(pair, pada, fold_ch)
    few, unc = paired < a.min_pairs, cov.get("uncovered_pages") or []
    pages_o, pages_w = pick_pages(upages, vis, unc, few), pick_pages(upages_w, vis, unc, few)
    mx_o = a.max_matters if a.matters_by == "passages" else MAX_MATTERS
    mx_w = a.max_matters if a.matters_by == "words" else MAX_WORDS
    row["rule_owner"] = dict(judge(row, shares[MATTERS], shares[UNSURE], a, "passages", mx_o, pages_o),
                             by="passages", max=mx_o, matters=shares[MATTERS], unsure=shares[UNSURE],
                             flags={"unsure_rule": a.unsure_rule, "marks": a.marks, "one_reading": a.one_reading},
                             vision_pages=pages_o)
    mw, uw = _share(words_w[MATTERS], words["compared"]), _share(words_w[UNSURE], words["compared"])
    decided = max(0, words["compared"] - words_w[UNSURE])
    rw = _share(r_conf, r_conf + r_ref)
    if mw is None or uw is None:
        est = None
    elif rw is None:
        est = mw if not uw else None         # nothing read twice to estimate from: only when nothing is unsure
    else:
        est = round(mw + uw * rw, 4)         # m + u_two * r + u_one * r
    row["rule_words"] = dict(judge_words(row, mw, uw, rw, est, paired - wcls[UNSURE], paired - two, a, mx_w, pages_w,
                                         (r_conf, r_ref)),
                             by="words", max=mx_w, matters=mw, unsure=uw, r=rw, est=est, words=words["compared"],
                             r_confirmed=r_conf, r_refuted=r_ref, unsure_two=u_two, unsure_one=u_one,
                             decided_words=decided, decided_pairs=paired - wcls[UNSURE], one_reading_pairs=paired - two,
                             flags={"unsure_rule": "sided", "marks": "unsure", "one_reading": a.one_reading},
                             passages={c: _share(v, paired) for c, v in wcls.items()}, vision_pages=pages_w)
    primary = row["rule_owner"]
    if a.matters_by == "words":
        primary = row["rule_words"]
    elif a.matters_by == "two_words":
        m2 = _share(two_plus, paired)
        row["rule_two_words"] = dict(judge(row, m2, shares[UNSURE], a, "two_words", a.max_matters, pages_o),
                                     by="two_words", max=a.max_matters, matters=m2, unsure=shares[UNSURE],
                                     vision_pages=pages_o)
        primary = row["rule_two_words"]
    for rr in (row["rule_owner"], row["rule_words"], row.get("rule_two_words")):
        if rr and rr["key"] != "unsure":
            rr["vision_pages"] = []          # pages to read only where the verdict waits for them
    row.update(matters_by=a.matters_by, key=primary["key"], verdict=primary["verdict"], why=primary["why"],
               vision_pages=primary["vision_pages"])
    o = row["other_rule"]["shares"]
    row["other_rule"].update({k: v for k, v in judge(row, o[MATTERS], o[UNSURE], a, "passages", mx_o, pages_o).items()
                              if k in ("verdict", "key")})
    row["confirm"] = "python scripts\\witness_first.py --doc %s --show 20" % doc
    if row["key"] == "unsure":
        todo = [p["page"] for p in row["vision_pages"] if not p["has_vision"]]
        pdfs = {p: page_pdf(root, doc, p) for p in todo}
        have = [p for p in todo if pdfs[p]]
        row["vision_usd"] = round(VISION_PAGE_USD * len(have), 3)
        row["vision_no_pdf"] = [p for p in todo if not pdfs[p]]
        row["vision_command"] = ("; ".join(
            "python scripts\\ocr_vision.py --pdf \"%s\" --out \"data\\raw_vision\\%s_%04d.jsonl\" --doc %s --yes"
            % (pdfs[p], doc, p, doc) for p in have) + "; python scripts\\witness_first.py --doc %s" % doc) if have else ""
    return row


def page_pdf(root: Path, doc: str, page: int):
    """The page's PDF as the first OCR read it (its src_pdf, or its source text's page), if it is in inbox\\ (or
    inbox\\_unsplit\\): its path as the commands write it, or None."""
    names = []
    try:
        with open(root / "data" / "raw" / ("%s_%04d.jsonl" % (doc, page)), encoding="utf-8", errors="replace") as f:
            r = json.loads(next((x for x in f if x.strip()), "{}"))
        if r.get("src_pdf"):
            names.append(str(r["src_pdf"]).replace("\\", "/").rsplit("/", 1)[-1])
        m = r.get("meta") or {}
        if m.get("src_doc") and m.get("src_page"):
            names.append("%s_%04d.pdf" % (m["src_doc"], int(m["src_page"])))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    names.append("%s_%04d.pdf" % (doc, page))
    for n in names:
        for sub in ("", "_unsplit"):
            if (root / "inbox" / sub / n).is_file():
                return "inbox\\" + (sub + "\\" if sub else "") + n
    return None


def edition_note(pair: dict, pada: bool, fold_ch: bool) -> str:
    notes = []
    if pada:
        notes.append("the witness is GRETIL's padapatha (every word apart, its sandhi undone) and the scan prints the "
                     "samhita: their words differ where the meaning does not")
    op = pair.get("opinion") or ""
    if "recension" in op or "in part" in op:
        notes.append("etext_witness.py (%s): %s" % ((pair.get("measured_at") or "")[:10], op))
    if pair["doc"] in EDITION_NOTES:
        notes.append(EDITION_NOTES[pair["doc"]])
    if fold_ch:
        notes.append("GRETIL's Satapatha lost every ch: cha read as ca on both sides (source_fidelity.py --fold-ch)")
    return "; ".join(notes)


def pick_pages(upages: dict, vis: dict, uncovered: list, few: bool) -> list:
    """The pages to read by vision: where the unsure pairs cluster, those vision has not read first; with too few
    pairs and none unsure, the scan's pages the witness does not find, spread evenly."""
    if upages:
        top = sorted(upages, key=lambda p: (p in vis, -upages[p], p))[:MAX_VISION_PAGES]
        return [{"page": p, "unsure": upages[p], "has_vision": p in vis} for p in sorted(top)]
    if few and uncovered:
        step = max(1, len(uncovered) // MAX_VISION_PAGES)
        return [{"page": p, "unsure": 0, "has_vision": p in vis} for p in uncovered[::step][:MAX_VISION_PAGES]]
    return []


def judge(row: dict, m, u, a, unit: str = "passages", mx=None, pages=None, inclusive: bool = False) -> dict:
    """The rule: {verdict, key, why} from the share that matters (m) and the share unsure (u), of passages, words or
    passages with two words or more; under mx (or mx or less, inclusive). An unreadable scan first, then the coverage,
    then too few pairs."""
    pages = (row.get("vision_pages") or []) if pages is None else pages
    out = unreadable(row) or _judge(row, m or 0.0, u or 0.0, a, unit, a.max_matters if mx is None else mx, pages,
                                    inclusive)
    nv = (row.get("readings") or {}).get("pages_without_vision") or 0
    if out["key"] == "unsure" and out["verdict"] != UNREADABLE_V and nv > MAX_VISION_PAGES:
        out["why"] += ("; %d of its pages have no vision reading: vision of all of them (about $%.2f) would give "
                       "every pair two readings" % (nv, nv * VISION_PAGE_USD))
    return out


def unreadable(row: dict):
    """The verdict of a scan whose pages mostly cannot be read (its coverage unknown), or None."""
    cv = row.get("coverage") or {}
    if not cv.get("unreadable"):
        return None
    return {"verdict": UNREADABLE_V, "key": "unsure",
            "why": "the scan reads only %d of its %d pages (as vision or Tesseract read them), so how much of it the "
                   "witness has is unknown; %d of the witness's passages are found in what it does read. Nothing is "
                   "adopted until you confirm it" % (cv.get("readable_pages") or 0, cv.get("scan_pages") or 0,
                                                       row.get("paired") or 0)}


def judge_words(row: dict, m, u, r, est, decided_pairs: int, one_reading: int, a, mx: float, pages: list,
                counts=(0, 0)) -> dict:
    """The rule by words (proposed): {verdict, key, why}. The unsure words are assumed to be the print's own reading
    as often as the flagged words read twice were (r): est = m + u * r. An unreadable scan first, then the coverage;
    unsure only when too few pairs are decided, nothing flagged was read twice, or most pairs have one reading; then
    scan when m alone is over mx, adopt when est is mx or less, else scan."""
    cv, rd = row.get("coverage") or {}, row.get("readings") or {}
    cov, n = cv.get(a.coverage_by), row.get("paired") or 0
    pc = lambda x: "%.0f%%" % (100 * x) if x is not None else "-"
    p1 = lambda x: "%.1f%%" % (100 * x) if x is not None else "-"
    what = {"passages": "passages", "pages": "pages", "letters": "letters"}[a.coverage_by]
    doc = row.get("doc") or ""
    read = "; read python scripts\\witness_first.py --doc %s --show 20 before you confirm" % doc
    nv = rd.get("pages_without_vision") or 0
    rc, rr = counts
    said_r = ("r = %s: of the %d words the first reading flags and the second reading also read, the second agreed "
              "with the first against the witness %d times and had the witness's word %d times" % (
                  p1(r), rc + rr, rc, rr))
    bad = unreadable(row)
    if bad:
        return bad
    if cov is None or cov < a.min_coverage:
        return {"verdict": SCAN_BASE, "key": "scan",
                "why": "the witness has %s of the scan's %s (the rule asks %s)" % (pc(cov), what, pc(a.min_coverage))}
    if one_reading > 0.5 * n:
        return {"verdict": UNSURE_V % len(pages), "key": "unsure",
                "why": "%d of the %d paired passages have one reading only (no vision): what differs cannot be told from "
                       "the OCR's own slips; vision of its %d pages without it, about $%.2f, gives every pair two readings"
                       % (one_reading, n, nv, nv * VISION_PAGE_USD)}
    if decided_pairs < a.min_pairs or est is None:
        return {"verdict": UNSURE_V % len(pages), "key": "unsure",
                "why": "only %d paired passages are decided (%d wanted), or no flagged word was read twice: too few to "
                       "estimate" % (decided_pairs, a.min_pairs)}
    if m > mx:
        return {"verdict": SCAN_BASE, "key": "scan",
                "why": "%s of the witness's words differ where both readings agree, in a way that changes the "
                       "translation (the rule asks %s or less); %s" % (p1(m), pc(mx), said_r)}
    said = ("it has %s of the scan's %s; %s of the witness's words matter where both readings agree and %s are unsure; "
            "the unsure words are taken to be the print's reading as often as the flagged words read twice were (%s), "
            "so about %s are estimated to matter" % (pc(cov), what, p1(m), p1(u), said_r, p1(est)))
    if est <= mx:
        return {"verdict": ADOPT, "key": "adopt", "why": said + ": %s or less%s" % (pc(mx), read)}
    return {"verdict": SCAN_BASE, "key": "scan", "why": said + ": over %s" % pc(mx)}


UNIT_SAID = {"passages": ("of the paired passages", "differ"),
             "words": ("of the witness's words", "differ"),
             "two_words": ("of the paired passages", "have two words or more that differ")}


def _judge(row: dict, m: float, u: float, a, unit: str, mx: float, pages: list, inclusive: bool) -> dict:
    n = row.get("paired") or 0
    cov = (row.get("coverage") or {}).get(a.coverage_by)
    pc = lambda x: "%.0f%%" % (100 * x) if x is not None else "-"
    p1 = lambda x: "%.1f%%" % (100 * x)
    what = {"passages": "passages", "pages": "pages", "letters": "letters"}[a.coverage_by]
    noun, verb = UNIT_SAID[unit]
    ask = ("%s or less" if inclusive else "under %s") % pc(mx)
    too_many = m > mx if inclusive else m >= mx
    fits = m + u <= mx if inclusive else m + u < mx
    if cov is None or cov < a.min_coverage:
        return {"verdict": SCAN_BASE, "key": "scan",
                "why": "the witness has %s of the scan's %s (the rule asks %s)" % (pc(cov), what, pc(a.min_coverage))}
    if n < a.min_pairs:
        return {"verdict": UNSURE_V % len(pages), "key": "unsure",
                "why": "only %d passages of the witness are found in the scan (%d wanted): too few to decide" % (n, a.min_pairs)}
    if too_many:
        return {"verdict": SCAN_BASE, "key": "scan",
                "why": "%s %s %s in a way that changes the translation (the rule asks %s)" % (p1(m), noun, verb, ask)}
    if fits:
        return {"verdict": ADOPT, "key": "adopt",
                "why": "it has %s of the scan's %s; %s %s matter and %s are unsure: %s even if every unsure one did"
                       % (pc(cov), what, p1(m), noun, p1(u), ask)}
    return {"verdict": UNSURE_V % len(pages), "key": "unsure",
            "why": "it has %s of the scan's %s; %s %s matter and %s are unsure: together not within the rule's %s, so the "
                   "unsure decide" % (pc(cov), what, p1(m), noun, p1(u), pc(mx))}


# ---------------------------------------------------------------- the confirmations

CONFIRMED_NAME = "witness_confirmed.jsonl"
DOC_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]{0,199}")   # a text's code, whole (no newline, no leading -)
KEYS = ("adopt", "scan")


def effective(root, path=None) -> dict:
    """WITNESS_FIRST_2026_12_11: {scan: "adopt" | "scan"}, the owner's confirmed decisions (data/witness_confirmed.jsonl;
    the latest line of a scan wins; an undone one, key null, is left out). Self-contained: copy it into another script
    (repair_auto.py, translate_passages.py, text_path.py) rather than import this module."""
    p = Path(path) if path else Path(root) / "data" / "witness_confirmed.jsonl"
    last = {}
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in lines:
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            r = None
        if isinstance(r, dict) and r.get("doc"):
            last[r["doc"]] = r.get("key")
    return {d: k for d, k in last.items() if k in ("adopt", "scan")}


def confirmed_path(a) -> Path:
    return (Path(a.out_dir) if a.out_dir else Path(a.root) / "data") / CONFIRMED_NAME


def latest_confirmations(path: Path) -> dict:
    """{scan: its latest confirmation record} (an undone one too, key None)."""
    out = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            r = None
        if isinstance(r, dict) and r.get("doc"):
            out[r["doc"]] = r
    return out


def merge_confirmed(res: dict, path: Path) -> dict:
    """Each row's "confirmed" key (or None), when and against which measured key it was confirmed."""
    last = latest_confirmations(path)
    for r in res.get("texts") or []:
        c = last.get(r.get("doc")) or {}
        k = c.get("key") if c.get("key") in KEYS else None
        r["confirmed"] = k
        r["confirmed_at"] = c.get("at") if k else None
        r["confirmed_measured_key"] = c.get("measured_key") if k else None
    return res


def confirm(a) -> int:
    """--confirm / --unconfirm: one line appended to data/witness_confirmed.jsonl; the decisions file and its table
    show it. The measured row must exist (measure first)."""
    target = a.confirm or a.unconfirm
    if not DOC_RX.fullmatch(target):
        print("FAIL: --confirm <code> (letters, digits, _ and -, not beginning with -)")
        return 2
    jp, mp = outputs(a)
    try:
        res = json.loads(jp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        res = None
    row = next((r for r in (res or {}).get("texts") or [] if target in (r.get("doc"), r.get("witness"))), None)
    if not row:
        print("REFUSE: %s has no measured line in %s: measure it first" % (target, jp))
        print("VERDICT: nothing confirmed")
        print("NEXT: python scripts\\witness_first.py --doc %s" % target)
        return 1
    mk = row.get("key")
    cp = confirmed_path(a)
    if a.unconfirm:
        if (latest_confirmations(cp).get(row["doc"]) or {}).get("key") not in KEYS:
            print("VERDICT: %s: nothing confirmed to undo (nothing written)" % row["doc"])
            print("NEXT: open /witness-first on the desk (http://127.0.0.1:5057/witness-first)")
            return 0
        key = None
    else:
        key = a.as_ or mk
        if key not in KEYS:
            print("REFUSE: the measure says %r for %s: confirm it with --as adopt or --as scan" % (mk, row["doc"]))
            print("VERDICT: nothing confirmed")
            print("NEXT: python scripts\\witness_first.py --confirm %s --as scan" % row["doc"])
            return 1
    rec = {"doc": row["doc"], "witness": row.get("witness"), "key": key, "measured_key": mk,
           "measured_owner_key": (row.get("rule_owner") or {}).get("key"),
           "measured_words_key": (row.get("rule_words") or {}).get("key"), "as_of": row.get("as_of"),
           "at": _now(), "by": "owner", "mark": MARK}
    cp.parent.mkdir(parents=True, exist_ok=True)
    with open(cp, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=True) + "\n")
    merge_confirmed(res, cp)
    _write(jp, json.dumps(res, ensure_ascii=False, indent=1))
    _write(mp, md_of(res))
    if key is None:
        print("VERDICT: %s: its confirmation undone (the line stays in %s; the latest wins)" % (row["doc"], cp))
    else:
        print("VERDICT: %s: confirmed %s%s" % (row["doc"], "adopt the witness" if key == "adopt" else
                                              "the scan stays the base", "" if key == mk else
                                              " (the measure said %s)" % (mk or "-")))
    print("NEXT: open /witness-first on the desk (http://127.0.0.1:5057/witness-first)")
    return 0


# ---------------------------------------------------------------- what is written and said

def _pct(x, d=0) -> str:
    return "-" if x is None else ("%." + str(d) + "f%%") % (100.0 * x)


def line_of(r: dict) -> str:
    if r.get("key") == "none":
        return "  %-44s %s" % (r["doc"][:44], r["verdict"])
    sh, cv = r.get("shares") or {}, r.get("coverage") or {}
    return ("  %-44s paired %5d | has %s of passages, %s of pages | same %s spelling %s matters %s unsure %s | %s"
            % (r["doc"][:44], r.get("paired") or 0, _pct(cv.get("passages")), _pct(cv.get("pages")),
               _pct(sh.get(SAME), 1), _pct(sh.get(SPELLING), 1), _pct(sh.get(MATTERS), 1), _pct(sh.get(UNSURE), 1),
               r["verdict"]))


def pages_text(r: dict) -> str:
    return ", ".join("%d%s" % (p["page"], "*" if p.get("has_vision") else "") for p in r.get("vision_pages") or [])


def md_of(res: dict) -> str:
    rule = res.get("rule") or {}
    rows = res.get("texts") or []
    by = rule.get("coverage_by", COVERAGE_BY)
    mo = rule.get("max_matters") if rule.get("matters_by", "passages") == "passages" else MAX_MATTERS
    L = ["# The e-text first: which witness to adopt (%s)" % MARK, "",
         "As of %s, read from `%s`. Free and read-only: no model was called and nothing in the database was written. "
         "Nothing is adopted until you confirm a line." % (str(res.get("as_of", "")).replace("T", " "), res.get("db", "")),
         "",
         "The rule (yours, 11 Dec): adopt the witness for a text when it has at least %s of the scan's %s and fewer "
         "than %s of the passages both have differ in a way that changes the translation. A difference counts only "
         "where vision and Tesseract read the scan alike and both against the witness; where they disagree, or only "
         "one reading exists, the pair is unsure, and a text is adopted only if it stays under %s even if every unsure "
         "pair mattered. By words (proposed): the same coverage, and an estimated %s or less of the witness's words "
         "matter: those both readings read alike against the witness, plus the unsure words at the rate the decided "
         "words differ (r: matter / decided); a word is unsure where neither reading has the witness's word, or where "
         "it differs by one small mark (an anusvara, a vowel sign, a repha) that both OCRs may miss alike. Read "
         "--show 20 for a text before you confirm it."
         % (_pct(rule.get("min_coverage")), by, _pct(mo), _pct(mo), _pct(rule.get("max_words", MAX_WORDS))), "",
         "| Text | Witness | Paired | The witness has | Passages: same | spelling only | matter | unsure "
         "| Words: matter | unsure | estimated | Your rule (whole passages) | By words (proposed) | Confirmed |",
         "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|"]
    for r in rows:
        sh, cv = r.get("shares") or {}, r.get("coverage") or {}
        ro, rw = r.get("rule_owner") or {}, r.get("rule_words") or {}
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["doc"], r.get("site") or r["witness"], r.get("paired") or 0, _pct(cv.get(by)),
            _pct(sh.get(SAME), 1), _pct(sh.get(SPELLING), 1), _pct(sh.get(MATTERS), 1), _pct(sh.get(UNSURE), 1),
            _pct(rw.get("matters"), 1), _pct(rw.get("unsure"), 1),
            ("%s (r %s)" % (_pct(rw.get("est"), 1), _pct(rw.get("r"), 1))) if rw.get("est") is not None else "-",
            ro.get("verdict") or r["verdict"],
            rw.get("verdict") or r["verdict"],
            ("%s (%s)" % (r["confirmed"], str(r.get("confirmed_at") or "")[:10])) if r.get("confirmed") else "no"))
    L += ["", "## Why, text by text", ""]
    for r in rows:
        ro, rw = r.get("rule_owner"), r.get("rule_words")
        if ro and rw:
            s = "- **%s** (%s). Your rule (whole passages): %s: %s. By words (proposed): %s: %s." % (
                r["doc"], r["witness"], ro["verdict"], ro["why"], rw["verdict"], rw["why"])
        else:
            s = "- **%s** (%s): %s: %s." % (r["doc"], r["witness"], r["verdict"], r.get("why", ""))
        if r.get("edition_note"):
            s += " Edition: %s." % r["edition_note"]
        cv = r.get("coverage") or {}
        if cv:
            s += " It has %s of the scan's %d passages, %s of its %d pages, %s of its letters." % (
                _pct(cv.get("passages")), cv.get("of_passages") or 0, _pct(cv.get("pages")), cv.get("of_pages") or 0,
                _pct(cv.get("letters")))
        uw = r.get("unsure_why") or {}
        if any(uw.values()):
            s += " Unsure: %d with one reading only, %d where the readings disagree, %d where Tesseract has the " \
                 "witness's word." % (uw.get("one_reading", 0), uw.get("readings_disagree", 0),
                                      uw.get("second_sides_with_witness", 0))
        if r.get("matters_mark_only"):
            s += " Of the pairs that matter, %d differ only by one small mark (an anusvara, a vowel sign, a repha) " \
                 "that both OCRs may miss alike." % r["matters_mark_only"]
        wd = r.get("words") or {}
        if wd.get("compared"):
            s += " By words: %s of %d matter, %s are unsure." % (_pct(wd.get("matters"), 1), wd["compared"],
                                                                _pct(wd.get("unsure"), 1))
        if r.get("vision_pages"):
            s += " Pages to read: %s (* vision has read it: the two readings disagree there; read it beside the scan)." \
                 % pages_text(r)
        if r.get("vision_command"):
            s += " Vision, about $%.2f: `%s`." % (r.get("vision_usd") or 0, r["vision_command"])
        if r.get("confirm"):
            s += " Confirm: `%s`." % r["confirm"]
        L.append(s)
    L += ["", "## How it was measured", "",
          "Each witness passage is found in the scan's readings by source_fidelity.py's matcher, after its folding "
          "(spaces, sandhi spacing, dandas, numbers, accents dropped; the nasals read as the anusvara). Each word of the "
          "witness is then read against the scan: **same**; **spelling only** (only these folds: a consonant doubled "
          "after r or in a cluster, an unaspirated stop before its aspirate, b and v, n and its retroflex, the old na "
          "glyph both OCRs read as ra, a long or short i, u or r-vowel inside the word, and sandhi at a word's edge); "
          "**matters** (any other difference, a word missing or added included, seen alike by vision and Tesseract); "
          "**unsure** (the two readings disagree, or there is only one). What the scan has where its pages meet (running heads, page numbers, "
          "footnotes) is not counted. The witness's labels, references and the variants it notes in brackets are set "
          "aside. Coverage is the share of the scan's passages at least half of whose letters lie in a paired witness "
          "passage: the scan's commentary and notes count against it.", ""]
    return "\n".join(L) + "\n"


def show(rows: list, n: int) -> None:
    for r in rows:
        for ex in [x for x in r.get("examples") or [] if x["class"] == MATTERS][:n] + \
                  [x for x in r.get("examples") or [] if x["class"] == UNSURE][:n]:
            print("  %-8s %-14s page %-5s %s" % (ex["class"], ex["ref"], ex["page"], ex["why"]))
            for ev in ex["events"]:
                print("           witness [%s] | %s [%s]%s" % (ev.get("witness") or ("+ before " + ev.get("before", "")),
                                                              ex["reading"], ev.get("first", ""),
                                                              (" | tesseract [%s]" % ev["second"]) if "second" in ev else ""))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp_witness_first")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def outputs(a) -> tuple:
    if a.out_dir:
        d = Path(a.out_dir)
        return d / "witness_decisions.json", d / "witness_first.md"
    return Path(a.root) / "data" / "witness_decisions.json", Path(a.root) / "exports" / "witness_first.md"


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="WITNESS_FIRST_2026_12_11: each e-text witness against its scan, for the "
                                             "translation (free, read-only)")
    ap.add_argument("--doc", default="", help="one text: its scan's code or its witness's")
    ap.add_argument("--db", default="", help="the database (data/context.db), opened read-only")
    ap.add_argument("--immutable", action="store_true", help="the database is a backup file: open it immutable")
    ap.add_argument("--root", default=str(ROOT), help="the repository (for data/ and exports/)")
    ap.add_argument("--out-dir", default="", help="write witness_decisions.json and witness_first.md here instead")
    ap.add_argument("--no-write", action="store_true", help="write nothing")
    ap.add_argument("--show", type=int, default=0, help="print up to N differences of each kind (matters, unsure)")
    ap.add_argument("--min-coverage", type=float, default=MIN_COVERAGE, help="the share of the scan (0.90)")
    ap.add_argument("--max-matters", type=float, default=MAX_MATTERS, help="the share of pairs that may matter (0.05)")
    ap.add_argument("--coverage-by", choices=("passages", "pages", "letters"), default=COVERAGE_BY)
    ap.add_argument("--matters-by", choices=("passages", "words", "two_words"), default=MATTERS_BY,
                    help="what --max-matters measures: passages (your rule as stated), words (the rule by words, then "
                         "the verdict), or two_words (passages where two words or more matter)")
    ap.add_argument("--one-reading", choices=(UNSURE, MATTERS), default=ONE_READING,
                    help="a difference only one reading saw (no vision of the page): unsure, or matters")
    ap.add_argument("--unsure-rule", choices=("owner", "sided"), default=UNSURE_RULE,
                    help="sided: where Tesseract has the witness's word, vision's other word is its own misreading")
    ap.add_argument("--marks", choices=(MATTERS, UNSURE), default=MARKS_ARE,
                    help="a difference of one small mark both readings miss alike: matters (the rule), or unsure")
    ap.add_argument("--min-pairs", type=int, default=MIN_PAIRS, help="fewer pairs: too few to decide (30)")
    ap.add_argument("--fold-ch", action="store_true", help="read cha as ca on both sides (always for the Satapatha)")
    ap.add_argument("--confirm", default="", metavar="DOC", help="confirm the measured verdict of a text (scan or witness)")
    ap.add_argument("--as", dest="as_", choices=KEYS, default="", help="with --confirm: confirm this instead")
    ap.add_argument("--unconfirm", default="", metavar="DOC", help="undo a text's confirmation")
    ap.add_argument("--from-dashboard", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not (0 < a.min_coverage <= 1 and 0 < a.max_matters < 1 and a.min_pairs >= 1):
        ap.error("--min-coverage in (0, 1], --max-matters in (0, 1), --min-pairs 1 or more")
    a.root = str(Path(a.root).resolve())
    a.db = str(Path(a.db or Path(a.root) / "data" / "context.db").resolve())
    if a.out_dir:
        a.out_dir = str(Path(a.out_dir).resolve())
    if a.confirm and a.unconfirm:
        ap.error("--confirm or --unconfirm, not both")
    if a.unconfirm and a.as_:
        ap.error("--as goes with --confirm, not with --unconfirm")
    if a.confirm or a.unconfirm:
        return confirm(a)
    if a.as_:
        ap.error("--as goes with --confirm")
    if not Path(a.db).exists():
        print("REFUSE: %s not found" % a.db)
        print("VERDICT: no database")
        print("NEXT: ")
        return 1
    pairs = witness_pairs(Path(a.root))
    if a.doc:
        if not DOC_RX.fullmatch(a.doc):
            print("FAIL: --doc <code> (letters, digits, _ and -)")
            return 2
        pairs = [p for p in pairs if a.doc in (p["doc"], p["witness"])]
    if not pairs:
        print("VERDICT: no witness%s in data\\witnesses.jsonl" % ((" of " + a.doc) if a.doc else ""))
        print("NEXT: python scripts\\etext_witness.py --list")
        return 1
    status = register(Path(a.root))
    con = connect(a)
    rows = []
    try:
        for k, p in enumerate(pairs, 1):
            if a.from_dashboard:
                print("  [%d/%d] %s ..." % (k, len(pairs), p["doc"]), flush=True)
            rows.append(measure_pair(a, con, p, status))
            print(line_of(rows[-1]), flush=True)
    finally:
        con.close()
    if a.show:
        show(rows, a.show)
    jp, mp = outputs(a)
    res = {"mark": MARK, "as_of": _now(), "db": a.db,
           "rule": {"min_coverage": a.min_coverage, "max_matters": a.max_matters, "coverage_by": a.coverage_by,
                    "matters_by": a.matters_by, "max_words": MAX_WORDS if a.matters_by != "words" else a.max_matters,
                    "one_reading": a.one_reading, "unsure_rule": a.unsure_rule, "marks": a.marks,
                    "min_pairs": a.min_pairs,
                    "spell_share": SPELL_SHARE, "added_min": ADDED_MIN},
           "texts": rows}
    if a.doc and jp.exists():   # one text: its row put in, the others as they were (each keeps its own as_of)
        try:
            old = json.loads(jp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        mine = {r["witness"] for r in rows}
        order = [p["witness"] for p in witness_pairs(Path(a.root))]
        keep = [r for r in old.get("texts") or [] if r.get("witness") not in mine] + rows
        res["texts"] = sorted(keep, key=lambda r: order.index(r["witness"]) if r["witness"] in order else len(order))
    tally = {}
    for r in res["texts"]:
        tally[r.get("key")] = tally.get(r.get("key"), 0) + 1
    res["summary"] = tally
    merge_confirmed(res, confirmed_path(a))
    if not a.no_write:
        _write(jp, json.dumps(res, ensure_ascii=False, indent=1))
        _write(mp, md_of(res))
        print("  wrote %s and %s" % (jp, mp))
    todo = sum(len([p for p in r.get("vision_pages") or [] if not p["has_vision"]]) for r in rows if r.get("key") == "unsure")
    tal = lambda rule: tuple(sum(((r.get(rule) or {}).get("key") or r.get("key")) == k for r in rows)
                             for k in ("adopt", "scan", "unsure"))
    first = {"passages": ("rule_owner", "your rule (whole passages)"), "words": ("rule_words", "by words (proposed)"),
             "two_words": ("rule_two_words", "two words or more")}[a.matters_by]
    second = ("rule_owner", "your rule (whole passages)") if a.matters_by == "words" else \
        ("rule_words", "by words (proposed)")
    print("VERDICT: %d witness(es) read against their scans: %s: adopt %d, the scan stays the base %d, unsure %d; "
          "%s: adopt %d, the scan stays the base %d, unsure %d%s%s" % (
              (len(rows), first[1]) + tal(first[0]) + (second[1],) + tal(second[0]) + (
                  (" (%d page(s) to read by vision, about $%.2f)" % (todo, todo * VISION_PAGE_USD)) if todo else "",
                  (", nothing to compare %d" % sum(r.get("key") == "none" for r in rows))
                  if any(r.get("key") == "none" for r in rows) else "")))
    print("NEXT: open /witness-first on the desk (http://127.0.0.1:5057/witness-first) and confirm each line; nothing "
          "is adopted until you do")
    for r in rows:
        if r.get("key") == "adopt":
            print("ALSO: %s   (read what differs before you confirm)" % r["confirm"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
