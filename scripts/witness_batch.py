#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
witness_batch.py  (2026-12-11)  WITNESS_BATCH_2026_12_11

The English of the e-text witnesses (<scan>__w_<site>: etext_witness.py, data\\witnesses.jsonl) by Claude Sonnet
through the Message Batches API: half the price of a call, the answers within 24 hours. The owner, 11 Dec: a witness
is translated into English only (no Hindi before its release), by Claude Sonnet, within the Claude credit ($190, to
8 Jan 2027: SA_CLAUDE_CREDIT_* in .env, read by claude_engine.credit()). Nothing else is changed: the synchronous
path (translate_passages.py, the dashboard's Translate) is as it was, MT_ENGINE is not touched, no Hindi is made.

Nothing of the translation is made here a second way; it is imported:
  the passages  as translate_passages.py's English run picks them: no English yet, not noise or front matter, pages
                1 on, should_translate (--min-dev 0.05), clean_for_mt, the parked verses (data\\translate_outcomes.jsonl)
                left out, quality_score under --min-quality (0.35) left out; an answer already in mt_cache is not asked
                again (it is written at --collect, free)
  the prompt    infer_mt._build_system_prompt and _build_user_message (English), with the context translate_passages
                gives (_fetch_context: the English of up to 5 verses before, as the database has it when the batch is
                sent), the IAST aid, the passage's chapter, verse, metre and kind; the request as claude_engine.Client
                makes it (the model, max_tokens infer_mt.ANTHROPIC_MAX_TOKENS, the effort when the engine names one)
  the write     translate_passages.py's English write: the answer cleaned (strip_model_chatter, model_chatter,
                salvage_translation, strip_leading_source_echo, is_source_echo), scored (translation_score,
                score_translation_quality), an English before archived (_archive_previous_translation), the passage's
                columns and passages_fts (_update_fts), mt_cache (infer_mt._cache_insert_many), an empty or salvaged
                answer logged (_log_outcome)
  the meter     claude_engine.meter(..., batch=True): usage_log, kind translation, so the credit counts every answer

  python scripts\\witness_batch.py --doc smriti_18yama_smriti__w_gretil          the plan (free, read-only)
  python scripts\\witness_batch.py --all-adopted                                every witness: its gate and plan
  python scripts\\witness_batch.py --doc X --submit --usd 5                      what would be sent (nothing sent)
  python scripts\\witness_batch.py --doc X --submit --usd 5 --yes                sent; data\\witness_batches.jsonl
  python scripts\\witness_batch.py --status                                     the batches open, the credit
  python scripts\\witness_batch.py --collect                                    the ended batches; nothing written
  python scripts\\witness_batch.py --collect --yes                              their English written (a backup first)
  python scripts\\witness_batch.py --forget msgbatch_X                         close a batch in the ledger (abandoned)
  python scripts\\witness_batch.py --record msgbatch_X --set H                 a pending submission's batch, recorded
  python scripts\\witness_batch.py --db D:\\backups\\context_20261211.db --immutable --all-adopted   (a backup)

