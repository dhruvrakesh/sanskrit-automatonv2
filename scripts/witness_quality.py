#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
witness_quality.py  (2026-12-12)  WITNESS_QUALITY_2026_12_12

A free quality gate for the English that scripts\\witness_batch.py (WITNESS_BATCH_2026_12_11: Claude Sonnet through the
Message Batches API) wrote for the e-text witnesses (<scan>__w_<site>), to read before a witness is released to the
site (repair_text.py --release). Read-only: the database is opened mode=ro (--immutable for a backup file); no API is
called; nothing is written but exports\\witness_quality_<date>.md (--out-dir: elsewhere; --no-write: nothing).

Which passages (the default, --scope batch): those a batch answered, as witness_batch.py records them: the custom_ids
in data\\witness_batches\\<batch>.done (p<id>_<hash>; c<id>: an answer found in mt_cache, written free at --collect) of
the witness's batches in data\\witness_batches.jsonl ("submitted" lines; "abandoned" ones left out). Their English is
the batch's when passages.engine is the ledger's engine and translated_at is not before the witness's first
submission (its "at_utc"): witness_batch.write_english sets translation, mt_prompt_version, translated_at,
translation_qa, engine and translation_score; an English the passage had before is kept and counted apart. A ledger
without .done files (another machine): the passages with the ledger's engine and prompt version, translated since
the first submission, between its first and last id (empties are then not known). --scope all: every passage of the
text and all its English, whoever wrote it (the empties are then not gated).