The gate: a witness is sent only when its name has __w_, data\\witnesses.jsonl lists it and the database has it; it
is not B. C. Law's book (never); the register (data\\source_verdicts.jsonl, its latest record) does not hold it
(withdrawn, set aside); and you confirmed "adopt" for it (data\\witness_confirmed.jsonl, which witness_first.py
--confirm appends to: the latest line of a scan wins, and it must name this witness; null is unconfirmed; no file is
nothing confirmed), or the register says you released it, or --doc <it> --force-undecided (a warning; never with
--all-adopted). witness_first.py's measures (data\\witness_decisions.json) only word the plan: a witness measured
"none" (no scan to compare) still waits for your --confirm <it> --as adopt. One translation per text
(GRETIL_FIRST_P0_2026_12_11, translate_passages.py's rule, applied here and not through its main()): while its scan
has English, only your "adopt" (or --both) lets it through.
One translation per passage (TRANSLATED_ELSEWHERE_2026_12_11, the owner, 11 Dec), the default: the passages that
scripts\\elsewhere.py finds in a full English elsewhere on the desk (another text, the witness's own scan, the
scholarly English), and those inside a span so translated, are left out of the plan, the batch and its costs, a line
for each other text saying how many and where (python scripts\\elsewhere.py --doc <it> --list: each one). --doc
<witness> then sends the rest without the text-level rule (its scan's English, your "adopt"), with a WARNING when you
have not confirmed it, and the ledger says so ("confirmed", "measured"); unless its scan has English on 80% of it or
more and more than 2% of the witness is not explained: the matching is then in doubt and the text-level rule holds.
Measured on 11 Dec: 91-100% of the passages known to be translated elsewhere are found; what is not found is sent
again. --all-adopted is as it was (the witnesses you confirmed or released). --include-elsewhere (or
SA_INCLUDE_ELSEWHERE=1) restores the text-level rule exactly as it was and sends every passage; --include-from <doc>
lets one text's English not count (another work's verses translated again here). The map is kept in
data\\elsewhere\\<doc>.json while the database's time and size are unchanged (--fresh: found again; a backup,
--immutable, keeps none); with --both the witness's own scan and its other witnesses do not count as elsewhere. A map
that cannot be made: the plan says so and --submit refuses. The other guards are as they were: the credit and its
reserve, the lock, the ledger, the register's hold, B. C. Law's book, English only.
The money: the estimate (input and output tokens a passage, fitted on this database's usage_log rows of the model,
kind translation, against the passages' length; an upper bound for a batch, whose requests carry no more context
than the synchronous run's) is counted at its most (with the cache on: no cache hit at all, every request writing
it) against --usd, and against the credit left less the batches sent and not collected (and the submissions whose
batch id was not recorded) less --reserve ($15). None is sent within 2 days of the credit's end. At most 10,000
requests a batch (more: several batches).
The cache: the fixed part of the system prompt (infer_mt's English principles) is one block with cache_control
{"type": "ephemeral", "ttl": "1h"} when it is long enough to be cached (CACHE_MIN_TOKENS); the passage's own context
line is a second block. --cache 5m or off.
No batch twice: the create is not retried (max_retries=0); a "submitting" line (its request set's hash) goes into
the ledger before it and the batch id after. A create that got no answer leaves the "submitting" line alone, and the
next --submit of that witness refuses until --status settles it: it reads Anthropic's batches, newest first and page
after page, back to the oldest pending line; a batch the ledger does not have, with as many requests, made within 10
minutes after the line (or 2 before: the clocks), may be it: --record <batch> --set <set> (refused for any other);
--forget <set> is advised only when the listing went back past the line and found none.
--forget <batch> closes an open batch in the ledger (abandoned: its room and its witness are free again; it is not
cancelled at Anthropic). data\\witness_batch.lock (stale after 6 hours) keeps two runs of --submit, --collect,
--forget and --record apart.
--collect refuses while another writer runs (the dashboard's database writers, as repair_text.writers_running sees
them; a translate_passages.py run that wrote data\\translation_progress.json in the last 30 minutes) and prints the
backup to take first (db_backup.py, of the --db given); it does not take it. Each answer is written, then marked in
data\\witness_batches\\<batch>.done, then metered: a run stopped anywhere never meters an answer twice. One batch's
error does not stop the others. An errored, expired or cut-off request is listed and left without English: a later
--submit asks it again. A passage that has English by then keeps it.
The last lines are VERDICT:, NEXT: and ALSO:, as the desk's other scripts print them.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import time
import types
from pathlib import Path

MARK = "WITNESS_BATCH_2026_12_11"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import claude_engine as ce          # noqa: E402  Client.request, meter, price, prices_of, credit, credit_line, text_of
import infer_mt as mt               # noqa: E402  _build_system_prompt, _build_user_message, _cache_lookup, ...
import translate_passages as tp     # noqa: E402  _fetch_context, _archive_previous_translation, _update_fts, ...
from normalize_text import normalize_sanskrit   # noqa: E402
from text_filters import (should_translate, clean_for_mt, salvage_translation,   # noqa: E402
                          strip_leading_source_echo, is_source_echo, score_translation_quality,
                          load_parked, strip_model_chatter, model_chatter)

# ---------------------------------------------------------------- the rules (each a constant; most a flag)
LANG = "en"                          # English only, always (the owner, 11 Dec): there is no --lang
ENGINE = "anthropic:claude-sonnet-5-5"
RESERVE_USD = 15.0                   # kept back from the credit (--reserve)
MAX_REQUESTS = 10000                 # requests in one batch; more are split
CACHE_MIN_TOKENS = {"claude-sonnet-5-5": 512}   # the shortest prompt Claude Sonnet 5.5 caches (platform.claude.com
CACHE_MIN_DEFAULT = 1024             # /docs/en/build-with-claude/prompt-caching, read 11 Dec 2026; Sonnet 5, 4.x: 1024)
CHARS_PER_TOKEN = 4.0                # the fixed prompt's tokens, estimated from its characters (English: ~4 a token)
CACHE_WRITE = {"1h": 2.0, "5m": 1.25}   # a cache write, times the input price (the same page); a read: 0.1
CACHE_READ = 0.1
CACHE_HITS = (0.9, 0.5)              # the shares of cache hits the plan prices (a batch's hits are not promised)
MIN_QUALITY = 0.35                   # as translate_passages.py
MIN_DEV = 0.05                       # as translate_passages.py
PARK_AFTER = 2                       # as translate_passages.py
FIT_SINCE = "2026-10-15"             # usage_log rows of the model from this day (Claude's first run, 15 Oct)
FIT_MIN_CALLS = 20                   # a text with fewer calls is not used in the fit
FIT_CAP = 1000                       # a text's weight in the fit: its calls, at most this many
FIT_MIN_TEXTS = 3
FALLBACK_TOKENS = (1565.0, 218.0)    # input, output a passage: the Astadhyayi and Manu witnesses, 8-9 Dec, 6,433
                                     # calls, $0.0053 a passage (docs\\GRETIL_FIRST_2026-12-11.md)
BATCH_DAYS = 2                       # no batch is sent when the credit ends within this many days (24 h to run)
MATCH_AFTER_S = 600                  # a pending submission's batch is made within 10 minutes after its line ...
CLOCK_SKEW_S = 120                   # ... or up to 2 minutes before it (this PC's clock may run ahead)
LIST_MAX = 2000                      # --status reads at most this many of Anthropic's batches
LOCK_STALE_H = 6                     # data\\witness_batch.lock older than this: a run that died
WRITER_FRESH_MIN = 30                # translate_passages.py's progress file younger than this: a writer runs
BCLAW = re.compile(r"(?i)law[_ .-]?1926|b[_ .-]?c[_ .-]?law|ancient[_ .-]?indian[_ .-]?tribes")   # never
DASHBOARD = os.environ.get("SA_DASHBOARD_URL") or "http://127.0.0.1:5057"
SDK = None                           # the anthropic module (None: imported by claude_engine.Client); the tests' fake


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _uri(db: str, immutable: bool) -> str:
    return Path(db).resolve().as_uri() + ("?mode=ro&immutable=1" if immutable else "?mode=ro")


def _jsonl(path: Path) -> list:
    out = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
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


# ---------------------------------------------------------------- which texts
def witnesses(root: Path) -> dict:
    """{witness: its scan} of data/witnesses.jsonl, in its order."""
    out = {}
    for r in _jsonl(Path(root) / "data" / "witnesses.jsonl"):
        w, d = str(r.get("witness") or ""), str(r.get("doc") or "")
        if w and d and w not in out:
            out[w] = d
    return out


def decisions(path: Path) -> dict:
    """{witness: measured key} of witness_first.py's data/witness_decisions.json ("texts": adopt, scan, unsure or
    none); a file missing or unreadable: none. Only "none" (the scan has no passages) is used: a measure is not a
    decision."""
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8")).get("texts") or []
    except (OSError, ValueError, AttributeError):
        return {}
    return {str(r["witness"]): str(r.get("key") or "") for r in rows if isinstance(r, dict) and r.get("witness")}


def confirmed(path: Path) -> dict:
    """{scan: its latest line} of data/witness_confirmed.jsonl, the owner's confirmations that witness_first.py
    appends ({"doc": scan, "witness": w, "key": "adopt" | "scan" | null, "at", "by": "owner"}): the latest line of a
    scan wins; null is unconfirmed; a missing file: nothing is confirmed."""
    out = {}
    for r in _jsonl(path):
        if r.get("doc"):
            out[str(r["doc"])] = r
    return out


def confirmed_key(conf: dict, scan: str, wit: str) -> str:
    """The owner's confirmed key for this witness: its scan's latest line, when it names this witness; else ""."""
    r = conf.get(scan) or {}
    return str(r.get("key") or "") if r.get("witness") == wit else ""


def counts(con, code: str) -> tuple:
    """(passages in scope, of them with English): noise and front matter left out, as translate_passages."""
    r = con.execute("SELECT COUNT(*), SUM(CASE WHEN TRIM(COALESCE(p.translation,'')) <> '' THEN 1 ELSE 0 END) FROM "
                    "passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ? AND COALESCE(p.text_type,'mula') NOT "
                    "IN ('noise','frontmatter')", (code,)).fetchone()
    return int(r[0] or 0), int(r[1] or 0)


def unconfirmed(wit: str, mkey: str) -> str:
    """What the plan says of a witness the owner has not confirmed, and the command that would let it through."""
    if mkey == "none":
        return ("not confirmed by you; measured: nothing to compare (no scan); to send it: python scripts\\witness_first.py "
                "--confirm %s --as adopt" % wit)
    if mkey == "adopt":
        return "not confirmed by you; measured: adopt; to send it: python scripts\\witness_first.py --confirm %s" % wit
    if mkey in ("scan", "unsure"):
        return ("not confirmed by you; measured: %s; read it first: python scripts\\witness_first.py --doc %s --show 20"
                % (mkey, wit))
    return "not confirmed by you; not measured yet: python scripts\\witness_first.py --doc %s" % wit


def gate(con, wit: str, wl: dict, dec: dict, conf: dict, a) -> dict:
    """{ok, why, warn}: may this witness be sent? Only when you confirmed "adopt" for it (conf: data/witness_confirmed.jsonl),
    or the register says you released it, or --doc <it> --force-undecided (a warning; never with --all-adopted). dec:
    witness_first.py's measures (data/witness_decisions.json), for the wording only."""
    no = lambda why: {"ok": False, "why": why, "warn": ""}
    if BCLAW.search(wit) or BCLAW.search(wl.get(wit, "")):
        return no("B. C. Law's book: never translated here")
    if "__w_" not in wit or wit not in wl:
        return no("not an e-text witness (a witness's name has __w_ and data\\witnesses.jsonl lists it)")
    if not con.execute("SELECT 1 FROM docs WHERE code = ?", (wit,)).fetchone():
        return no("not in the database")
    held = tp._hold_message(wit)
    if held:
        st = tp._source_state(wit) or {}
        return no("the register holds it: %s (%s)" % (st.get("status"), str(st.get("at") or "?")[:16]))
    scan = wl[wit]
    sn, sen = counts(con, scan)
    ckey = confirmed_key(conf, scan, wit)
    mkey = dec.get(wit, "")
    status = str((tp._source_state(wit) or {}).get("status") or "")
    if ckey == "scan":
        return no("confirmed by you: the scan %s stays the base" % scan)
    per_passage = passage_rule(a) and getattr(a, "doc", "") == wit   # TRANSLATED_ELSEWHERE_2026_12_11
    if sen and ckey != "adopt" and not a.both and not per_passage:
        return no("one translation per text: its scan %s has English on %d passages; %s"
                  % (scan, sen, unconfirmed(wit, mkey)))
    if ckey == "adopt":
        return {"ok": True, "why": "confirmed by you: adopt", "warn": ""}
    if status == "released":
        return {"ok": True, "why": "released by you (the register: released); not confirmed in witness_confirmed.jsonl",
                "warn": ""}
    if per_passage:   # one translation per passage: what is in English elsewhere is left out (the plan says it)
        return {"ok": True, "why": "one translation per passage: what is in English elsewhere on the desk%s is left "
                "out, the rest sent (--include-elsewhere: the text-level rule)" % (
                    (", its scan %s's %d passages among it," % (scan, sen)) if sen else ""), "warn": "",
                "per_passage": True, "confirmed": ckey == "adopt", "measured": mkey or "not measured",
                "note": "WARNING: %s is not confirmed by you (measured: %s); sent by the passage rule: %s" % (
                    wit, mkey or "not measured", unconfirmed(wit, mkey))}
    if a.force_undecided and getattr(a, "doc", "") == wit:
        return {"ok": True, "why": "not confirmed by you",
                "warn": "WARNING: --force-undecided: %s is not confirmed by you; sent all the same" % wit}
    if not sn:   # its scan is not in the database: only your confirmation (another copy of the work may have English)
        return no("not confirmed by you; its scan %s is not in the database; to send it: python scripts\\witness_first.py "
                  "--confirm %s --as adopt" % (scan, wit))
    return no("%s; or: python scripts\\witness_batch.py --doc %s --force-undecided" % (unconfirmed(wit, mkey), wit))


# ---------------------------------------------------------------- which passages (translate_passages.py's English run)
def todo_of(con, doc: str, a, parked: dict) -> tuple:
    """([passage], {why skipped: n}) as translate_passages.py --doc <doc> picks them for English."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    names = [c for c in ("verse_ref", "chapter", "chandas", "text_type", "iast", "quality_score") if c in cols]
    extra = "".join(", p." + c for c in names)
    rows = con.execute("SELECT p.rowid, p.page_no, p.idx, p.text%s FROM passages p JOIN docs d ON d.id = p.doc_id "
                       "WHERE d.code = ? AND COALESCE(TRIM(p.translation),'') = '' AND p.page_no BETWEEN 1 AND 999999 "
                       "AND COALESCE(p.text_type, 'mula') NOT IN ('noise', 'frontmatter') ORDER BY p.page_no, p.idx"
                       % extra, (doc,)).fetchall()
    out, skipped = [], {"not_sanskrit": 0, "empty": 0, "parked": 0, "quality": 0}
    for r in rows:
        m = dict(zip(names, r[4:]))
        normed = normalize_sanskrit(r[3] or "")
        if not a.no_skip and not should_translate(normed, min_dev=MIN_DEV):
            skipped["not_sanskrit"] += 1
            continue
        cleaned = clean_for_mt(normed)
        if not cleaned:
            skipped["empty"] += 1
            continue
        if parked and (r[0], cleaned[:2000]) in parked:
            skipped["parked"] += 1
            continue
        q = float(m.get("quality_score") or 0.0)
        if a.min_quality > 0.0 and 0.0 < q < a.min_quality:
            skipped["quality"] += 1
            continue
        out.append({"id": int(r[0]), "page": r[1], "idx": r[2], "text": r[3] or "", "cleaned": cleaned,
                    "verse_ref": m.get("verse_ref"), "chapter": m.get("chapter"), "chandas": m.get("chandas"),
                    "text_type": m.get("text_type"), "iast": m.get("iast") or "", "quality": q})
    return out, skipped


def text_hash(text: str) -> str:
    """The passage's stored text (passages.text), hashed: it changes when the text is ingested again, not when a
    release changes clean_for_mt between --submit and --collect."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:10]


def cid_of(item: dict) -> str:
    """The request's custom_id: the passage's id and its text's hash (^[a-zA-Z0-9_-]{1,64}$)."""
    return "p%d_%s" % (item["id"], text_hash(item["text"]))


def parse_cid(cid: str):
    m = re.match(r"^p(\d+)_([0-9a-f]{10})$", str(cid or ""))
    return (int(m.group(1)), m.group(2)) if m else (None, None)


# ---------------------------------------------------------------- the money
def fit(con, model: str) -> dict:
    """Input and output tokens a passage as a + b x its characters, fitted (weighted least squares) on this database's
    usage_log rows of the model (kind translation, ok, from FIT_SINCE), a text's average against the average length of
    its passages that model translated. Too few texts: FALLBACK_TOKENS."""
    eng = ce.PREFIX + model
    out = {"a": FALLBACK_TOKENS[0], "b": 0.0, "c": FALLBACK_TOKENS[1], "d": 0.0, "texts": 0, "calls": 0,
           "source": "the constant FALLBACK_TOKENS (the Astadhyayi and Manu witnesses, 8-9 Dec)", "witness": None}
    try:
        per = con.execute("SELECT doc, COUNT(*), AVG(in_tokens), AVG(out_tokens), AVG(cost_usd) FROM usage_log WHERE "
                          "engine = ? AND kind = 'translation' AND ok = 1 AND ts >= ? AND COALESCE(in_tokens, 0) > 0 "
                          "GROUP BY doc HAVING COUNT(*) >= ?", (eng, FIT_SINCE, FIT_MIN_CALLS)).fetchall()
    except sqlite3.Error:
        return out
    pts = []
    for doc, n, i, o, _c in per:
        L = con.execute("SELECT AVG(LENGTH(p.text)) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ? "
                        "AND p.engine LIKE ?", (doc, eng + "%")).fetchone()[0]
        if L:
            pts.append((float(L), min(int(n), FIT_CAP), float(i), float(o), str(doc), int(n)))
    w_ = [p for p in pts if "__w_" in p[4]]
    if w_:
        n = sum(p[5] for p in w_)
        out["witness"] = {"texts": len(w_), "calls": n, "in": sum(p[2] * p[5] for p in w_) / n,
                          "out": sum(p[3] * p[5] for p in w_) / n}
    if len(pts) < FIT_MIN_TEXTS:
        return out
    sw = float(sum(p[1] for p in pts))
    mx = sum(p[1] * p[0] for p in pts) / sw
    var = sum(p[1] * (p[0] - mx) ** 2 for p in pts)
    if var <= 0:
        return out
    res = {}
    for k, j in (("in", 2), ("out", 3)):
        my = sum(p[1] * p[j] for p in pts) / sw
        b = sum(p[1] * (p[0] - mx) * (p[j] - my) for p in pts) / var
        res[k] = (my - b * mx, b)
    if res["in"][1] < 0 or res["out"][1] < 0 or res["in"][0] <= 0:
        return out
    out.update(a=res["in"][0], b=res["in"][1], c=res["out"][0], d=res["out"][1], texts=len(pts),
               calls=sum(p[5] for p in pts), source="fitted on %d texts' %d calls of %s in usage_log (kind "
               "translation, from %s)" % (len(pts), sum(p[5] for p in pts), eng, FIT_SINCE))
    return out


def tokens_of(f: dict, chars: int) -> tuple:
    return max(1.0, f["a"] + f["b"] * chars), max(1.0, f["c"] + f["d"] * chars)


def fixed_tokens() -> int:
    """The fixed part of the system prompt (infer_mt's English principles), in tokens, estimated."""
    return int(len(mt._SYSTEM_PROMPT_BASE) / CHARS_PER_TOKEN)


def cache_min(model: str) -> int:
    return CACHE_MIN_TOKENS.get(model, CACHE_MIN_DEFAULT)


def cost_of(items: list, f: dict, model: str, cache: str = "off", hits: float = 0.0, batch: bool = True) -> float:
    """$ of the items at the model's prices (claude_engine.prices_of): the Batch API halves it; the cache, at a share
    of hits, prices the fixed part of the prompt as cache reads and writes instead of input."""
    p = ce.prices_of(model)
    S = fixed_tokens() if cache != "off" else 0
    tot = 0.0
    for it in items:
        i, o = tokens_of(f, len(it["text"]))
        s = min(S, i)
        tot += ((i - s) * p[0] + s * p[0] * (hits * CACHE_READ + (1 - hits) * CACHE_WRITE.get(cache, 1.0))
                + o * p[1]) / 1e6
    return tot * (0.5 if batch else 1.0)


def break_even(cache: str) -> float:
    w = CACHE_WRITE.get(cache, 1.0)
    return (w - 1.0) / (w - CACHE_READ) if w > 1.0 else 0.0


# ---------------------------------------------------------------- the requests
def system_blocks(system: str, cache: str):
    """The system prompt as sent: the string itself (no cache); else the fixed principles as one block with
    cache_control and the passage's context line as a second block (the same words)."""
    if cache == "off":
        return system
    cc = {"type": "ephemeral", "ttl": cache}
    base = mt._SYSTEM_PROMPT_BASE
    if system.startswith(base):
        rest = system[len(base):].strip()
        blocks = [{"type": "text", "text": base, "cache_control": cc}]
        if rest:
            blocks.append({"type": "text", "text": rest})
        return blocks
    return [{"type": "text", "text": system, "cache_control": cc}]


def request_of(con, doc: str, category, item: dict, model: str, effort, max_tokens: int, cache: str,
               has_english: bool) -> dict:
    """One request of the batch: infer_mt's English system prompt and user message, with translate_passages's
    context (the English before it, as the database has it now), as claude_engine.Client.request makes it."""
    ctx = tp._fetch_context(con, doc, item["page"], item["idx"], n=tp.CONTEXT_WINDOW) if has_english else []
    system = mt._build_system_prompt(doc_code=doc, category=category, chapter=item["chapter"],
                                     verse_ref=item["verse_ref"], chandas=item["chandas"],
                                     text_type=item["text_type"], tgt=LANG)
    user = mt._build_user_message(item["cleaned"], item["iast"] or "", ctx or None, None).strip()
    params = ce.Client.request(types.SimpleNamespace(model=model, effort=effort), system, user, max_tokens)
    params["system"] = system_blocks(system, cache)
    return {"custom_id": cid_of(item), "params": params}


def client_of(model: str, effort):
    """claude_engine.Client (the key from the environment or .env, never printed); RuntimeError without it."""
    return ce.Client(model, effort, sdk=SDK)


# ---------------------------------------------------------------- the ledger: data/witness_batches.jsonl
def ledger_add(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def set_hash(reqs) -> str:
    """A request set's hash: its custom_ids, sorted."""
    cids = sorted(r["custom_id"] if isinstance(r, dict) else str(r) for r in reqs)
    return hashlib.sha256("\n".join(cids).encode("ascii")).hexdigest()[:16]


def open_batches(recs: list) -> list:
    """The batches sent (a "submitted" line) and neither collected nor forgotten (--forget: "abandoned")."""
    closed = {r.get("batch_id") for r in recs if r.get("event") in ("collected", "abandoned") and r.get("batch_id")}
    return [r for r in recs if r.get("event") == "submitted" and r.get("batch_id") not in closed]


def pending(recs: list) -> list:
    """The "submitting" lines whose batch id was never recorded (the create may have reached Anthropic, or not), not
    refused by it ("failed") and not forgotten ("abandoned")."""
    shut = {r.get("set") for r in recs if r.get("event") in ("submitted", "failed", "abandoned") and r.get("set")}
    return [r for r in recs if r.get("event") == "submitting" and r.get("set") not in shut]


def done_path(ledger: Path, batch_id: str) -> Path:
    return ledger.parent / "witness_batches" / (re.sub(r"[^A-Za-z0-9_-]", "_", batch_id) + ".done")


def lock_path(root: Path) -> Path:
    return Path(root) / "data" / "witness_batch.lock"


def lock_age(p: Path) -> tuple:
    """(the holder, its age in seconds): its "at", or the file's mtime when it is empty or does not read."""
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(old, dict):
            raise ValueError("not an object")
        return old, (datetime.datetime.now() - datetime.datetime.fromisoformat(str(old.get("at")))).total_seconds()
    except (OSError, ValueError, TypeError):
        try:
            return {"at": "?", "what": "unreadable"}, time.time() - os.path.getmtime(str(p))
        except OSError:
            return {"at": "?", "what": "gone"}, 0.0


def take_lock(root: Path, what: str):
    """data/witness_batch.lock around --submit, --collect, --forget and --record (as repair_auto.py's lock), made with
    O_EXCL: (its path, {}) when taken; (None, its holder) when another run holds it. A lock older than LOCK_STALE_H
    hours (by its "at", or by the file's time when it is empty or does not read) is removed and made again with O_EXCL;
    when that fails (another run took it meanwhile), this one refuses."""
    p = lock_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"pid": os.getpid(), "at": _now(), "what": what, "mark": MARK})

    def create():
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
    try:
        create()
        return p, {}
    except FileExistsError:
        pass
    old, age = lock_age(p)
    if age < LOCK_STALE_H * 3600:
        return None, old
    try:
        p.unlink()   # stale: a run that died
    except FileNotFoundError:
        pass
    except OSError:
        return None, old
    try:
        create()
        return p, {}
    except FileExistsError:   # another run took it between the removal and this
        return None, lock_age(p)[0]


def free_lock(p) -> None:
    try:
        if p:
            p.unlink()
    except OSError:
        pass


def lock_refusal(old: dict, nxt: str) -> int:
    print("REFUSE: another witness_batch.py run holds data\\witness_batch.lock (%s, pid %s, since %s); it is stale "
          "after %d hours" % (old.get("what"), old.get("pid"), old.get("at"), LOCK_STALE_H))
    print("VERDICT: not now: another run of this script")
    print("NEXT: " + nxt)
    return 1


# ---------------------------------------------------------------- another writer?
def writers(root: Path, doc: str = "", jobs=None) -> tuple:
    """([what writes the database now], note): the dashboard's database writers (repair_text.writers_running: every
    job but an OCR, queued ones too) and a translate_passages.py run whose data/translation_progress.json says running
    or paused and is younger than WRITER_FRESH_MIN minutes."""
    busy, note = [], ""
    try:
        import repair_text as rt
        w = rt.writers_running(False, doc, jobs)
    except Exception as e:   # the dashboard's answer cannot be read
        w, note = None, "(%s: %s)" % (type(e).__name__, e)
    if w is None:
        note = ("the dashboard did not answer (%s/api/jobs/running): its jobs were not seen %s" % (DASHBOARD, note)).strip()
    else:
        busy += ["the dashboard's job %s %s (%s)" % (j.get("kind"), j.get("doc"), j.get("state") or "?") for j in w]
    p = Path(root) / "data" / "translation_progress.json"
    try:
        pr = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pr = {}
    if isinstance(pr, dict) and pr.get("status") in ("running", "paused"):
        try:
            t = datetime.datetime.fromisoformat(str(pr.get("updated_at")))
            age = (datetime.datetime.now(t.tzinfo) - t).total_seconds() / 60.0 if t.tzinfo else \
                (datetime.datetime.now() - t).total_seconds() / 60.0
        except (TypeError, ValueError):
            age = 0.0
        if age < WRITER_FRESH_MIN:
            busy.append("translate_passages.py on %s (data\\translation_progress.json: %s, %.0f min ago)"
                        % (pr.get("doc"), pr.get("status"), max(0.0, age)))
    return busy, note


def backup_cmd(a) -> str:
    """db_backup.py's command for the database this run was given (--db), into --backup-dir."""
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return 'python scripts\\db_backup.py "%s" "%s\\context_pre_witnessbatch_%s.db"' % (
        a.db_given or "data\\context.db", a.backup_dir.rstrip("\\/"), stamp)


# ---------------------------------------------------------------- the write (translate_passages.py's English write)
def write_english(con, item: dict, raw: str, engine: str, ver: str, doc: str) -> str:
    """translate_passages.py's English write for one answer (its lines KEEP_ON_EMPTY_2026_10_19 and LEAK_GUARD_2026_10_19,
    the same filters in the same order, the same columns, its _archive_previous_translation and _update_fts). The
    outcome: written, or empty:<cause>, or kept (the English it had is kept)."""
    rowid, cleaned = item["id"], item["cleaned"]
    tag = "p%s.%s" % (item.get("page"), item.get("idx"))
    translation = raw or ""
    empty_why = None if translation else "model-empty"
    if translation:
        _unchat, _what = strip_model_chatter(translation)
        if _what:
            print("  [UNCHATTER] %s: dropped the model's %s" % (tag, _what))
            translation = _unchat
        _chat = model_chatter(translation)
        if _chat:
            print("  [SKIP-CHATTER] %s: %r" % (tag, _chat))
            translation, empty_why = "", "chatter-filter"
    tr_score = tr_qa = None
    if translation:
        salvaged = salvage_translation(translation, lang=LANG)
        if salvaged != translation:
            if salvaged:
                print("  [SALVAGE] %s: kept faithful part, dropped OCR caveat" % tag)
            else:
                print("  [SKIP-JUNK] %s: %r" % (tag, translation[:60]))
                empty_why = "refusal-filter"
            translation = salvaged
        if translation:
            _unq = strip_leading_source_echo(cleaned, translation, LANG)
            if _unq != translation:
                print("  [UNQUOTE] %s: dropped the repeated source line(s)" % tag)
                translation = _unq
        if translation and is_source_echo(cleaned, translation, LANG):
            print("  [SKIP-ECHO] %s: source echoed, not translated" % tag)
            translation, empty_why = "", "echo-filter"
        if translation:
            ratio = len(translation) / max(1, len(cleaned))
            tr_score = round(min(1.0, max(0.0, ratio / 5.0)), 3)
            tr_qa = score_translation_quality(cleaned, translation, lang=LANG)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    cur = con.cursor()
    _prev = con.execute("SELECT translation FROM passages WHERE rowid=?", (rowid,)).fetchone()
    _prev = (_prev[0] or "") if _prev else ""
    _keep = not translation and bool(_prev.strip()) and not model_chatter(_prev)
    if translation:
        tp._archive_previous_translation(con, cur, rowid)
    elif _prev.strip() and not _keep:
        tp._archive_previous_translation(con, cur, rowid, reason="chatter-dropped")
        print("  [DROPPED] %s: its English was the model's words; archived to translation_history" % tag)
    if not _keep:
        parts = ["translation=?", "mt_prompt_version=?", "translated_at=?", "translation_qa=?"]
        vals = [translation, ver if translation else None, now_iso if translation else None, tr_qa]
        if "engine" in cols and engine:
            parts.append("engine=?")
            vals.append(engine)
        if "translation_score" in cols and tr_score is not None:
            parts.append("translation_score=?")
            vals.append(tr_score)
        vals.append(rowid)
        cur.execute("UPDATE passages SET %s WHERE rowid=?" % ", ".join(parts), vals)
        tp._update_fts(cur, rowid, cleaned, item.get("iast") or "", translation or "")
    con.commit()
    if translation:
        if translation != raw:
            tp._log_outcome({"doc": doc, "lang": LANG, "passage_id": rowid, "page": item.get("page"),
                             "idx": item.get("idx"), "quality": item.get("quality"), "cause": "salvaged",
                             "kept": translation, "prompt": ver, "raw": raw, "source": cleaned[:2000], "by": MARK})
        return "written"
    why = empty_why or "model-empty"
    tp._log_outcome({"doc": doc, "lang": LANG, "passage_id": rowid, "page": item.get("page"), "idx": item.get("idx"),
                     "quality": item.get("quality"), "cause": why, "prompt": ver, "raw": raw,
                     "source": cleaned[:2000], "by": MARK})
    return "kept" if _keep else "empty:" + why


def item_of(con, rowid: int):
    """The passage as the batch saw it, read again: (doc code, item) or (None, None) when it is gone."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    names = [c for c in ("verse_ref", "chapter", "chandas", "text_type", "iast", "quality_score") if c in cols]
    r = con.execute("SELECT d.code, p.page_no, p.idx, p.text, p.translation%s FROM passages p JOIN docs d ON "
                    "d.id = p.doc_id WHERE p.rowid = ?" % "".join(", p." + c for c in names), (rowid,)).fetchone()
    if not r:
        return None, None
    m = dict(zip(names, r[5:]))
    cleaned = clean_for_mt(normalize_sanskrit(r[3] or ""))
    return r[0], {"id": rowid, "page": r[1], "idx": r[2], "text": r[3] or "", "cleaned": cleaned,
                  "translation": r[4] or "", "iast": m.get("iast") or "", "quality": float(m.get("quality_score") or 0)}


@contextlib.contextmanager
def priced_1h():
    """claude_engine.price() prices every cache write at the 5-minute rate (1.25 times the input); a 1-hour write is
    billed at twice the input. While the results are metered, this process's claude_engine.price adds the difference
    for the usage's cache_creation.ephemeral_1h_input_tokens, so the credit never counts less than was billed.
    claude_engine.py is not changed; one that prices them itself (CACHE_1H_WRITE) is left as it is."""
    orig = ce.price
    if getattr(ce, "CACHE_1H_WRITE", None) is not None or getattr(orig, "_wb_1h", False):
        yield
        return

    def price(model, usage, batch=False):
        cost = orig(model, usage, batch)
        h1 = int(ce._get(ce._get(usage, "cache_creation"), "ephemeral_1h_input_tokens") or 0)
        if h1:
            p = ce.prices_of(model)
            cost += h1 * (CACHE_WRITE["1h"] * p[0] - p[2]) / 1e6 * (0.5 if batch else 1.0)
        return cost
    price._wb_1h = True
    ce.price = price
    try:
        yield
    finally:
        ce.price = orig


# ---------------------------------------------------------------- the plan (free, read-only)
def passage_rule(a) -> bool:
    """TRANSLATED_ELSEWHERE_2026_12_11: one translation per passage, the default; --include-elsewhere or
    SA_INCLUDE_ELSEWHERE=1 restore the text-level rule as it was."""
    return not getattr(a, "include_elsewhere", False) and \
        os.environ.get("SA_INCLUDE_ELSEWHERE", "").strip().lower() not in ("1", "true", "yes")


def elsewhere_maps(a, con, docs: list) -> dict:
    """TRANSLATED_ELSEWHERE_2026_12_11: {witness: elsewhere.py's map of it} for the witnesses the gate lets through,
    from data/elsewhere/<doc>.json while the database's time and size are unchanged (--fresh: found again;
    --immutable: none kept), all the others found in one reading; {witness: {"error": why}} when it cannot be made;
    {} without the passage rule. With --both the witness's own scan (and its other witnesses) does not count, nor
    the texts of --include-from."""
    if not passage_rule(a) or not docs:
        return {}
    try:
        import elsewhere as el
        inc = list(getattr(a, "include_from", None) or [])
        ex = {d: (el.partners(con, d) if getattr(a, "both", False) else []) + inc for d in docs}
        return el.for_docs(con, a.db, docs, cache_dir=Path(a.root) / "data" / "elsewhere",
                           fresh=getattr(a, "fresh", False), write=not getattr(a, "immutable", False),
                           exclude={d: x for d, x in ex.items() if x} or None)
    except Exception as e:   # the plan says so, and --submit refuses
        return {d: {"error": "%s: %s" % (type(e).__name__, str(e)[:200])} for d in docs}


def held_by_text(con, row: dict, res) -> str:
    """TRANSLATED_ELSEWHERE_2026_12_11: why the text-level rule still holds for a witness let through by the passage
    rule (elsewhere.text_level: its scan has English on 80% of it or more and more than 2% of it is not explained),
    or ""."""
    if not row["gate"].get("per_passage") or not res or res.get("error"):
        return ""
    try:
        import elsewhere as el
        return el.text_level(con, row["doc"], res)
    except Exception as e:
        return "the text-level measure failed (%s: %s)" % (type(e).__name__, str(e)[:200])


def leave_out(row: dict, items: list, res) -> list:
    """TRANSLATED_ELSEWHERE_2026_12_11: the items less those already in English elsewhere; row["elsewhere"]:
    {that text: [passages left out, its first page, its last page, of them inside translated spans]}."""
    if not res:
        return items
    if res.get("error"):
        row["elsewhere_err"] = res["error"]
        return items
    m = res.get("map") or {}
    keep = []
    for it in items:
        e = m.get(it["id"])
        if e is None:
            keep.append(it)
            continue
        r = row["elsewhere"].setdefault(e[0], [0, e[1], e[1], 0])
        r[0], r[1], r[2] = r[0] + 1, min(r[1], e[1]), max(r[2], e[1])
        r[3] += (list(e) + [None, None])[3] == "span"
    row["elsewhere_n"], row["elsewhere_as_of"] = len(items) - len(keep), res.get("as_of")
    return keep


def plan_of(a, con, wl: dict, dec: dict, conf: dict, f: dict, model: str, engine: str, cache: str) -> list:
    parked = load_parked(Path(a.root) / "data" / "translate_outcomes.jsonl", LANG,
                         mt.PROMPT_VERSIONS.get(LANG, mt.PROMPT_VERSION), PARK_AFTER)
    names = [a.doc] if a.doc else [w for w in wl if con.execute("SELECT 1 FROM docs WHERE code = ?", (w,)).fetchone()]
    out = []
    for doc in names:
        out.append({"doc": doc, "gate": gate(con, doc, wl, dec, conf, a), "items": [], "cached": [], "skipped": {},
                    "scope": (0, 0), "category": None, "elsewhere": {}, "elsewhere_n": 0, "elsewhere_err": ""})
    found = elsewhere_maps(a, con, [r["doc"] for r in out if r["gate"]["ok"]])   # TRANSLATED_ELSEWHERE_2026_12_11
    for row in out:
        held = held_by_text(con, row, found.get(row["doc"]))
        if held:   # the passage rule does not answer for this witness: the text-level rule, as it was
            row["gate"] = {"ok": False, "why": "one translation per text: %s; %s" % (
                held, unconfirmed(row["doc"], dec.get(row["doc"], ""))), "warn": ""}
    for row in out:
        doc, g = row["doc"], row["gate"]
        if g["ok"]:
            row["scope"] = counts(con, doc)
            row["category"] = tp._get_doc_meta(con, doc)["category"]
            items, row["skipped"] = todo_of(con, doc, a, parked)
            items = leave_out(row, items, found.get(doc))   # in English already elsewhere: not paid again
            hit = set()
            for k in range(0, len(items), 400):   # the answers mt_cache has already (infer_mt.translate_batch's lookup)
                part = items[k:k + 400]
                got = mt._cache_lookup(con, engine, "sa", LANG, [it["cleaned"] for it in part])
                hit |= {it["id"] for it in part if mt._hash(it["cleaned"], LANG) in got}
            row["cached"] = [it["id"] for it in items if it["id"] in hit]
            items = [it for it in items if it["id"] not in hit]
            row["items"] = items[:a.limit] if a.limit else items
            row["sync"] = cost_of(row["items"], f, model, "off", 0.0, batch=False)
            row["batch"] = cost_of(row["items"], f, model, "off", 0.0, batch=True)
            # the budget's figure: with the cache on, no hit at all (every request writes the cache): the most it costs
            row["worst"] = cost_of(row["items"], f, model, cache, 0.0, batch=True) if cache != "off" else row["batch"]
            row["cache"] = {h: cost_of(row["items"], f, model, cache, h, batch=True) for h in CACHE_HITS} \
                if cache != "off" else {}
    return out


def print_plan(rows: list, cache: str) -> None:
    for r in rows:
        g = r["gate"]
        if not g["ok"]:
            print("  %-46s REFUSED  %s" % (r["doc"], g["why"]))
            continue
        sk = ", ".join("%s %d" % (k, v) for k, v in r["skipped"].items() if v)
        print("  %-46s send %6d  $%7.2f batch, at most $%.2f (sync $%.2f%s)  English %d of %d%s%s" % (
            r["doc"], len(r["items"]), r["batch"], r["worst"], r["sync"],
            "".join("; cache %d%% hits $%.2f" % (h * 100, v) for h, v in r["cache"].items()),
            r["scope"][1], r["scope"][0], ("; left out: " + sk) if sk else "",
            ("; in mt_cache already: %d (written free at --collect)" % len(r["cached"])) if r["cached"] else ""))
        print("  %-46s        %s" % ("", g["why"]))
        for o, (n, p1, p2, sp) in sorted(r.get("elsewhere", {}).items(), key=lambda kv: (-kv[1][0], kv[0])):
            print("  %-46s        %d already in English in %s (%s): left out%s" % (
                "", n, o, ("page %s" % p1) if p1 == p2 else ("pages %s-%s" % (p1, p2)),
                (" (%d of them inside translated spans)" % sp) if sp else ""))
        if r.get("elsewhere_err"):
            print("  %-46s        WARNING: the passages already in English elsewhere were not found (%s): none left "
                  "out; --submit refuses" % ("", r["elsewhere_err"]))
        if g.get("note"):
            print("  " + g["note"])
        if g["warn"]:
            print("  " + g["warn"])


def credit_room(con, ledger: Path, reserve: float) -> tuple:
    """(claude_engine.credit(con) or None, the error, $ of the batches sent and not collected, the room)."""
    recs = _jsonl(ledger)   # a pending submission (its batch id not recorded) may have been made: it counts too
    committed = sum(float(r.get("est_usd") or 0.0) for r in open_batches(recs) + pending(recs))
    try:
        c = ce.credit(con)
    except Exception as e:
        return None, str(e), committed, 0.0
    return c, "", committed, c["left"] - committed - reserve


def credit_block(c, err: str, committed: float, room: float, reserve: float) -> str:
    """Why the credit lets no batch be sent now, or ""."""
    if not c:
        return "the credit cannot be read (%s)" % err
    if c["expired"]:
        return "the credit has expired (on %s)" % c["expires"]
    try:
        days = (datetime.date.fromisoformat(c["expires"]) - (ce.test_today() or datetime.date.today())).days
    except ValueError:
        days = 0
    if days < BATCH_DAYS:
        return "the credit ends on %s, and a batch may take 24 hours" % c["expires"]
    if room <= 0:
        return ("the credit has no room ($%.2f left, $%.2f in batches not collected, $%.2f kept back)"
                % (c["left"], committed, reserve))
    return ""


def suggest_usd(x: float) -> int:
    return max(1, int(math.ceil(x * 1.1)))


def fit_limit(ok: list, f: dict, model: str, cache: str, room: float) -> int:
    """The largest --limit (passages a witness) whose worst case fits the room."""
    cost = lambda L: sum(cost_of(r["items"][:L], f, model, cache, 0.0, True) for r in ok)
    lo, hi = 0, max(len(r["items"]) for r in ok)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if cost(mid) <= room:
            lo = mid
        else:
            hi = mid - 1
    return lo


def run_plan(a, con, model: str, effort, engine: str, cache: str) -> int:
    root = Path(a.root)
    wl = witnesses(root)
    dec = decisions(Path(os.environ.get("SA_WITNESS_DECISIONS") or root / "data" / "witness_decisions.json"))
    conf = confirmed(Path(os.environ.get("SA_WITNESS_CONFIRMED") or root / "data" / "witness_confirmed.jsonl"))
    f = fit(con, model)
    S, M = fixed_tokens(), cache_min(model)
    print("%s: %s, English only, by %s; the Batch API (half price)" % (MARK, "plan" if not a.submit else "submit",
                                                                      engine))
    print("  the estimate a passage: input %.0f + %.2f x its characters, output %.0f + %.2f x (thinking included): %s"
          % (f["a"], f["b"], f["c"], f["d"], f["source"]))
    if f.get("witness"):
        w = f["witness"]
        print("  the witnesses alone (%d texts, %d calls): input %.0f, output %.0f a passage, $%.5f at the synchronous "
              "price" % (w["texts"], w["calls"], w["in"], w["out"],
                         (w["in"] * ce.prices_of(model)[0] + w["out"] * ce.prices_of(model)[1]) / 1e6))
    print("  an upper bound for a batch: those calls carried up to %d verses of English before each passage; a batch "
          "carries what the database has when it is sent" % tp.CONTEXT_WINDOW)
    if cache == "off":
        print("  the cache: off (%s)" % ("--cache off" if a.cache == "off" else
                                         "the fixed prompt, about %d tokens, is under the %d %s caches" % (S, M, model)))
    else:
        print("  the cache: the fixed prompt, about %d tokens (at least %d are cached), one block with cache_control "
              "ttl %s: a write costs %.2fx the input, a read 0.1x; it saves only above %.0f%% hits; the budget counts "
              "no hit at all" % (S, M, cache, CACHE_WRITE[cache], 100 * break_even(cache)))
    rows = plan_of(a, con, wl, dec, conf, f, model, engine, cache)
    print_plan(rows, cache)
    ok = [r for r in rows if r["gate"]["ok"] and r["items"]]
    n = sum(len(r["items"]) for r in ok)
    tb, tw, ts = sum(r["batch"] for r in ok), sum(r["worst"] for r in ok), sum(r["sync"] for r in ok)
    tc = {h: sum(r["cache"].get(h, 0.0) for r in ok) for h in CACHE_HITS} if cache != "off" else {}
    ledger = Path(a.ledger)
    c, err, committed, room = credit_room(con, ledger, a.reserve)
    if c:
        print("  " + ce.credit_line(c))
        print("  sent and not collected: $%.2f (estimated); kept back: $%.2f; room: $%.2f" % (committed, a.reserve, room))
    else:
        print("  the Claude credit cannot be read (%s)" % err)
    blocked = credit_block(c, err, committed, room, a.reserve)
    cached = sum(len(r["cached"]) for r in rows)
    money = "about $%.2f with the Batch API, at most $%.2f%s (synchronous: $%.2f)%s" % (
        tb, tw, " (the %s cache, no hit)" % cache if cache != "off" else "", ts,
        "".join("; with the %s cache at %d%% hits $%.2f" % (cache, h * 100, v) for h, v in tc.items()))
    if not a.submit:
        if blocked:
            print("VERDICT: nothing may be sent: %s. %d of %d witness(es) pass the gate (%d passages, %s)."
                  % (blocked, len(ok), len(rows), n, money))
            print("NEXT: python scripts\\claude_engine.py --credit")
        else:
            print("VERDICT: %d of %d witness(es) may be sent: %d passages without English, %s. Nothing was sent."
                  % (len(ok), len(rows), n, money))
            if ok:
                q = ("--doc %s" % a.doc) if a.doc else "--all-adopted"
                print("NEXT: python scripts\\witness_batch.py %s%s%s --submit --usd %d   (shows what would be sent; "
                      "free)" % (q, (" --limit %d" % a.limit) if a.limit else "", flags_of(a), suggest_usd(tw)))
            else:
                print("NEXT: python scripts\\witness_first.py   (the measures; then confirm each line on "
                      "/witness-first)")
        if cached:
            print("ALSO: %d answer(s) are in mt_cache already: they are written free at --collect" % cached)
        left = sum(r.get("elsewhere_n", 0) for r in rows)   # TRANSLATED_ELSEWHERE_2026_12_11
        if left:
            print("ALSO: %d passage(s) already in English elsewhere on the desk were left out (not paid again): python "
                  "scripts\\elsewhere.py --doc %s --list shows each; --include-elsewhere sends them too" % (
                      left, next(r["doc"] for r in rows if r.get("elsewhere_n"))))
        print("ALSO: python scripts\\witness_batch.py --status")
        return 0
    return submit(a, con, rows, ok, n, tw, money, c, err, committed, room, blocked, f, model, effort, engine, cache)


# ---------------------------------------------------------------- --submit
def ledger_refusal(a, con, docs: set, tw: float, ok: list, f: dict, model: str, cache: str, q: str, lim: str,
                   fu: str):
    """(why, next) when the ledger or the credit forbids sending now, else None: a submission of these witnesses
    whose batch id was not recorded, a batch of theirs not collected, the credit (expired, ending, no room), --usd,
    the room. Asked before the preview and again under the lock, just before the create."""
    recs = _jsonl(Path(a.ledger))
    pend = [r for r in pending(recs) if r.get("doc") in docs]
    if pend:
        p = pend[0]
        return ("a submission of %s began at %s (%d requests, set %s) and its batch id was not recorded: it may have "
                "been created at Anthropic; sending again could pay twice" % (p.get("doc"), p.get("at"),
                                                                             int(p.get("n") or 0), p["set"]),
                "python scripts\\witness_batch.py --status   (it lists the batches Anthropic has that the ledger has "
                "not, and the command to record or forget it)")
    busy = sorted({r.get("doc") for r in open_batches(recs)} & docs)
    if busy:
        return ("a batch of %s is sent and not collected: collect it first (its passages would be asked twice)"
                % ", ".join(busy), "python scripts\\witness_batch.py --collect")
    c, err, committed, room = credit_room(con, Path(a.ledger), a.reserve)
    blocked = credit_block(c, err, committed, room, a.reserve)
    if blocked:
        return "nothing may be sent: " + blocked, "python scripts\\claude_engine.py --credit"
    if tw > a.usd:
        return ("the estimate, at most $%.2f, is over --usd %.2f" % (tw, a.usd),
                "python scripts\\witness_batch.py %s%s%s --submit --usd %d" % (q, lim, fu, suggest_usd(tw)))
    if tw > room:
        L = fit_limit(ok, f, model, cache, room)
        part = sum(cost_of(r["items"][:L], f, model, cache, 0.0, True) for r in ok)
        return ("the estimate, at most $%.2f, is over the room in the credit: $%.2f left, less $%.2f of batches not "
                "collected or pending, less the $%.2f kept back (--reserve)" % (tw, c["left"], committed, a.reserve),
                ("python scripts\\witness_batch.py %s --limit %d%s --submit --usd %d   (at most %d passages a witness, "
                 "at most $%.2f)" % (q, L, fu, suggest_usd(part), L, part)) if L else
                "python scripts\\claude_engine.py --credit")
    return None


def flags_of(a) -> str:
    """The flags a NEXT line carries on: --force-undecided, and TRANSLATED_ELSEWHERE_2026_12_11's."""
    return ((" --force-undecided" if a.force_undecided else "")
            + (" --include-elsewhere" if getattr(a, "include_elsewhere", False) else "")
            + "".join(" --include-from %s" % x for x in (getattr(a, "include_from", None) or [])))


def submit(a, con, rows, ok, n, tw, money, c, err, committed, room, blocked, f, model, effort, engine, cache) -> int:
    q = ("--doc %s" % a.doc) if a.doc else "--all-adopted"
    fu = flags_of(a)
    lim = (" --limit %d" % a.limit) if a.limit else ""

    def refuse(why, nxt=""):
        print("REFUSE: " + why)
        print("VERDICT: nothing was sent")
        print("NEXT: " + nxt)
        return 1
    if not ok:
        if any(r["gate"]["ok"] for r in rows):
            return refuse("nothing to send: every passage the gate lets through has English, is in mt_cache, or is "
                          "left out (see each line above)", "python scripts\\witness_batch.py --status")
        return refuse("no witness here may be sent (see each line above)",
                      "python scripts\\witness_first.py   (the measures; then confirm each line on /witness-first)")
    if not a.usd or a.usd <= 0:
        return refuse("say the ceiling of this run: --usd (at most $%.2f)" % tw,
                      "python scripts\\witness_batch.py %s%s%s --submit --usd %d" % (q, lim, fu, suggest_usd(tw)))
    unsure = [r["doc"] for r in ok if r.get("elsewhere_err")]   # TRANSLATED_ELSEWHERE_2026_12_11
    if unsure:
        return refuse("the passages of %s already in English elsewhere could not be found (%s): sending could pay "
                      "for them again" % (unsure[0], next(r["elsewhere_err"] for r in ok if r.get("elsewhere_err"))),
                      "python scripts\\elsewhere.py --doc %s   (or send them all: --include-elsewhere)" % unsure[0])
    if a.immutable and a.yes:
        return refuse("--immutable is a backup: a batch is built from the live database",
                      "python scripts\\witness_batch.py %s%s%s --submit --usd %d" % (q, lim, fu, suggest_usd(tw)))
    docs = {r["doc"] for r in ok}
    why = ledger_refusal(a, con, docs, tw, ok, f, model, cache, q, lim, fu)
    if why:
        return refuse(*why)
    for r in ok:
        if r["gate"].get("note"):   # TRANSLATED_ELSEWHERE_2026_12_11: not confirmed, sent by the passage rule
            print(r["gate"]["note"])
        if r["gate"]["warn"]:
            print(r["gate"]["warn"])
    parts = [(r, r["items"][k:k + MAX_REQUESTS]) for r in ok for k in range(0, len(r["items"]), MAX_REQUESTS)]
    first = ok[0]
    sample = request_of(con, first["doc"], first["category"], first["items"][0], model, effort, a.max_tokens, cache,
                        counts(con, first["doc"])[1] > 0)
    sp = sample["params"]
    print("  the first request: custom_id %s, model %s, max_tokens %d%s, system %s" % (
        sample["custom_id"], sp["model"], sp["max_tokens"],
        (", effort %s" % sp["output_config"]["effort"]) if "output_config" in sp else "",
        ("%d block(s), cache_control on the first" % len(sp["system"])) if isinstance(sp["system"], list) else
        "a string (no cache)"))
    print("  its message: %r" % sp["messages"][0]["content"][:240])
    if not a.yes:
        print("VERDICT: %d request(s) in %d batch(es) would be sent for %d witness(es), %s; within --usd %.2f and the "
              "credit's room ($%.2f). Nothing was sent." % (n, len(parts), len(ok), money, a.usd, room))
        print("NEXT: python scripts\\witness_batch.py %s%s%s --submit --usd %s --yes" % (q, lim, fu, ("%g" % a.usd)))
        print("ALSO: the answers come within 24 hours: python scripts\\witness_batch.py --status")
        return 0
    try:
        cl = client_of(model, effort)
    except RuntimeError as e:
        return refuse(str(e), "python scripts\\claude_engine.py --probe")
    lock, old = take_lock(Path(a.root), "submit")
    if not lock:
        return lock_refusal(old, "python scripts\\witness_batch.py --status")
    why = ledger_refusal(a, con, docs, tw, ok, f, model, cache, q, lim, fu)   # again, under the lock
    if why:
        free_lock(lock)
        return refuse(*why)
    ledger = Path(a.ledger)
    sent = []
    try:
        sender = cl.client.with_options(max_retries=0)   # a retried create could make a second batch
        for r, items in parts:
            has_en = counts(con, r["doc"])[1] > 0
            reqs = [request_of(con, r["doc"], r["category"], it, model, effort, a.max_tokens, cache, has_en)
                    for it in items]
            est = cost_of(items, f, model, cache, 0.0, True)
            base = {"doc": r["doc"], "n": len(reqs), "est_usd": round(est, 4), "set": set_hash(reqs), "model": model,
                    "engine": engine, "effort": effort, "cache": cache, "max_tokens": a.max_tokens,
                    "prompt_version": mt.PROMPT_VERSIONS.get(LANG, mt.PROMPT_VERSION), "first_id": items[0]["id"],
                    "last_id": items[-1]["id"], "gate": r["gate"]["why"], "forced": bool(r["gate"]["warn"]),
                    "mark": MARK}
            if r["gate"].get("per_passage"):   # TRANSLATED_ELSEWHERE_2026_12_11: sent by the passage rule
                base.update(confirmed=bool(r["gate"].get("confirmed")), measured=r["gate"].get("measured"),
                            elsewhere=r.get("elsewhere_n", 0))
            if items[0]["id"] == r["items"][0]["id"]:   # the answers in mt_cache go with the witness's first batch
                base["cached"] = r["cached"]
            ledger_add(ledger, dict(base, event="submitting", at=_now(),
                                    at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")))
            try:
                b = sender.messages.batches.create(requests=reqs)
            except Exception as e:
                code = getattr(e, "status_code", None)
                etype = str(ce._get(ce._get(getattr(e, "body", None), "error"), "type") or "")
                again = "python scripts\\witness_batch.py %s%s%s --submit --usd %s" % (q, lim, fu, "%g" % a.usd)
                if isinstance(code, int) and 400 <= code < 500:   # refused: no batch was made
                    ledger_add(ledger, dict(base, event="failed", at=_now(), error=str(e)[:300], status=code,
                                            error_type=etype))
                    if code == 400 and etype == "invalid_request_error":
                        print("FAILED: Anthropic refused the batch of %s as invalid (HTTP 400 invalid_request_error: "
                              "%s); no batch was made; if it is the cache's ttl, send it without the cache"
                              % (r["doc"], str(e)[:300]))
                        nxt = again + " --cache off"
                    elif code == 429:
                        print("FAILED: rate limited (HTTP 429): try again later; no batch of %s was made" % r["doc"])
                        nxt = again + "   (later)"
                    else:
                        print("FAILED: Anthropic refused the batch of %s (HTTP %d %s, %s: %s); no batch was made"
                              % (r["doc"], code, etype or "?", type(e).__name__, str(e)[:300]))
                        nxt = "python scripts\\claude_engine.py --probe" if code in (401, 403) else again
                else:
                    print("FAILED: no answer to the batch of %s (%s: %s): it may have been made; the ledger keeps its "
                          "\"submitting\" line (set %s), and the next --submit of it refuses until --status settles it"
                          % (r["doc"], type(e).__name__, str(e)[:300], base["set"]))
                    nxt = "python scripts\\witness_batch.py --status"
                print("VERDICT: %d batch(es) sent before it%s" % (len(sent), (": " + ", ".join(sent)) if sent else ""))
                print("NEXT: " + nxt)
                return 1
            bid = str(ce._get(b, "id"))
            ledger_add(ledger, dict(base, event="submitted", batch_id=bid, submitted_at=_now()))
            sent.append(bid)
            print("  sent %s: %s, %d requests, at most $%.2f" % (bid, r["doc"], len(reqs), est))
    finally:
        free_lock(lock)
    print("VERDICT: %d batch(es) sent (%d requests, at most $%.2f at the batch price); recorded in %s; nothing is "
          "written until --collect" % (len(sent), n, tw, ledger))
    print("NEXT: python scripts\\witness_batch.py --status   (within 24 hours)")
    print("ALSO: python scripts\\witness_batch.py --collect   (when they have ended)")
    return 0


# ---------------------------------------------------------------- --status
def _utc(v):
    """A time as an aware UTC datetime: the SDK's datetime, or an ISO string (Z or an offset; without one, this PC's
    local time); None when it does not read."""
    if isinstance(v, datetime.datetime):
        d = v
    else:
        try:
            d = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.astimezone()
    return d.astimezone(datetime.timezone.utc)


def pending_at(p: dict):
    return _utc(p.get("at_utc") or p.get("at"))


def match_of(b, p: dict) -> str:
    """"" when batch b may be pending submission p's: as many requests, made from CLOCK_SKEW_S before its line to
    MATCH_AFTER_S after it; else why not."""
    at, made, n = pending_at(p), _utc(ce._get(b, "created_at")), int(p.get("n") or 0)
    if total_of(b) != n:
        return "it has %d requests, the pending submission %d" % (total_of(b), n)
    if at is None or made is None:
        return "its time or the submission's does not read"
    if not (at - datetime.timedelta(seconds=CLOCK_SKEW_S) <= made <= at + datetime.timedelta(seconds=MATCH_AFTER_S)):
        return "it was made at %s, not within %d minutes after the submission (%s)" % (
            made.isoformat(timespec="seconds"), MATCH_AFTER_S // 60, at.isoformat(timespec="seconds"))
    return ""


def listing(cl, recs: list, pend: list) -> tuple:
    """([(batch, [the pending submissions it may be])] of Anthropic's batches the ledger has not, covered): the list is
    read newest first, page after page (the SDK pages on as it is read), until a batch made before the oldest pending
    line (less CLOCK_SKEW_S), or its end (covered: every batch that could be one was seen); with nothing pending, the
    latest 20. LIST_MAX batches at most (then not covered)."""
    known = {r.get("batch_id") for r in recs if r.get("batch_id")}
    ats = [t for t in (pending_at(p) for p in pend) if t is not None]
    stop = (min(ats) - datetime.timedelta(seconds=CLOCK_SKEW_S)) if ats else None
    out, seen, covered = [], 0, False
    for b in cl.client.messages.batches.list(limit=20):
        seen += 1
        made = _utc(ce._get(b, "created_at"))
        if stop is not None and made is not None and made < stop:
            covered = True
            break
        if (stop is None and seen > 20) or seen > LIST_MAX:
            break
        if str(ce._get(b, "id")) not in known:
            out.append((b, [p for p in pend if not match_of(b, p)]))
    else:
        covered = True
    return out, covered


def total_of(b) -> int:
    rc = ce._get(b, "request_counts")
    return sum(int(ce._get(rc, k) or 0) for k in ("processing", "succeeded", "errored", "canceled", "expired"))


def counts_line(b) -> str:
    rc = ce._get(b, "request_counts")
    return ", ".join("%s %d" % (k, int(ce._get(rc, k) or 0)) for k in ("processing", "succeeded", "errored",
                                                                         "canceled", "expired"))


def run_status(a, con) -> int:
    ledger = Path(a.ledger)
    recs = _jsonl(ledger)
    ob, pend = open_batches(recs), pending(recs)
    col = [r for r in recs if r.get("event") == "collected"]
    cl, why = None, ""
    try:
        first = (ob + pend + [{}])[0]
        cl = client_of(first.get("model") or ENGINE.split(":", 1)[1], first.get("effort"))
    except RuntimeError as e:
        why = str(e)
    for r in ob:
        line = "  open %s  %-44s %6d requests  at most $%.2f  sent %s  cache %s" % (
            r["batch_id"], r.get("doc"), int(r.get("n") or 0), float(r.get("est_usd") or 0), r.get("submitted_at"),
            r.get("cache"))
        if cl is not None:
            try:
                b = cl.client.messages.batches.retrieve(r["batch_id"])
                line += "  %s: %s" % (ce._get(b, "processing_status"), counts_line(b))
            except Exception as e:
                line += "  (not read: %s)" % str(e)[:120]
        print(line)
    for p in pend:
        print("  PENDING %-44s %6d requests  began %s  set %s: its batch id was not recorded" % (
            p.get("doc"), int(p.get("n") or 0), p.get("at"), p.get("set")))
    unknown, covered = [], False
    if cl is not None:
        try:
            got, covered = listing(cl, recs, pend)
        except Exception as e:
            got = []
            print("  Anthropic's list of batches was not read: %s" % str(e)[:160])
        for b, match in got:
            bid, n = str(ce._get(b, "id")), total_of(b)
            unknown.append((bid, n, match))
            print("  not in the ledger: %s, %s, %d requests, created %s%s" % (
                bid, ce._get(b, "processing_status"), n, ce._get(b, "created_at"),
                ("; it may be the pending submission of %s (set %s): as many requests, made within %d minutes after it"
                 % (match[0].get("doc"), match[0]["set"], MATCH_AFTER_S // 60)) if match else ""))
    elif ob or pend:
        print("  Anthropic was not asked (%s)" % why)
    spent = sum(float(r.get("spent_usd") or 0) for r in col)
    wrote = sum(int((r.get("counts") or {}).get("written") or 0) for r in col)
    for r in col:
        t = r.get("tokens") or {}
        cw, cr = int(t.get("cache_write") or 0), int(t.get("cache_read") or 0)
        print("  collected %s  %-40s $%.2f  written %d%s" % (
            r.get("batch_id"), r.get("doc"), float(r.get("spent_usd") or 0),
            int((r.get("counts") or {}).get("written") or 0),
            ("  cache hits %.0f%% of its cached tokens" % (100.0 * cr / (cr + cw))) if (cr + cw) else ""))
    c, err, committed, room = credit_room(con, ledger, a.reserve)
    print("VERDICT: %d batch(es) open (%d requests, at most $%.2f), %d pending, %d collected ($%.2f metered, %d passages "
          "written); %s" % (len(ob), sum(int(r.get("n") or 0) for r in ob), committed, len(pend), len(col), spent, wrote,
                            (ce.credit_line(c) + "; room after the reserve: $%.2f" % room) if c else
                            "the credit cannot be read: " + err))
    if pend:
        p = pend[0]
        m = [u for u in unknown if p in u[2]]
        if len(m) == 1:
            print("NEXT: python scripts\\witness_batch.py --record %s --set %s   (the batch Anthropic made for %s)"
                  % (m[0][0], p["set"], p.get("doc")))
        elif len(m) > 1:
            print("NEXT: see the Console (Batches): %s may each be the pending submission of %s (set %s); record the one "
                  "it is: python scripts\\witness_batch.py --record %s --set %s" % (
                      ", ".join(u[0] for u in m), p.get("doc"), p["set"], m[0][0], p["set"]))
        elif covered:
            print("NEXT: python scripts\\witness_batch.py --forget %s   (Anthropic's batches since it began have none of "
                  "its %d requests: it was not made)" % (p["set"], int(p.get("n") or 0)))
        elif cl is not None:
            print("NEXT: see the Console (Batches): the listing did not reach %s, when the submission of %s began; do not "
                  "--forget it before you know" % (p.get("at"), p.get("doc")))
        else:
            print("NEXT: python scripts\\witness_batch.py --status   (with the key in .env, to ask Anthropic)")
    elif ob:
        print("NEXT: python scripts\\witness_batch.py --collect")
    else:
        print("NEXT: python scripts\\witness_batch.py --all-adopted   (what is left; free)")
    for bid, n, match in unknown:
        if not match:
            print("ALSO: %s (%d requests) is not in the ledger and matches no pending submission: it was not sent by "
                  "this ledger; see it in the Console (Batches)" % (bid, n))
    return 0


# ---------------------------------------------------------------- --forget, --record
def run_forget(a) -> int:
    ledger = Path(a.ledger)
    recs = _jsonl(ledger)
    ob = [r for r in open_batches(recs) if r.get("batch_id") == a.forget]
    pe = [r for r in pending(recs) if r.get("set") == a.forget]
    if not ob and not pe:
        print("REFUSE: %s is neither an open batch nor a pending submission in %s" % (a.forget, ledger))
        print("VERDICT: nothing was changed")
        print("NEXT: python scripts\\witness_batch.py --status")
        return 1
    lock, old = take_lock(Path(a.root), "forget")
    if not lock:
        return lock_refusal(old, "python scripts\\witness_batch.py --status")
    try:
        r = (ob or pe)[0]
        ledger_add(ledger, {"event": "abandoned", "batch_id": r.get("batch_id"), "set": r.get("set"),
                            "doc": r.get("doc"), "n": r.get("n"), "frees_usd": r.get("est_usd"), "at": _now(),
                            "mark": MARK})
    finally:
        free_lock(lock)
    what = ("the batch %s" % a.forget) if ob else ("the pending submission %s" % a.forget)
    print("  forgotten: %s of %s (%d requests): at most $%.2f of the credit's room is free again, and %s may be sent "
          "again" % (what, r.get("doc"), int(r.get("n") or 0), float(r.get("est_usd") or 0), r.get("doc")))
    print("VERDICT: %s is closed in the ledger (abandoned); its answers, if any, are not written; it is not cancelled "
          "at Anthropic" % what)
    print("NEXT: python scripts\\witness_batch.py --status")
    print("ALSO: if it still runs at Anthropic, its answers are paid all the same: cancel it in the Console (Batches)")
    return 0


def run_record(a) -> int:
    ledger = Path(a.ledger)
    recs = _jsonl(ledger)
    pe = [r for r in pending(recs) if r.get("set") == a.set]
    if not a.set or not pe:
        print("REFUSE: --record <batch id> --set <the pending submission's set> (python scripts\\witness_batch.py "
              "--status lists them)")
        print("VERDICT: nothing was changed")
        print("NEXT: python scripts\\witness_batch.py --status")
        return 1
    if a.record in {r.get("batch_id") for r in recs}:
        print("REFUSE: %s is in the ledger already" % a.record)
        print("VERDICT: nothing was changed")
        print("NEXT: python scripts\\witness_batch.py --status")
        return 1
    p = pe[0]
    try:
        cl = client_of(p.get("model") or ENGINE.split(":", 1)[1], p.get("effort"))
        b = cl.client.messages.batches.retrieve(a.record)
    except Exception as e:
        print("REFUSE: %s cannot be read at Anthropic (%s)" % (a.record, str(e)[:200]))
        print("VERDICT: nothing was changed")
        print("NEXT: python scripts\\witness_batch.py --status")
        return 1
    why = match_of(b, p)
    if why:
        print("REFUSE: %s is not the pending submission of %s (set %s): %s" % (a.record, p.get("doc"), a.set, why))
        print("VERDICT: nothing was changed")
        print("NEXT: python scripts\\witness_batch.py --status")
        return 1
    lock, old = take_lock(Path(a.root), "record")
    if not lock:
        return lock_refusal(old, "python scripts\\witness_batch.py --status")
    try:
        ledger_add(ledger, dict(p, event="submitted", batch_id=a.record, submitted_at=p.get("at"), recorded_at=_now()))
    finally:
        free_lock(lock)
    print("VERDICT: %s recorded as the batch of %s (%d requests, set %s)" % (a.record, p.get("doc"), int(p.get("n") or 0),
                                                                            a.set))
    print("NEXT: python scripts\\witness_batch.py --collect")
    return 0


# ---------------------------------------------------------------- --collect
def collect_one(a, con, cl, rec: dict, ledger: Path) -> dict:
    """One ended batch: each answer written as translate_passages.py writes it, then marked in the batch's .done file,
    then metered (claude_engine.meter, batch=True). A run stopped between the mark and the meter never meters an
    answer twice (at worst one answer is not metered); one stopped before the mark finds the English written and keeps
    it, and meters it then."""
    bid, doc, model = rec["batch_id"], rec["doc"], rec.get("model") or ENGINE.split(":", 1)[1]
    engine = rec.get("engine") or ce.PREFIX + model
    now_ver = mt.PROMPT_VERSIONS.get(LANG, mt.PROMPT_VERSION)
    ver = rec.get("prompt_version") or now_ver
    dp = done_path(ledger, bid)
    dp.parent.mkdir(parents=True, exist_ok=True)
    done = set(dp.read_text(encoding="utf-8").split()) if dp.exists() else set()
    tally, tok, failed, spent = {}, {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0}, [], 0.0

    def bump(k):
        tally[k] = tally.get(k, 0) + 1

    def has_english(it):
        return bool(it["translation"].strip()) and not model_chatter(it["translation"])
    with open(dp, "a", encoding="utf-8") as fh:
        def mark(key):
            fh.write(key + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        for pid in rec.get("cached") or []:   # in mt_cache when the batch was sent: written free
            key = "c%d" % int(pid)
            if key in done:
                continue
            d, it = item_of(con, int(pid))
            if not it or d != doc:
                bump("gone")
            elif has_english(it):
                bump("kept")
            else:
                got = mt._cache_lookup(con, engine, "sa", LANG, [it["cleaned"]])
                raw = got.get(mt._hash(it["cleaned"], LANG), "")
                bump(write_english(con, it, raw, engine, now_ver, doc).split(":")[0] if raw else "not_in_cache")
            mark(key)
        for e in cl.client.messages.batches.results(bid):
            cid = str(ce._get(e, "custom_id") or "")
            if cid in done:
                continue
            res = ce._get(e, "result")
            typ = str(ce._get(res, "type") or "?")
            pid, h = parse_cid(cid)
            if typ != "succeeded":   # errored, canceled, expired: not billed; left for a later --submit
                err = ce._get(ce._get(res, "error"), "error") or ce._get(res, "error")
                failed.append((cid, typ, str(ce._get(err, "message") or err or "")[:160]))
                bump(typ)
                mark(cid)
                continue
            msg = ce._get(res, "message")
            usage = ce._get(msg, "usage")
            text, stop = ce.text_of(msg), ce.stop_of(msg)
            answered = bool(text)
            if stop in ("max_tokens", "refusal"):
                failed.append((cid, stop, "cut off at %s tokens" % rec.get("max_tokens") if stop == "max_tokens"
                               else "a refusal"))
                bump("cut_off" if stop == "max_tokens" else "refusal")
                text = ""
            d, it = item_of(con, pid) if pid else (None, None)
            if not it or d != doc:
                bump("gone")
            elif text_hash(it["text"]) != h:
                bump("changed")
            else:
                if text and ver == now_ver:
                    mt._cache_insert_many(con, engine, "sa", LANG, [(it["cleaned"], text)])
                if has_english(it):
                    bump("kept")
                else:
                    bump(write_english(con, it, text, engine, ver, doc).split(":")[0])
            mark(cid)   # before the meter: never metered twice
            spent += ce.meter(con, "translation", doc, model, usage, 0.0, answered, 1, batch=True)
            for k, v in ce.tokens(usage).items():
                if k in tok:
                    tok[k] += v
    out = {"event": "collected", "batch_id": bid, "doc": doc, "set": rec.get("set"), "at": _now(), "counts": tally,
           "spent_usd": round(spent, 4), "tokens": tok, "failed": len(failed), "mark": MARK}
    ledger_add(ledger, out)
    print("  collected %s (%s): %s; $%.4f metered" % (bid, doc, ", ".join("%s %d" % kv for kv in sorted(tally.items())),
                                                     spent))
    for cid, typ, why in failed[:20]:
        print("    left without English: %s (%s) %s" % (cid, typ, why))
    if len(failed) > 20:
        print("    ... and %d more" % (len(failed) - 20))
    return out


def run_collect(a, con_ro) -> int:
    ledger = Path(a.ledger)
    ob = open_batches(_jsonl(ledger))
    if not ob:
        print("VERDICT: no batch is open (%s)" % ledger)
        print("NEXT: python scripts\\witness_batch.py --all-adopted   (what is left; free)")
        return 0
    try:
        cl = client_of(ob[0].get("model") or ENGINE.split(":", 1)[1], ob[0].get("effort"))
    except RuntimeError as e:
        print("REFUSE: %s" % e)
        print("VERDICT: nothing was read")
        print("NEXT: python scripts\\claude_engine.py --probe")
        return 1
    ended = []
    for r in ob:
        try:
            b = cl.client.messages.batches.retrieve(r["batch_id"])
        except Exception as e:
            print("  %s (%s): not read: %s" % (r["batch_id"], r.get("doc"), str(e)[:200]))
            continue
        st = str(ce._get(b, "processing_status") or "?")
        print("  %s %-44s %s: %s" % (r["batch_id"], r.get("doc"), st, counts_line(b)))
        if st == "ended":
            ended.append(r)
    if not ended:
        print("VERDICT: %d batch(es) open, none has ended yet; nothing was written" % len(ob))
        print("NEXT: python scripts\\witness_batch.py --status")
        return 0
    if not a.yes:
        print("VERDICT: %d of %d open batch(es) ended (%d requests); nothing was written. A backup first." % (
            len(ended), len(ob), sum(int(r.get("n") or 0) for r in ended)))
        print("NEXT: " + backup_cmd(a))
        print("ALSO: python scripts\\witness_batch.py --collect --yes   (writes their English, with the dashboard idle)")
        return 0
    if a.immutable:
        print("REFUSE: --immutable is a backup; the English is written into the live database")
        print("VERDICT: nothing was written")
        print("NEXT: python scripts\\witness_batch.py --collect --yes")
        return 1
    lock, old = take_lock(Path(a.root), "collect")
    if not lock:
        return lock_refusal(old, "python scripts\\witness_batch.py --collect --yes")
    res, bad = [], []
    try:
        busy, note = writers(Path(a.root))
        if note:
            print("  " + note)
        if busy:
            print("REFUSE: another writer runs: %s. Wait for it." % "; ".join(busy))
            print("VERDICT: not now: another writer runs; nothing was written")
            print("NEXT: python scripts\\witness_batch.py --collect --yes")
            return 1
        print("  the backup made before this (not checked here): " + backup_cmd(a))
        import db_utils
        con = sqlite3.connect(a.db, timeout=30)
        try:
            con.execute("PRAGMA busy_timeout=30000")
            db_utils.ensure_schema(con)
            db_utils.migrate_schema(con)
            with priced_1h():
                for r in ended:
                    try:
                        res.append(collect_one(a, con, cl, r, ledger))
                    except Exception as e:   # one batch's trouble does not stop the others
                        bad.append(r)
                        try:
                            con.rollback()
                        except sqlite3.Error:
                            pass
                        print("  FAILED %s (%s): %s: %s; the others go on; what it wrote is kept, and --collect --yes "
                              "goes on from there" % (r["batch_id"], r.get("doc"), type(e).__name__, str(e)[:300]))
            c = ce.credit(con)
        finally:
            con.close()
    finally:
        free_lock(lock)
    tot = {}
    for r in res:
        for k, v in r["counts"].items():
            tot[k] = tot.get(k, 0) + v
    left = sum(int(r["failed"]) for r in res)
    print("VERDICT: %d batch(es) collected%s: %s; $%.2f metered on the Claude credit at the batch price; %s" % (
        len(res), (", %d failed" % len(bad)) if bad else "", ", ".join("%s %d" % kv for kv in sorted(tot.items()))
        or "nothing", sum(r["spent_usd"] for r in res), ce.credit_line(c)))
    print("NEXT: python scripts\\witness_batch.py %s" % ("--collect --yes" if bad else "--status"))
    if left:
        print("ALSO: %d request(s) were left without English: a later --submit of the witness asks them again" % left)
    print("ALSO: python scripts\\witness_batch.py --all-adopted   (what is left; free)")
    return 1 if bad else 0


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="WITNESS_BATCH_2026_12_11: the e-text witnesses' English by Claude Sonnet "
                                             "through the Message Batches API (English only)")
    ap.add_argument("--doc", default="", help="one witness (<scan>__w_<site>)")
    ap.add_argument("--all-adopted", action="store_true", help="every witness you confirmed (adopt) or released")
    ap.add_argument("--submit", action="store_true", help="send the batch(es); with --usd and --yes")
    ap.add_argument("--collect", action="store_true", help="the ended batches; --yes writes their English")
    ap.add_argument("--status", action="store_true", help="the batches open or pending, Anthropic's unrecorded ones, "
                                                          "the credit")
    ap.add_argument("--forget", default="", metavar="ID", help="close an open batch (its id) or a pending submission "
                                                               "(its set) in the ledger: abandoned")
    ap.add_argument("--record", default="", metavar="BATCH_ID", help="with --set: the batch Anthropic made for a "
                                                                     "pending submission")
    ap.add_argument("--set", default="", help="a pending submission's set (--status prints it)")
    ap.add_argument("--usd", type=float, default=0.0, help="the ceiling of this submission, $")
    ap.add_argument("--yes", action="store_true", help="send (--submit) or write (--collect)")
    ap.add_argument("--reserve", type=float, default=RESERVE_USD, help="$ kept back from the credit (15)")
    ap.add_argument("--force-undecided", action="store_true", help="with --doc: send a witness you have not confirmed")
    ap.add_argument("--include-elsewhere", action="store_true", help="TRANSLATED_ELSEWHERE_2026_12_11: the text-level "
                    "rule as it was: send also the passages already in English elsewhere on the desk (left out "
                    "otherwise; env SA_INCLUDE_ELSEWHERE=1 does the same)")
    ap.add_argument("--include-from", action="append", default=[], metavar="DOC", help="TRANSLATED_ELSEWHERE_2026_12_11: "
                    "this text's English does not count as elsewhere")
    ap.add_argument("--fresh", action="store_true", help="find the passages in English elsewhere again (their map in "
                    "data\\elsewhere\\<doc>.json is kept while the database's time and size are unchanged)")
    ap.add_argument("--both", action="store_true", help="send a witness though its scan has English (one translation "
                                                        "per text otherwise); its own scan and witnesses then do "
                                                        "not count as elsewhere (TRANSLATED_ELSEWHERE_2026_12_11)")
    ap.add_argument("--engine", default=ENGINE, help="anthropic:claude-sonnet-...[@effort] (%s)" % ENGINE)
    ap.add_argument("--limit", type=int, default=0, help="at most N passages a witness (a trial)")
    ap.add_argument("--min-quality", type=float, default=MIN_QUALITY)
    ap.add_argument("--no-skip", action="store_true", help="as translate_passages.py: no should_translate test")
    ap.add_argument("--cache", choices=("1h", "5m", "off"), default="1h", help="the fixed prompt's cache (1h)")
    ap.add_argument("--max-tokens", type=int, default=mt.ANTHROPIC_MAX_TOKENS)
    ap.add_argument("--db", default="", help="the database (data\\context.db)")
    ap.add_argument("--immutable", action="store_true", help="the database is a backup: open it immutable (plans only)")
    ap.add_argument("--root", default=str(ROOT), help="the repository (data\\ is read and written there)")
    ap.add_argument("--ledger", default="", help="data\\witness_batches.jsonl")
    ap.add_argument("--backup-dir", default=os.environ.get("SA_BACKUP_DIR") or r"D:\backups")
    a = ap.parse_args(argv)
    modes = (a.submit, a.collect, a.status, bool(a.forget), bool(a.record))
    if sum(bool(x) for x in modes) > 1:
        ap.error("one of --submit, --collect, --status, --forget, --record")
    if not any(modes[1:]) and bool(a.doc) == bool(a.all_adopted):
        ap.error("--doc <witness> or --all-adopted")
    if a.force_undecided and not a.doc:
        ap.error("--force-undecided only with --doc <witness> (never with --all-adopted)")
    if a.doc and not re.match(r"^[A-Za-z0-9_.\-]+$", a.doc):
        ap.error("--doc <code> (letters, digits, _ . and -)")
    if a.limit < 0 or a.max_tokens < 1:
        ap.error("--limit 0 or more, --max-tokens 1 or more")
    try:
        model, effort = ce.parse_engine(a.engine)
    except ValueError as e:
        ap.error(str(e))
    if not a.engine.startswith(ce.PREFIX) or "sonnet" not in model:
        print("REFUSE: the witnesses are translated by Claude Sonnet (the owner, 11 Dec): --engine %s" % ENGINE)
        print("VERDICT: nothing was done")
        print("NEXT: python scripts\\witness_batch.py --all-adopted")
        return 2
    engine = a.engine
    a.root = str(Path(a.root).resolve())
    root = Path(a.root)
    a.db_given = a.db
    a.db = str(Path(a.db or root / "data" / "context.db").resolve())
    a.ledger = str(Path(a.ledger or root / "data" / "witness_batches.jsonl"))
    if root != ROOT and not os.environ.get("SA_SOURCE_VERDICTS"):
        os.environ["SA_SOURCE_VERDICTS"] = str(root / "data" / "source_verdicts.jsonl")
    tp._PROGRESS_PATH = root / "data" / "translation_progress.json"   # its outcomes go to data\translate_outcomes.jsonl
    if a.forget:
        return run_forget(a)
    if a.record:
        return run_record(a)
    if not Path(a.db).exists():
        print("REFUSE: %s not found" % a.db)
        print("VERDICT: no database")
        print("NEXT: ")
        return 1
    con = sqlite3.connect(_uri(a.db, a.immutable), uri=True, timeout=30)
    try:
        if a.status:
            return run_status(a, con)
        if a.collect:
            return run_collect(a, con)
        cache = a.cache if (a.cache != "off" and fixed_tokens() >= cache_min(model)) else "off"
        return run_plan(a, con, model, effort, engine, cache)
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