What it reports, a witness at a time (--doc X, or --batches: every witness in the ledger, in its order):
  the passages and their English (count, %), the batches (collected, open, the ledger's tallies), the passages not
     sent because they are in English elsewhere (TRANSLATED_ELSEWHERE_2026_12_11, the ledger's "elsewhere")
  the release rule as repair_text.py --release computes it for a __w_ text, from the register's latest record
     (data\\source_verdicts.jsonl): "witness" or "in_repair": English >= 0.95 x (its en_before, else int(0.9 x the
     passages)), Hindi not required (GRETIL_FIRST_P0_2026_12_11); "released": nothing to check, the next mirror run
     sends it (corpus_sync.py WITNESS_RELEASE_2026_12_11); any other: --release checks nothing. That is 85.5% of the
     passages for a witness with no en_before, not 95% of them: the share of all passages is printed beside it.
  translation_qa (text_filters.score_translation_quality: as stored, scored now where it is not) in bands, and how
     many the scorer now scores otherwise; the source's quality_score in bands; the English/Sanskrit length ratio in
     the scorer's bands (0.6, 1.0, 3.5, 5.0; the Sanskrit as the write scored it: clean_for_mt(normalize_sanskrit))
  empties (answered, no English now: parked, filtered by the write, possibly in an open batch, else unexplained),
     source echo (text_filters.is_source_echo), the verse quoted in IAST (5 words of the passage's iast in a row:
     "The text reads ..."; an echo is_source_echo, which looks for Devanagari, does not see), Devanagari left in
     the English (any; over 5% of it: the scorer's penalty), the model's words (text_filters.model_chatter),
     truncation (the scorer's test: a text over 40 characters with no sentence end and no verse number at its
     end), duplicates (the same English on passages of
     different Sanskrit; the same Sanskrit repeated with the same English is counted apart and is not a fault)
  what the write filters did (data\\translate_outcomes.jsonl, "by" WITNESS_BATCH_2026_12_11: salvaged, chatter-filter,
     echo-filter, refusal-filter, model-empty) and the verses parked (text_filters.load_parked, 2 attempts)
  the judge's verdicts on this English, if any (mt_reviews, judge-v1, made after the English)
  N passages of each qa band to read (the Sanskrit's first 80 characters, the English's first 160), the worst 20
The gate (each a constant and a flag): no batch open; the release rule; empties <= 0 (the parked, and those
answered with chatter or a refusal on 2 batches or more, are listed apart, not counted); echo < 1%; qa >= 0.70 on
>= 95%; the verse quoted in IAST on <= 1%; chatter <= 0; Devanagari over 5% of the English on <= 1%; truncated
<= 1%; duplicates of different Sanskrit <= 1%.
The last lines are VERDICT:, NEXT: and ALSO:, as the desk's other scripts print them. NEXT: the release command when
the gate passes (python scripts\\repair_text.py --doc X --release); else the fix, its steps in order (1) ... ; 2) ...):
a released witness is held first (repair_text.py --hold "witness quality gate": the mirror would send, or take off
the site, what is there meanwhile) and released again last; an open batch collected first (witness_batch.py --status,
--collect --yes); qa_scan.py --write first where the qa is not stored; the low-qa English archived and cleared
(retranslate.py --below-qa 0.7: a dry run, a backup, --yes) and at once asked again in a batch; an empty answer asked
again; a passage the qa does not catch (chatter, the verse quoted, Devanagari, a duplicate) by translate_passages.py
--only-page P --only-idx I --retranslate. Every re-ask names the engine anthropic:claude-sonnet-5-5@high (REASK_ENGINE):
--collect writes each clean answer into mt_cache, keyed by the engine (infer_mt._cache_insert_many), so the same
engine would hand back the English being replaced, and an English cleared would find "nothing to send"; the batch's
English is anthropic:claude-sonnet-5-5 and any @effort of it. The cost of a re-ask: this text's batches as measured
(the ledger's spent_usd a passage; else about $0.002), its --usd the ledger's worst case a passage.
When the release rule cannot be met because passages were left out as translated elsewhere (the ledger's
"elsewhere"; the shortfall no more than them), both of the owner's choices, with their costs: (a) fill them for the
site (witness_batch.py --include-elsewhere, with --both and --force-undecided where its gate asks for them) or (b)
release with the gaps (repair_text.py --release --force). A ledger record whose fields are not of their type is left
out with a NOTE. ALSO: a small judged sample of each witness by the desk's paid judge (scripts\\judge_sample.py,
judge-v1), its command and its cost (usage_log's own price a verdict, else judge_sample.py's JUDGE_PRICES, read from
its source): never run here.

  python scripts\\witness_quality.py --batches                                    every witness in the ledger
  python scripts\\witness_quality.py --doc satapatha_madhyandina__w_gretil --show   its samples printed too
  python scripts\\witness_quality.py --db D:\\backups\\context_X.db --immutable --batches --no-write   (a backup)
"""
from __future__ import annotations

import argparse
import ast
import datetime
import json
import math
import os
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

MARK = "WITNESS_QUALITY_2026_12_12"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import text_filters as tf                       # noqa: E402  score_translation_quality, is_source_echo, model_chatter
from normalize_text import normalize_sanskrit   # noqa: E402

# ---------------------------------------------------------------- the rules (each a constant; most a flag)
BATCH_MARK = "WITNESS_BATCH_2026_12_11"   # witness_batch.py: its ledger's lines and its outcome records ("by")
BATCH_ENGINE = "anthropic:claude-sonnet-5-5"   # witness_batch.ENGINE
REASK_ENGINE = BATCH_ENGINE + "@high"   # every re-ask: the same model, its effort named (Sonnet 5.5's default:
                                        # high): another mt_cache key (infer_mt._cache_insert_many caches each clean
                                        # answer by its engine: the same engine returns the same English)
REASK_RATE = 0.002                   # $ a passage re-asked by the Batch API, when the ledger has no measure of the text
STUBBORN = ("chatter-filter", "refusal-filter")   # an empty answered so on 2 or more batches: listed, not counted
STUBBORN_AFTER = 2
QA_FLOOR = 0.70                      # --qa-floor
QA_SHARE = 95.0                      # --qa-share: % of the batch's English at or above the floor
MAX_EMPTIES = 0                      # --max-empties: answered, no English now, not parked
MAX_ECHO_PCT = 1.0                   # --max-echo-pct: echo must stay under this
MAX_CHATTER = 0                      # --max-chatter
DEV_SHARE = 0.05                     # Devanagari over this share of the English: the scorer's -0.2 (text_filters)
MAX_DEV_PCT = 1.0                    # --max-dev-pct
MAX_TRUNC_PCT = 1.0                  # --max-trunc-pct
MAX_DUP_PCT = 1.0                    # --max-dup-pct: the same English on different Sanskrit
IAST_RUN = 5                         # --iast-run: this many words of the passage's IAST in a row: the verse quoted
MAX_IAST_PCT = 1.0                   # --max-iast-pct
RELEASE_SHARE = 0.95                 # repair_text.py --release: English >= 0.95 x t_en ...
RELEASE_BASE = 0.9                   # ... t_en = en_before, else int(0.9 x passages)
PARK_AFTER = 2                       # witness_batch.PARK_AFTER (= translate_passages.py --park-after)
SAMPLE_N = 3                         # --sample: passages a qa band
WORST_N = 20                         # --worst
LIST_N = 20                          # flagged passages listed a kind
QA_EDGES = (0.2, 0.5, 0.7, 0.85, 1.0)
QA_LABELS = ("< 0.2", "0.2-0.5", "0.5-0.7", "0.7-0.85", "0.85-1.0", "1.0")
RATIO_LABELS = ("< 0.6 short", "0.6-1.0", "1.0-3.5", "3.5-5.0", "> 5.0 long")   # score_translation_quality's bands
SRC_LABELS = ("< 0.35", "0.35-0.7", ">= 0.7", "none")   # 0.35: translate_passages.py --min-quality
JUDGE = "gemini:gemini-2.5-flash"     # --judge-engine: another family than Claude Sonnet, which made the English
JUDGE_ALT = "anthropic:claude-haiku-5-5"   # the cheaper one, on the Claude credit (the translator's family)
JUDGE_N = 50                         # --judge-n: verdicts a witness
JUDGE_PROMPT = "judge-v1"            # judge_sample.PROMPT_VERSION
JUDGE_PRICES = {"gemini:gemini-2.5-flash": 0.00274, "anthropic:claude-haiku-5-5": 0.00025,
                "anthropic:claude-sonnet-5-5": 0.005, "anthropic:claude-opus-5-5": 0.047}   # judge_sample.py, 17 Oct
METERED_SINCE = "2026-10-15"         # judge_sample.METERED_SINCE
END_OK = (".", "!", "?", "\u0964", "\u0965", "\u2026", "]", '"', "'", "\u201d", "\u2019", ")", "/")   # the scorer's
VERSENUM_TAIL = getattr(tf, "_VERSENUM_TAIL_RE", None) or re.compile(
    r"(?://|/|\u0964|\u0965)\s*[\d\u0966-\u096f]+\s*$")
DEV = re.compile(r"[\u0900-\u097f]")
DOC_RX = re.compile(r"^[A-Za-z0-9_\-]+$")
IAST_TOK = re.compile(r"[a-z\u00c0-\u024f\u1e00-\u1eff']+")
CID = re.compile(r"^(?:p(\d+)_[0-9a-f]{10}|c(\d+))$")
FILTERS = ("chatter-filter", "echo-filter", "refusal-filter", "model-empty")


# ---------------------------------------------------------------- small things
def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _uri(db: str, immutable: bool) -> str:
    return Path(db).resolve().as_uri() + ("?mode=ro&immutable=1" if immutable else "?mode=ro")


def _jsonl(path) -> list:
    out = []
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            r = json.loads(line) if line.strip() else None
        except ValueError:
            r = None
        if isinstance(r, dict):
            out.append(r)
    return out


def _ts(s):
    """An ISO time as an aware UTC datetime (one without a zone is taken as UTC), else None."""
    if not s:
        return None
    t = str(s).strip().replace("Z", "+00:00")
    d = None
    for cand in (t, t[:19]):
        try:
            d = datetime.datetime.fromisoformat(cand)
            break
        except ValueError:
            continue
    if d is None:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(datetime.timezone.utc)


def pct(k: int, n: int) -> float:
    return 100.0 * k / n if n else 0.0


def one_line(s: str, n: int) -> str:
    s = re.sub(r"\s*\n\s*", " / ", (s or "").strip())
    return s if len(s) <= n else s[:n - 3] + "..."


def suggest_usd(x: float) -> int:
    """witness_batch.suggest_usd: the --usd to give for a worst case of x."""
    return max(1, int(math.ceil(x * 1.1)))


def done_path(ledger: Path, batch_id: str) -> Path:
    """witness_batch.done_path: data/witness_batches/<batch>.done, the custom_ids --collect wrote."""
    return Path(ledger).parent / "witness_batches" / (re.sub(r"[^A-Za-z0-9_-]", "_", batch_id) + ".done")


def register(path: Path) -> dict:
    """repair_text.verdicts: {doc: its latest record} of data/source_verdicts.jsonl."""
    out = {}
    for r in _jsonl(path):
        if r.get("doc"):
            out[str(r["doc"])] = r
    return out


def judge_constants(path: Path) -> tuple:
    """(JUDGE_PRICES, METERED_SINCE) as scripts/judge_sample.py has them, read from its source (it is not imported:
    importing it loads .env); this file's copy of 17 Oct when it cannot be read."""
    prices, since = dict(JUDGE_PRICES), METERED_SINCE
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id == "JUDGE_PRICES":
                    prices = {str(k): float(v) for k, v in dict(ast.literal_eval(node.value)).items()}
                elif node.targets[0].id == "METERED_SINCE":
                    since = str(ast.literal_eval(node.value))
    except (OSError, ValueError, SyntaxError, TypeError):
        pass
    return prices, since


def judge_price(con, engine: str, prices: dict, since: str) -> tuple:
    """judge_sample.judge_price: ($ a verdict, where from): usage_log's own (kind judge, since METERED_SINCE) once it
    has 20 rows; else JUDGE_PRICES (the dearest there for an engine not in it)."""
    eng = str(engine or "").split("@", 1)[0]
    try:
        r = con.execute("SELECT COUNT(*), SUM(cost_usd) FROM usage_log WHERE kind = 'judge' AND engine = ? AND ts >= ?",
                        (eng, since)).fetchone()
        if r and r[0] and r[0] >= 20 and r[1]:
            return float(r[1]) / r[0], "usage_log, %d verdicts" % r[0]
    except sqlite3.Error:
        pass
    if eng in prices:
        return prices[eng], "judge_sample.JUDGE_PRICES"
    return max(prices.values()), "judge_sample.JUDGE_PRICES (its dearest)"


def outcomes_of(path: Path) -> dict:
    """{doc: {passage id: [causes, in order]}} of data/translate_outcomes.jsonl's records by witness_batch.py."""
    out = {}
    for r in _jsonl(path):
        if r.get("by") != BATCH_MARK or r.get("passage_id") is None or not r.get("doc"):
            continue
        try:
            pid = int(r["passage_id"])
        except (TypeError, ValueError):
            continue
        out.setdefault(str(r["doc"]), {}).setdefault(pid, []).append(str(r.get("cause") or "?"))
    return out


# ---------------------------------------------------------------- the ledger: data/witness_batches.jsonl
def clean_ledger(recs: list) -> tuple:
    """(the ledger's lines that can be read, [notes]): a line with a field not of its type (an id, a count or a price
    that is not a number, counts not a mapping, cached not a list of ids, a name that is not text) is left out with a
    note, and the rest is read: never a crash."""
    good, notes = [], []
    for k, r in enumerate(recs, 1):
        why = ""
        for f in ("event", "doc", "batch_id", "set", "engine", "prompt_version", "at_utc", "at"):
            if r.get(f) is not None and not isinstance(r[f], str):
                why = "%s is not text" % f
                break
        for f in ("n", "first_id", "last_id", "elsewhere", "est_usd", "spent_usd"):
            if why or r.get(f) is None:
                continue
            try:
                float(r[f])
            except (TypeError, ValueError):
                why = "%s is not a number" % f
        if not why and r.get("counts") is not None:
            try:
                if not isinstance(r["counts"], dict):
                    raise TypeError
                [int(v or 0) for v in r["counts"].values()]
            except (TypeError, ValueError):
                why = "counts is not a mapping of numbers"
        if not why and r.get("cached") is not None:
            try:
                if not isinstance(r["cached"], list):
                    raise TypeError
                [int(x) for x in r["cached"]]
            except (TypeError, ValueError):
                why = "cached is not a list of ids"
        if why:
            notes.append("the ledger's record %d (%s, %s) is left out: %s" % (
                k, str(r.get("event"))[:20], str(r.get("doc") or r.get("batch_id") or "?")[:60], why))
        else:
            good.append(r)
    return good, notes


def ledger_docs(recs: list) -> list:
    out = []
    for r in recs:
        d = str(r.get("doc") or "")
        if d and r.get("event") in ("submitting", "submitted") and d not in out:
            out.append(d)
    return out


def batches_of(recs: list, ledger: Path, doc: str) -> dict:
    """The witness's batches as the ledger and the .done files have them."""
    subs = [r for r in recs if r.get("doc") == doc and r.get("event") == "submitted" and r.get("batch_id")]
    sending = [r for r in recs if r.get("doc") == doc and r.get("event") == "submitting"]
    shut = {r.get("set") for r in recs if r.get("event") in ("submitted", "failed", "abandoned") and r.get("set")}
    col = {r["batch_id"]: r for r in recs if r.get("event") == "collected" and r.get("batch_id")}
    gone = {r.get("batch_id") for r in recs if r.get("event") == "abandoned" and r.get("batch_id")}
    live = [s for s in subs if s["batch_id"] not in gone]
    ids, files, opened, tally, collected, spent = set(), 0, [], {}, [], 0.0
    for s in live:
        bid = s["batch_id"]
        p = done_path(ledger, bid)
        if p.exists():
            files += 1
            for tok in p.read_text(encoding="utf-8", errors="replace").split():
                m = CID.match(tok)
                if m:
                    ids.add(int(m.group(1) or m.group(2)))
        if bid in col:
            collected.append(dict(s, collected_at=col[bid].get("at")))
            spent += float(col[bid].get("spent_usd") or 0.0)
            for k, v in (col[bid].get("counts") or {}).items():
                try:
                    tally[k] = tally.get(k, 0) + int(v or 0)
                except (TypeError, ValueError):
                    continue
        else:
            opened.append(s)
    starts = [x for x in (_ts(r.get("at_utc")) for r in sending + live) if x]
    big = max(live, key=lambda s: int(s.get("n") or 0)) if live else {}
    return {"submitted": live, "collected": collected, "open": opened,
            "pending": [r for r in sending if r.get("set") not in shut],
            "ids": ids, "done_files": files, "tally": tally,
            "engines": {str(s.get("engine")) for s in live if s.get("engine")},
            "prompts": {str(s.get("prompt_version")) for s in live if s.get("prompt_version")},
            "since": min(starts) if starts else None,
            "first_id": min((int(s.get("first_id") or 0) for s in live), default=0),
            "last_id": max((int(s.get("last_id") or 0) for s in live), default=0),
            "sent": sum(int(s.get("n") or 0) for s in live),
            "open_requests": sum(int(s.get("n") or 0) for s in opened),
            "open_ranges": [(int(s.get("first_id") or 0), int(s.get("last_id") or 0)) for s in opened],
            "open_cached": {int(x) for s in opened for x in (s.get("cached") or []) if str(x).isdigit()},
            "elsewhere": max((int(s.get("elsewhere") or 0) for s in live), default=0),
            "rate": (spent / sum(tally.values())) if spent and sum(tally.values()) else 0.0,
            "usd_per": (float(big.get("est_usd") or 0.0) / max(1, int(big.get("n") or 0))) if big else 0.0}


# ---------------------------------------------------------------- the passages
def doc_rows(con, doc: str) -> list:
    """The text's passages as repair_text.assess counts them (noise and front matter left out), in page order."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    want = ("page_no", "idx", "text", "translation", "verse_ref", "engine", "mt_prompt_version", "translated_at",
            "translation_qa", "quality_score", "iast")
    sel = ", ".join(("p.%s" % c) if c in cols else "NULL" for c in want)
    scope = " AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if "text_type" in cols else ""
    rows = con.execute("SELECT p.rowid, %s FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ?%s "
                       "ORDER BY p.page_no, p.idx" % (sel, scope), (doc,)).fetchall()
    out = []
    for r in rows:
        x = dict(zip(("id",) + want, r))
        x["id"] = int(x["id"])
        x["translation"] = x["translation"] or ""
        x["text"] = x["text"] or ""
        out.append(x)
    return out


def truncated(t: str) -> bool:
    """score_translation_quality's truncation test: over 40 characters, no sentence end, no verse number at the end."""
    tail = (t or "").rstrip()
    if not tail or VERSENUM_TAIL.search(tail):
        return False
    return len(t.strip()) > 40 and not tail.endswith(END_OK)


def ratio_band(ratio: float) -> int:
    """score_translation_quality's English length bands."""
    if ratio < 0.6:
        return 0
    if ratio < 1.0:
        return 1
    if ratio > 5.0:
        return 4
    if ratio > 3.5:
        return 3
    return 2


def qa_band(q: float) -> int:
    for i, e in enumerate(QA_EDGES):
        if q < e:
            return i
    return len(QA_EDGES)


def src_band(q) -> int:
    if q is None:
        return 3
    q = float(q)
    return 0 if q < 0.35 else (1 if q < 0.7 else 2)


def iast_run(iast: str, en: str) -> int:
    """The longest run of the English's words (two letters or more) that are words of the passage's IAST: the verse
    quoted in transliteration, which is_source_echo (Devanagari) does not see."""
    if not iast or not en:
        return 0
    tok = lambda s: [t for t in IAST_TOK.findall(unicodedata.normalize("NFC", s).lower()) if len(t) > 1]
    src = set(tok(iast))
    run = best = 0
    for t in tok(en):
        run = run + 1 if t in src else 0
        best = max(best, run)
    return best


def facts(x: dict, run_min: int = IAST_RUN) -> dict:
    """One passage's English, read as the write path scored it (the Sanskrit: clean_for_mt(normalize_sanskrit))."""
    cleaned = tf.clean_for_mt(normalize_sanskrit(x["text"]))
    t = x["translation"].strip()
    now = tf.score_translation_quality(cleaned, t, lang="en")
    stored = x.get("translation_qa")
    qa = float(stored) if stored is not None else now
    flags = []
    echo = tf.is_source_echo(cleaned, t, "en")
    chat = tf.model_chatter(x["translation"])
    devn = len(DEV.findall(t))
    heavy = tf.frac_devanagari(t) > DEV_SHARE
    trunc = truncated(t)
    run = iast_run(x.get("iast") or "", t)
    quoted = run >= run_min
    if echo:   # an echo is that and nothing else (the scorer gives it 0 before any other test)
        heavy = trunc = quoted = False
    for ok, name in ((echo, "echo"), (quoted, "iast-echo"), (chat, "chatter"), (heavy, "devanagari"),
                     (trunc, "truncated")):
        if ok:
            flags.append(name)
    return dict(x, cleaned=cleaned, en=t, qa=qa, qa_now=now, qa_stored=stored,
                ratio=len(t) / max(1, len(cleaned.strip())), echo=bool(echo), iast_run=run, quoted=quoted,
                chatter=chat, dev=devn, dev_heavy=heavy, trunc=trunc, flags=flags, dup=False)


def duplicates(fs: list) -> dict:
    """The same English (spaces and case folded) on two passages or more: of different Sanskrit (a fault: marked
    dup), or of the same Sanskrit repeated (not a fault)."""
    groups = {}
    for f in fs:
        if f["en"]:
            groups.setdefault(re.sub(r"\s+", " ", f["en"]).lower(), []).append(f)
    diff, same, top = 0, 0, []
    for g in groups.values():
        if len(g) < 2:
            continue
        if len({re.sub(r"\s+", " ", f["cleaned"]).strip() for f in g}) > 1:
            diff += len(g)
            top.append(g)
            for f in g:
                f["dup"] = True
                f["flags"].append("duplicate")
        else:
            same += len(g)
    top.sort(key=lambda g: -len(g))
    return {"diff": diff, "same": same, "groups": len(top), "top": top}


def release_rule(n: int, en: int, rec: dict) -> dict:
    """repair_text.py --release for an e-text witness (GRETIL_FIRST_P0_2026_12_11: English only), as its main() does
    it."""
    st = str((rec or {}).get("status") or "")
    out = {"status": st or "none", "at": str((rec or {}).get("at") or "")[:16], "share_all": pct(en, n)}
    if st in ("in_repair", "witness"):
        enb = int((rec or {}).get("en_before") or 0)
        t_en = enb or int(RELEASE_BASE * n)
        out.update(checks=True, en_before=enb, t_en=t_en, need=RELEASE_SHARE * t_en, ok=en >= RELEASE_SHARE * t_en)
    else:
        out.update(checks=False, ok=True)
    return out


# ---------------------------------------------------------------- one witness, measured
def measure(con, a, doc: str, ctx: dict) -> dict:
    r = {"doc": doc, "error": ""}
    if "__w_" not in doc:
        r["warn"] = "not an e-text witness (its name has no __w_): read all the same"
    if not con.execute("SELECT 1 FROM docs WHERE code = ?", (doc,)).fetchone():
        r["error"] = "not in the database"
        return r
    rows = doc_rows(con, doc)
    n = len(rows)
    en_all = sum(1 for x in rows if x["translation"].strip())
    b = batches_of(ctx["recs"], ctx["ledger"], doc)
    rec = ctx["register"].get(doc) or {}
    r.update(passages=n, english=en_all, batches=b, register=rec, release=release_rule(n, en_all, rec))
    if a.scope == "all":
        method, scope = "every passage of the text (--scope all)", rows
        from_b = lambda x: bool(x["translation"].strip())
    else:
        engines, since = b["engines"], b["since"]
        bases = {e.split("@", 1)[0] for e in engines}   # anthropic:claude-sonnet-5-5 and its @effort re-asks

        def from_b(x):
            if not x["translation"].strip() or (bases and str(x.get("engine") or "").split("@", 1)[0] not in bases):
                return False
            t = _ts(x.get("translated_at"))
            return since is None or (t is not None and t >= since)
        if b["ids"]:
            method = "the custom_ids in data\\witness_batches\\<batch>.done (%d file(s), %d ids)" % (
                b["done_files"], len(b["ids"]))
            scope = [x for x in rows if x["id"] in b["ids"]]
        elif b["submitted"]:
            method = ("the columns (no .done file): engine %s (and its @effort), prompt %s, translated since %s; the "
                      "empties are not known" % ("/".join(sorted(bases)) or "?", "/".join(sorted(b["prompts"])) or "?",
                                                 b["since"].isoformat() if b["since"] else "?"))
            scope = [x for x in rows if from_b(x)
                     and (not b["prompts"] or str(x.get("mt_prompt_version") or "") in b["prompts"])]
        else:
            method, scope = "none: no batch of witness_batch.py for it in the ledger", []
    E = [x for x in scope if x["translation"].strip()]
    B = [facts(x, a.iast_run) for x in E if from_b(x)]
    r.update(method=method, scope=len(scope), scope_en=len(E), from_batch=len(B), kept=len(E) - len(B))
    # the empties: answered, no English now
    outc = ctx["outcomes"].get(doc, {})
    parked = {}   # as witness_batch.todo_of: (the passage's id, its Sanskrit as sent) in load_parked's keys
    for pv in (b["prompts"] or {""}):
        parked.update(ctx["parked"](pv))
    parked_ids = {int(k[0]) for k in parked}
    cleaned = lambda x: tf.clean_for_mt(normalize_sanskrit(x["text"]))[:2000]
    is_parked = lambda x: x["id"] in parked_ids and (x["id"], cleaned(x)) in parked
    emp = {"parked": [], "open": [], "refused": [], "filtered": [], "unexplained": []}
    if a.scope == "batch" and b["ids"]:
        for x in scope:
            if x["translation"].strip():
                continue
            pid, cs = x["id"], outc.get(x["id"], [])
            if is_parked(x):
                emp["parked"].append(x)
            elif pid in b["open_cached"] or any(lo <= pid <= hi for lo, hi in b["open_ranges"]):
                emp["open"].append(x)
            elif len(cs) >= STUBBORN_AFTER and all(c in STUBBORN for c in cs):
                emp["refused"].append(x)   # answered with chatter or a refusal on every batch: for a person to read
            elif any(c in FILTERS for c in cs):
                emp["filtered"].append(x)
            else:
                emp["unexplained"].append(x)
    r["empties"] = emp
    r["empty_n"] = sum(len(v) for k, v in emp.items() if k not in ("parked", "refused"))
    # the write filters' records (by witness_batch.py), and whether the passage has English now
    has_en = {x["id"]: bool(x["translation"].strip()) for x in rows}
    causes = {}
    for pid, cs in outc.items():
        if pid not in has_en:
            continue
        for c in cs:
            k = causes.setdefault(c, [0, 0])
            k[0] += 1
            k[1] += 1 if has_en.get(pid) else 0
    r["causes"] = causes
    r["parked_n"] = sum(1 for x in rows if is_parked(x))
    # the English, read
    r["qa_bands"] = [0] * len(QA_LABELS)
    r["ratio_bands"] = [0] * len(RATIO_LABELS)
    r["src_bands"] = [0] * len(SRC_LABELS)
    for f in B:
        r["qa_bands"][qa_band(f["qa"])] += 1
        r["ratio_bands"][ratio_band(f["ratio"])] += 1
        r["src_bands"][src_band(f.get("quality_score"))] += 1
    r["dups"] = duplicates(B)
    k = len(B)
    r["qa_ok"] = sum(1 for f in B if f["qa"] >= a.qa_floor)
    r["qa_low"] = k - r["qa_ok"]
    r["qa_low_now"] = sum(1 for f in B if f["qa_now"] < a.qa_floor)
    r["qa_low_stored"] = sum(1 for f in B if f["qa_stored"] is not None and float(f["qa_stored"]) < a.qa_floor)
    r["qa_unstored"] = sum(1 for f in B if f["qa_stored"] is None)
    r["rescored"] = sum(1 for f in B if f["qa_stored"] is not None and abs(float(f["qa_stored"]) - f["qa_now"]) > 0.001)
    r["echo"] = [f for f in B if f["echo"]]
    r["chatter"] = [f for f in B if f["chatter"]]
    r["quoted"] = [f for f in B if f["quoted"]]
    r["dev_any"] = sum(1 for f in B if f["dev"])
    r["dev_heavy"] = [f for f in B if f["dev_heavy"]]
    r["trunc"] = [f for f in B if f["trunc"]]
    r["mean_qa"] = (sum(f["qa"] for f in B) / k) if k else 0.0
    r["B"] = B
    # the judge's verdicts on this English (mt_reviews, judge-v1, after it)
    r["reviews"] = reviews_of(con, doc, {f["id"]: _ts(f.get("translated_at")) for f in B})
    # the release rule against the passages left out as translated elsewhere (TRANSLATED_ELSEWHERE_2026_12_11)
    rel = r["release"]
    lo = b["elsewhere"]
    if a.scope == "batch" and rel["checks"] and not rel["ok"] and lo:
        short = int(math.ceil(rel["need"] - en_all))
        if 0 < short <= lo and n - lo < rel["need"]:
            r["short"] = {"left_out": lo, "reach": n - lo, "need": rel["need"], "short": short}
    r["gate_flags"] = gate_flags(con, doc, ctx, rel["status"])
    # the gate
    ch = []

    def check(name, ok, text):
        ch.append({"name": name, "ok": bool(ok), "text": text})
    if a.scope == "batch":
        check("open", not (b["open"] or b["pending"]),
              "no batch open" if not (b["open"] or b["pending"]) else "%d batch(es) open (%d requests)%s" % (
                  len(b["open"]), b["open_requests"],
                  (", %d submission(s) without a batch id" % len(b["pending"])) if b["pending"] else ""))
    check("release", rel["ok"], release_text(rel, en_all, n))
    if a.scope == "batch":
        check("empties", r["empty_n"] <= a.max_empties, "empties %d (<= %d)%s%s" % (
            r["empty_n"], a.max_empties, (", parked %d apart" % len(emp["parked"])) if emp["parked"] else "",
            (", refused on %d batches or more %d apart (listed)" % (STUBBORN_AFTER, len(emp["refused"])))
            if emp["refused"] else ""))
    check("qa", k and pct(r["qa_ok"], k) >= a.qa_share, "qa >= %.2f on %.1f%% (>= %g%%)" % (
        a.qa_floor, pct(r["qa_ok"], k), a.qa_share) if k else "no English from the batch to read")
    check("echo", pct(len(r["echo"]), k) < a.max_echo_pct, "echo %d (%.2f%% < %g%%)" % (
        len(r["echo"]), pct(len(r["echo"]), k), a.max_echo_pct))
    check("iast-echo", pct(len(r["quoted"]), k) <= a.max_iast_pct, "the verse quoted in IAST (%d words in a row) %d "
          "(%.2f%% <= %g%%)" % (a.iast_run, len(r["quoted"]), pct(len(r["quoted"]), k), a.max_iast_pct))
    check("chatter", len(r["chatter"]) <= a.max_chatter, "chatter %d (<= %d)" % (len(r["chatter"]), a.max_chatter))
    check("devanagari", pct(len(r["dev_heavy"]), k) <= a.max_dev_pct, "Devanagari over %d%% of the English %d "
          "(%.2f%% <= %g%%)" % (int(DEV_SHARE * 100), len(r["dev_heavy"]), pct(len(r["dev_heavy"]), k), a.max_dev_pct))
    check("truncated", pct(len(r["trunc"]), k) <= a.max_trunc_pct, "truncated %d (%.2f%% <= %g%%)" % (
        len(r["trunc"]), pct(len(r["trunc"]), k), a.max_trunc_pct))
    check("duplicates", pct(r["dups"]["diff"], k) <= a.max_dup_pct, "duplicates of different Sanskrit %d "
          "(%.2f%% <= %g%%)" % (r["dups"]["diff"], pct(r["dups"]["diff"], k), a.max_dup_pct))
    r["checks"] = ch
    r["judge"] = judge_of(con, a, r, ctx)
    return r


def gate_flags(con, doc: str, ctx: dict, status: str) -> list:
    """What witness_batch.gate asks of --include-elsewhere for this witness (its text-level rule): --both while its
    scan has English and you have not confirmed "adopt"; --force-undecided while it is neither confirmed nor
    released (data/witnesses.jsonl, data/witness_confirmed.jsonl: its scan's latest line, naming this witness)."""
    scan = ctx["witnesses"].get(doc, "")
    line = ctx["confirmed"].get(scan) or {}
    if line.get("witness") == doc and str(line.get("key") or "") == "adopt":
        return []
    out = []
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        scope = " AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if "text_type" in cols else ""
        sen = con.execute("SELECT COUNT(*) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ? AND "
                          "TRIM(COALESCE(p.translation,'')) <> ''" + scope, (scan,)).fetchone()[0] if scan else 0
    except sqlite3.Error:
        sen = 0
    if sen:
        out.append("--both")
    if status != "released":
        out.append("--force-undecided")
    return out


def reviews_of(con, doc: str, when: dict) -> dict:
    """judge-v1's verdicts (mt_reviews) on this English: made after it was written."""
    out = {"n": 0, "low": 0, "mean": 0.0}
    try:
        rows = con.execute("SELECT r.passage_id, r.score_fidelity, r.created_at FROM mt_reviews r JOIN passages p ON "
                           "p.id = r.passage_id JOIN docs d ON d.id = p.doc_id WHERE d.code = ? AND r.lang = 'en' AND "
                           "r.prompt_version = ?", (doc, JUDGE_PROMPT)).fetchall()
    except sqlite3.Error:
        return out
    got = []
    for pid, fid, at in rows:
        if pid not in when or fid is None:
            continue
        t, w = _ts(at), when[pid]
        if w is not None and (t is None or t < w):
            continue
        got.append(int(fid))
    if got:
        out.update(n=len(got), low=sum(1 for x in got if x <= 2), mean=sum(got) / len(got))
    return out


def release_text(rel: dict, en: int, n: int) -> str:
    share = "English on %.1f%% of all %d passages" % (rel["share_all"], n)
    if rel["checks"]:
        return ("the release rule (repair_text.py --release, register: %s): English %d >= 0.95 x %d%s = %.1f: %s; %s"
                % (rel["status"], en, rel["t_en"], " (en_before)" if rel.get("en_before") else
                   " (int(0.9 x %d))" % n, rel["need"], "yes" if rel["ok"] else "NO, short by %d"
                   % int(math.ceil(rel["need"] - en)), share))
    if rel["status"] == "released":
        return ("the register says released (%s): --release has nothing to check; the next mirror run sends it as it "
                "is (corpus_sync.py WITNESS_RELEASE_2026_12_11); %s" % (rel["at"], share))
    return "the register: %s: --release checks nothing for it; %s" % (rel["status"], share)


def judge_of(con, a, r: dict, ctx: dict) -> dict:
    """judge_sample.py's command for about --judge-n verdicts on the text's English (it samples every English passage
    of the text, spread by position: --sample-pct set so that its sample is that many; --limit caps it), and its
    cost."""
    n = r["english"]
    if not n:
        return {}
    N = min(a.judge_n, n)
    sp = math.ceil(N * 100000.0 / n) / 1000.0
    out = {"n": N, "pct": sp}
    for key, eng in (("main", a.judge_engine), ("alt", JUDGE_ALT if a.judge_engine != JUDGE_ALT else JUDGE)):
        price, src = judge_price(con, eng, ctx["judge_prices"], ctx["judge_since"])
        est = N * price
        cap = max(0.05, math.ceil(est * 150.0) / 100.0)
        out[key] = {"engine": eng, "price": price, "src": src, "est": est, "cmd": (
            "python scripts\\judge_sample.py --doc %s --sample-pct %s --limit %d --skip-judged --engine %s "
            "--max-usd %.2f"
            % (r["doc"], ("%.3f" % sp).rstrip("0").rstrip("."), N, eng, cap))}
    return out


# ---------------------------------------------------------------- what to do
def chain(steps: list) -> str:
    """Steps to run in order, on one line: 1) ... ; 2) ... (one step: itself)."""
    return steps[0] if len(steps) == 1 else " ; ".join("%d) %s" % (i, s) for i, s in enumerate(steps, 1))


def decide(r: dict, a) -> tuple:
    """(key, verdict, next, [also]) for one witness. Every re-ask names the engine REASK_ENGINE (mt_cache is keyed by
    the engine: the same engine hands back the English being replaced, and an English cleared then finds nothing to
    send); a step that clears English is followed at once by the step that asks it again; a released witness is held
    first (the mirror would send, or take off the site, what is there meanwhile) and released again last."""
    doc = r["doc"]
    me = "python scripts\\witness_quality.py --doc %s" % doc
    if r["error"]:
        return "error", "%s: %s" % (doc, r["error"]), "python scripts\\etext_witness.py --list", []
    b, rel = r["batches"], r["release"]
    also = []
    if a.scope == "batch" and not b["submitted"]:
        return ("none", "%s: no batch of witness_batch.py for it in the ledger" % doc,
                "python scripts\\witness_batch.py --doc %s   (its plan; free)" % doc,
                [me + " --scope all   (all its English, whoever wrote it)"])
    written = int(b["tally"].get("written", 0))
    if a.scope == "batch" and written and not r["from_batch"]:
        return ("stale", "%s: this database predates the collect: the ledger wrote English on %d of its passages "
                "(collected %s); this database has none of it (or it was cleared since)" % (
                    doc, written, ", ".join(str(c.get("collected_at") or "?")[:16] for c in b["collected"])),
                ("python scripts\\witness_quality.py --batches" if a.batches else me)
                + "   (on data\\context.db, as it is after the collect)",
                ["python scripts\\witness_batch.py --doc %s --engine %s   (if its English was cleared since: what is "
                 "left to send; free)" % (doc, REASK_ENGINE)] if not a.immutable else [])
    fails = [c for c in r["checks"] if not c["ok"]]
    names = {c["name"] for c in fails}
    released = rel["status"] == "released"
    hold = ('python scripts\\repair_text.py --doc %s --hold "witness quality gate"   (first: it is released, and the '
            'next mirror run would send what is there meanwhile; the site keeps its last version)' % doc)
    again = "python scripts\\repair_text.py --doc %s --release   (once the gate passes: %s)" % (doc, me)
    rate = b["rate"] or REASK_RATE
    if "open" in names:
        steps = ([hold] if released else []) + [
            "python scripts\\witness_batch.py --status   (then --collect --yes, with the backup it prints first)",
            me + "   (read again once it is collected)"]
        return ("pending", "%s: %s; read again once it is collected" % (
            doc, next(c["text"] for c in fails if c["name"] == "open")), chain(steps), also)
    if not fails:
        if released:
            return ("pass", "%s: the gate passes; it is released already (%s)" % (doc, rel["at"]),
                    "nothing to release: the next mirror run sends it (python scripts\\corpus_sync.py --doc %s: "
                    "the plan; --apply sends)" % doc, also)
        return ("pass", "%s: the gate passes" % doc, "python scripts\\repair_text.py --doc %s --release" % doc, also)
    why = "; ".join(c["text"] for c in fails)
    per = b["usd_per"] or 0.006
    rescore = bool(r["qa_unstored"] or r["rescored"])
    low = (r["qa_low"] if rescore else r["qa_low_stored"]) if names & {"qa", "echo", "truncated"} else 0
    n_again = low + r["empty_n"]
    sub = ("python scripts\\witness_batch.py --doc %s --engine %s --submit --usd %d   (asks the %d passage(s) again in "
           "a batch: re-asks cost about $%.4f a passage, $%.2f in all (this text's batches, measured); --usd: its "
           "worst case, $%.4f a passage; --yes sends)" % (doc, REASK_ENGINE, suggest_usd(per * max(1, n_again)),
                                                          n_again, rate, rate * n_again, per))
    bk = 'python scripts\\db_backup.py "data\\context.db" "%s\\context_pre_witnessquality_%s.db"' % (
        a.backup_dir.rstrip("\\/"), datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    flag_kinds = {"chatter", "devanagari", "duplicate", "truncated", "iast-echo"}
    fix = []
    if low:   # the qa fails (or the echo, the truncation: both score under 0.2): clear them, and at once ask again
        if rescore:
            fix.append("python scripts\\qa_scan.py --doc %s --write   (first: %d passage(s) have no stored "
                       "translation_qa and %d are scored otherwise now; retranslate.py --below-qa reads the stored "
                       "one)" % (doc, r["qa_unstored"], r["rescored"]))
        fix += ["python scripts\\retranslate.py --doc %s --below-qa %g   (a dry run: about %d passage(s) under %g)"
                % (doc, a.qa_floor, low, a.qa_floor),
                bk + "   (the backup)",
                "python scripts\\retranslate.py --doc %s --below-qa %g --yes   (archived to translation_history and "
                "cleared)" % (doc, a.qa_floor),
                sub]
    elif r["empty_n"] and (names & {"empties", "qa"}):
        fix.append(sub)
    if names & {"chatter", "devanagari", "duplicates", "iast-echo", "truncated"}:
        # what the qa floor does not clear: one passage at a time
        bad = [f for f in r["B"] if set(f["flags"]) & flag_kinds and not (low and f["qa"] < a.qa_floor)]
        if bad:
            f = bad[0]
            fix.append("python scripts\\translate_passages.py --doc %s --only-page %s --only-idx %s --retranslate "
                       "--engine %s --both   (one passage, synchronous: about $%.4f, twice the batch rate; the %d "
                       "flagged are listed in the report, each by the same command)" % (
                           doc, f["page_no"], f["idx"], REASK_ENGINE, 2 * rate, len(bad)))
    if not fix and (("release" in names and not r.get("short")) or ("qa" in names and not r["from_batch"])):
        fix.append("python scripts\\witness_batch.py --doc %s --engine %s   (the plan: what is left without English; "
                   "free)" % (doc, REASK_ENGINE))
    choices = []
    sh = r.get("short")
    if sh and "release" in names:
        cnt = sh["left_out"] + r["empty_n"]
        flags = "".join(" " + x for x in r.get("gate_flags") or [])
        choices = [
            "(a) fill them for the site: python scripts\\witness_batch.py --doc %s --include-elsewhere%s --submit "
            "--usd %d --yes   (%d passage(s), about $%.2f at this text's measured $%.4f a passage; drop --yes to see "
            "its plan first%s)" % (doc, flags, suggest_usd(per * max(1, cnt)), cnt, rate * cnt, rate,
                                   ("; %s: its gate asks for them with --include-elsewhere" % flags.strip())
                                   if flags else ""),
            "(b) release with the gaps: python scripts\\repair_text.py --doc %s --release --force   (the site then "
            "shows those %d verses without English; free)" % (doc, sh["left_out"])]
        why += ("; the release rule needs %.1f English and at most %d can be had: %d passage(s) were left out as "
                "translated elsewhere (TRANSLATED_ELSEWHERE_2026_12_11), short by %d: your choice, (a) or (b)"
                % (sh["need"], sh["reach"], sh["left_out"], sh["short"]))
    if not fix and not (sh and "release" in names):
        fix.append(me + " --show   (read what it flags; no command of the desk mends it)")
    steps = ([hold] if released else []) + fix
    if choices:
        if fix:
            also += ["then " + c for c in choices]
        else:
            steps.append(choices[0])
            also.append(choices[1])
    if released:
        steps.append(again)
    return "fail", "%s: the gate fails: %s" % (doc, why), chain(steps), also


# ---------------------------------------------------------------- the report
def bands_line(labels, counts) -> str:
    return " | ".join("%s %d" % (lab, c) for lab, c in zip(labels, counts))


def summary_lines(r: dict, a) -> list:
    if r["error"]:
        return ["%s: %s" % (r["doc"], r["error"])]
    b, rel = r["batches"], r["release"]
    k = r["from_batch"]
    st = r["register"]
    out = ["%s   (register: %s%s)" % (r["doc"], rel["status"], (", " + rel["at"]) if rel["at"] else "")]
    if r.get("warn"):
        out.append("  WARNING: " + r["warn"])
    out.append("  passages %d; English %d (%.1f%%); batches: %d collected, %d open; the ledger: %s%s" % (
        r["passages"], r["english"], pct(r["english"], r["passages"]), len(b["collected"]), len(b["open"]),
        ", ".join("%s %d" % kv for kv in sorted(b["tally"].items())) or "nothing collected",
        ("; not sent, in English elsewhere: %d" % b["elsewhere"]) if b["elsewhere"] else ""))
    out.append("  read: %s: %d passage(s), English %d (%.1f%%), %s %d%s" % (
        r["method"], r["scope"], r["scope_en"], pct(r["scope_en"], r["scope"]),
        "all English" if a.scope == "all" else "the batch's", k,
        ("; English from before, kept: %d" % r["kept"]) if r["kept"] else ""))
    out.append("  " + next(c["text"] for c in r["checks"] if c["name"] == "release"))
    if r.get("short"):
        sh = r["short"]
        out.append("  the release rule cannot be met by the batch: it needs %.1f English, and at most %d can be had "
                   "while %d passage(s) are left out as translated elsewhere (short by %d): fill them, or release "
                   "with the gaps (NEXT, ALSO)" % (sh["need"], sh["reach"], sh["left_out"], sh["short"]))
    if k:
        out.append("  qa: %s; >= %.2f on %.1f%%; mean %.3f%s" % (
            bands_line(QA_LABELS, r["qa_bands"]), a.qa_floor, pct(r["qa_ok"], k), r["mean_qa"],
            ("; the scorer now differs on %d" % r["rescored"]) if r["rescored"] else ""))
        out.append("  length ratio (English/Sanskrit): %s" % bands_line(RATIO_LABELS, r["ratio_bands"]))
        out.append("  source quality_score: %s" % bands_line(SRC_LABELS, r["src_bands"]))
    e = r["empties"]
    out.append("  empties %d (filtered %d, maybe in an open batch %d, unexplained %d; parked %d, refused on %d "
               "batches or more %d apart); echo %d; "
               "the verse quoted in IAST %d; "
               "Devanagari in %d (over %d%%: %d); chatter %d; truncated %d; duplicates of different Sanskrit %d "
               "(%d group(s)), of the same Sanskrit %d" % (
                   r["empty_n"], len(e["filtered"]), len(e["open"]), len(e["unexplained"]), len(e["parked"]),
                   STUBBORN_AFTER, len(e["refused"]),
                   len(r["echo"]), len(r["quoted"]), r["dev_any"], int(DEV_SHARE * 100), len(r["dev_heavy"]),
                   len(r["chatter"]),
                   len(r["trunc"]), r["dups"]["diff"], r["dups"]["groups"], r["dups"]["same"]))
    if r["causes"] or r["parked_n"]:
        out.append("  the write filters (translate_outcomes.jsonl, %s): %s; parked %d" % (
            BATCH_MARK, ", ".join("%s %d (English now %d)" % (c, v[0], v[1]) for c, v in sorted(r["causes"].items()))
            or "none", r["parked_n"]))
    rv = r["reviews"]
    out.append("  judge-v1 verdicts on this English: %s" % (
        "%d, fidelity mean %.2f, %d at 2 or less" % (rv["n"], rv["mean"], rv["low"]) if rv["n"] else "none yet"))
    key = (r.get("decision") or ("",))[0]
    if key in ("stale", "none"):
        out.append("  GATE: not read: %s" % r["decision"][1].split(": ", 1)[-1])
    else:
        out.append("  GATE: %s" % ("PASS" if all(c["ok"] for c in r["checks"]) else
                                   "FAIL: " + "; ".join(c["text"] for c in r["checks"] if not c["ok"])))
    return out


def spread(xs: list, n: int) -> list:
    if len(xs) <= n:
        return list(xs)
    if n <= 1:
        return [xs[len(xs) // 2]]
    return [xs[round(i * (len(xs) - 1) / (n - 1))] for i in range(n)]


def passage_lines(f: dict, sa: int = 80, en: int = 160) -> list:
    return ["p%s.%s %s qa=%.3f%s ratio=%.2f%s" % (
        f["page_no"], f["idx"], ("[%s]" % f["verse_ref"]) if f.get("verse_ref") else "", f["qa"],
        (" (now %.3f)" % f["qa_now"]) if f["qa_stored"] is not None and abs(float(f["qa_stored"]) - f["qa_now"]) > 0.001
        else "", f["ratio"], (" " + ",".join(f["flags"])) if f["flags"] else ""),
        "  SA: " + one_line(f["cleaned"], sa), "  EN: " + one_line(f["en"], en)]


def samples(r: dict, n: int) -> list:
    out = []
    by = {}
    for f in r["B"]:
        by.setdefault(qa_band(f["qa"]), []).append(f)
    for i, lab in enumerate(QA_LABELS):
        fs = by.get(i) or []
        if not fs:
            continue
        out.append("qa %s: %d passage(s); %d to read" % (lab, len(fs), min(n, len(fs))))
        for f in spread(fs, n):
            out += ["  " + s for s in passage_lines(f)]
    return out


def worst(r: dict, n: int) -> list:
    fs = sorted(r["B"], key=lambda f: (f["qa"], -len(f["flags"]), f["page_no"] or 0, f["idx"] or 0))[:n]
    out = []
    for f in fs:
        out += passage_lines(f)
    return out


def flagged_md(r: dict) -> list:
    out = []
    kinds = (("echo", r["echo"]), ("the verse quoted in IAST", r["quoted"]), ("chatter", r["chatter"]),
             ("Devanagari over %d%%" % int(DEV_SHARE * 100), r["dev_heavy"]), ("truncated", r["trunc"]))
    for name, fs in kinds:
        if not fs:
            continue
        out.append("%s: %d" % (name, len(fs)))
        for f in fs[:LIST_N]:
            out.append("  p%s.%s qa=%.3f%s  EN: %s" % (f["page_no"], f["idx"], f["qa"],
                                                      (" [" + f["chatter"] + "]") if name == "chatter" else "",
                                                      one_line(f["en"], 120)))
    for g in r["dups"]["top"][:LIST_N]:
        out.append("duplicate x%d (different Sanskrit): %s  EN: %s" % (
            len(g), ", ".join("p%s.%s" % (f["page_no"], f["idx"]) for f in g[:8]) + (" ..." if len(g) > 8 else ""),
            one_line(g[0]["en"], 120)))
    e = r["empties"]
    for k in ("refused", "filtered", "open", "unexplained", "parked"):
        if e[k]:
            out.append("empty, %s: %d: %s" % (k, len(e[k]), ", ".join("p%s.%s" % (x["page_no"], x["idx"])
                                                                     for x in e[k][:LIST_N])
                                             + (" ..." if len(e[k]) > LIST_N else "")))
    if out:
        out.append("one passage again (synchronous, about twice the batch rate): python scripts\\translate_passages.py "
                   "--doc %s --only-page P --only-idx I --retranslate --engine %s --both" % (r["doc"], REASK_ENGINE))
    return out


def md_of(rows: list, meta: dict, a) -> str:
    L = ["# Witness quality gate (%s)" % MARK, "",
         "As of %s. Database: `%s`%s (modified %s). Scope: %s. Free and read-only: no API was called." % (
             meta["as_of"], meta["db"], " (immutable)" if a.immutable else "", meta["db_mtime"], a.scope),
         "",
         "The gate: no batch open; the release rule (repair_text.py --release); empties <= %d; echo < %g%%; "
         "qa >= %.2f on >= %g%%; the verse quoted in IAST (%d words in a row) on <= %g%%; chatter <= %d; Devanagari "
         "over %d%% of the English on <= %g%%; truncated <= %g%%; duplicates of different Sanskrit <= %g%%." % (
             a.max_empties, a.max_echo_pct, a.qa_floor, a.qa_share, a.iast_run, a.max_iast_pct, a.max_chatter,
             int(DEV_SHARE * 100), a.max_dev_pct, a.max_trunc_pct, a.max_dup_pct), "",
         "| witness | passages | English | read | %s | qa >= %.2f | echo | empties | verdict |" % (
             "the batch's English" if a.scope == "batch" else "all English", a.qa_floor),
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["error"]:
            L.append("| %s | - | - | - | - | - | - | - | %s |" % (r["doc"], r["error"]))
            continue
        k = r["from_batch"]
        L.append("| %s | %d | %d (%.1f%%) | %d | %d | %s | %d | %d | %s |" % (
            r["doc"], r["passages"], r["english"], pct(r["english"], r["passages"]), r["scope"], k,
            ("%.1f%%" % pct(r["qa_ok"], k)) if k else "-", len(r["echo"]), r["empty_n"], r["decision"][0]))
    for r in rows:
        L += ["", "## %s" % r["doc"], ""]
        L += ["    " + s for s in summary_lines(r, a)]
        if r["error"]:
            continue
        L += ["", "VERDICT: " + r["decision"][1], "", "NEXT: " + r["decision"][2]]
        for x in r["decision"][3]:
            L += ["", "ALSO: " + x]
        j = r["judge"]
        if j:
            L += ["", "ALSO: %s   (dry run, free; --yes: %d verdicts, about $%.3f, %s)" % (
                j["main"]["cmd"], j["n"], j["main"]["est"], j["main"]["src"])]
        fl = flagged_md(r)
        if fl:
            L += ["", "### Flagged", ""] + ["    " + s for s in fl]
        if r["B"]:
            L += ["", "### To read: %d a qa band" % a.sample, ""] + ["    " + s for s in samples(r, a.sample)]
            L += ["", "### The worst %d by qa" % a.worst, ""] + ["    " + s for s in worst(r, a.worst)]
    if meta.get("notes"):
        L += ["", "Notes:", ""] + ["    " + x for x in meta["notes"]]
    L += ["", "---", "", meta["verdict"], "", meta["next"]] + [x for s in meta["also"] for x in ("", s)]
    return "\n".join(L) + "\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp_witness_quality")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="WITNESS_QUALITY_2026_12_12: a free quality gate for the witnesses' batch "
                                             "English before their release (read-only)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--doc", default="", help="one witness (<scan>__w_<site>)")
    g.add_argument("--batches", action="store_true", help="every witness in data\\witness_batches.jsonl")
    ap.add_argument("--scope", choices=("batch", "all"), default="batch",
                    help="batch: the passages its batches answered (default); all: all its English")
    ap.add_argument("--db", default="", help="the database (data\\context.db), opened read-only")
    ap.add_argument("--immutable", action="store_true", help="the database is a backup file: open it immutable")
    ap.add_argument("--root", default=str(ROOT), help="the repository: data\\ is read there, exports\\ written")
    ap.add_argument("--ledger", default="", help="data\\witness_batches.jsonl (its .done files beside it)")
    ap.add_argument("--verdicts", default="", help="the register (data\\source_verdicts.jsonl)")
    ap.add_argument("--outcomes", default="", help="data\\translate_outcomes.jsonl")
    ap.add_argument("--out-dir", default="", help="write witness_quality_<date>.md here, not in exports\\")
    ap.add_argument("--no-write", action="store_true", help="write nothing")
    ap.add_argument("--show", action="store_true", help="print the samples and the worst too")
    ap.add_argument("--sample", type=int, default=SAMPLE_N, help="passages to read a qa band (%d)" % SAMPLE_N)
    ap.add_argument("--worst", type=int, default=WORST_N, help="the worst passages by qa (%d)" % WORST_N)
    ap.add_argument("--qa-floor", type=float, default=QA_FLOOR)
    ap.add_argument("--qa-share", type=float, default=QA_SHARE, help="%% of the batch's English at the floor or above")
    ap.add_argument("--max-empties", type=int, default=MAX_EMPTIES)
    ap.add_argument("--max-echo-pct", type=float, default=MAX_ECHO_PCT)
    ap.add_argument("--max-chatter", type=int, default=MAX_CHATTER)
    ap.add_argument("--max-dev-pct", type=float, default=MAX_DEV_PCT)
    ap.add_argument("--max-trunc-pct", type=float, default=MAX_TRUNC_PCT)
    ap.add_argument("--max-dup-pct", type=float, default=MAX_DUP_PCT)
    ap.add_argument("--iast-run", type=int, default=IAST_RUN, help="words of the IAST in a row: the verse quoted (%d)"
                    % IAST_RUN)
    ap.add_argument("--max-iast-pct", type=float, default=MAX_IAST_PCT)
    ap.add_argument("--judge-engine", default=JUDGE, help="the judge whose command ALSO prints (%s)" % JUDGE)
    ap.add_argument("--judge-n", type=int, default=JUDGE_N, help="verdicts a witness in that command (%d)" % JUDGE_N)
    ap.add_argument("--backup-dir", default=os.environ.get("SA_BACKUP_DIR") or r"D:\backups",
                    help="where the printed backup command puts its copy")
    a = ap.parse_args(argv)
    if a.doc and not DOC_RX.fullmatch(a.doc):
        print("FAIL: --doc <code> (letters, digits, _ and -)")
        return 2
    if not (0.0 < a.qa_floor <= 1.0 and 0.0 < a.qa_share <= 100.0 and a.sample >= 0 and a.worst >= 0
            and a.judge_n >= 1 and a.iast_run >= 2):
        ap.error("--qa-floor in (0, 1], --qa-share in (0, 100], --sample and --worst 0 or more, --judge-n 1 or more, "
                 "--iast-run 2 or more")
    root = Path(a.root).resolve()
    data = root / "data"
    db = str(Path(a.db or data / "context.db").resolve())
    ledger = Path(a.ledger or data / "witness_batches.jsonl")
    verdicts = Path(a.verdicts or os.environ.get("SA_SOURCE_VERDICTS") or data / "source_verdicts.jsonl")
    outcomes = Path(a.outcomes or data / "translate_outcomes.jsonl")
    if not Path(db).exists():
        print("REFUSE: %s not found" % db)
        print("VERDICT: no database")
        print("NEXT: ")
        return 1
    recs, notes = clean_ledger(_jsonl(ledger))
    for x in notes:
        print("  NOTE: " + x)
    docs = [a.doc] if a.doc else ledger_docs(recs)
    if not docs:
        print("VERDICT: no witness in %s: witness_batch.py has sent nothing" % ledger)
        print("NEXT: python scripts\\witness_batch.py --all-adopted   (the plan; free)")
        return 1
    parked_cache = {}

    def parked(prompt):
        if prompt not in parked_cache:
            parked_cache[prompt] = tf.load_parked(outcomes, "en", prompt, PARK_AFTER) if prompt else {}
        return parked_cache[prompt]
    jp, js = judge_constants(HERE / "judge_sample.py")
    wl = {}
    for x in _jsonl(data / "witnesses.jsonl"):   # witness_batch.witnesses: {witness: its scan}
        if isinstance(x.get("witness"), str) and isinstance(x.get("doc"), str) and x["witness"] not in wl:
            wl[x["witness"]] = x["doc"]
    conf = {}
    for x in _jsonl(Path(os.environ.get("SA_WITNESS_CONFIRMED") or data / "witness_confirmed.jsonl")):
        if isinstance(x.get("doc"), str):
            conf[x["doc"]] = x
    ctx = {"recs": recs, "ledger": ledger, "register": register(verdicts), "outcomes": outcomes_of(outcomes),
           "parked": parked, "judge_prices": jp, "judge_since": js, "witnesses": wl, "confirmed": conf}
    try:
        con = sqlite3.connect(_uri(db, a.immutable), uri=True, timeout=10)
    except sqlite3.Error as e:
        print("REFUSE: cannot open %s read-only: %s" % (db, e))
        print("VERDICT: no database")
        print("NEXT: ")
        return 1
    rows = []
    try:
        con.execute("PRAGMA query_only = 1")
        for doc in docs:
            r = measure(con, a, doc, ctx)
            r["decision"] = decide(r, a)
            rows.append(r)
            for s in summary_lines(r, a):
                print(s)
            if not r["error"] and r["B"]:
                if a.show:
                    for s in samples(r, a.sample):
                        print("  " + s)
                    print("  the worst %d by qa:" % a.worst)
                    for s in worst(r, a.worst):
                        print("    " + s)
                else:
                    print("  the worst 3 by qa (--show: %d a band and the worst %d):" % (a.sample, a.worst))
                    for s in worst(r, 3):
                        print("    " + s)
            print("", flush=True)
    finally:
        con.close()
    tally = {}
    for r in rows:
        tally.setdefault(r["decision"][0], []).append(r["doc"])
    order = ("pass", "fail", "pending", "stale", "none", "error")
    words = {"pass": "pass", "fail": "fail", "pending": "wait for an open batch", "stale": "not in this database yet "
             "(it predates the collect)", "none": "not sent by witness_batch.py", "error": "not in the database"}
    verdict = "VERDICT: %s: %d witness(es) read%s: %s" % (
        MARK, len(rows), " (a backup, immutable)" if a.immutable else "",
        "; ".join("%s %d (%s)" % (words[k], len(tally[k]), ", ".join(tally[k])) for k in order if k in tally))
    first = next((r for k in ("pending", "stale", "fail", "pass", "none", "error") for r in rows
                  if r["decision"][0] == k), rows[0])
    nxt = "NEXT: " + first["decision"][2]
    also = []
    for r in rows:
        key, _v, n2, more = r["decision"]
        if r is not first and n2 and n2 != first["decision"][2]:
            also.append("ALSO: %s   (%s: %s)" % (n2, r["doc"], key))
        also += ["ALSO: " + x for x in more]
    for r in rows:
        j = r.get("judge") or {}
        if j:
            also.append("ALSO: %s   (dry run, free; --yes: %d verdict(s), about $%.3f (%s, $%.5f a verdict); or "
                        "--engine %s: about $%.3f; then python scripts\\judge_review.py --doc %s, free)" % (
                            j["main"]["cmd"], j["n"], j["main"]["est"], j["main"]["src"], j["main"]["price"],
                            j["alt"]["engine"], j["alt"]["est"], r["doc"]))
        rv = (r.get("reviews") or {})
        if rv.get("low"):
            also.append("ALSO: python scripts\\retranslate_marked.py --doc %s --engine %s --judge-engine %s --no-hindi"
                        "   (the %d passage(s) the judge marked at fidelity 2 or less; a dry run)" % (
                            r["doc"], REASK_ENGINE, JUDGE_ALT, rv["low"]))
    try:
        mt = datetime.datetime.fromtimestamp(os.path.getmtime(db)).isoformat(timespec="seconds")
    except OSError:
        mt = "?"
    meta = {"as_of": _now(), "db": db, "db_mtime": mt, "verdict": verdict, "next": nxt, "also": also, "notes": notes}
    if not a.no_write:
        out = Path(a.out_dir).resolve() if a.out_dir else root / "exports"
        p = out / ("witness_quality_%s.md" % datetime.date.today().isoformat())
        _write(p, md_of(rows, meta, a))
        print("  wrote %s" % p)
    if a.immutable:
        print("  the database is a backup (%s, modified %s): what it says is as of then" % (db, mt))
    print(verdict)
    print(nxt)
    for s in also:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
