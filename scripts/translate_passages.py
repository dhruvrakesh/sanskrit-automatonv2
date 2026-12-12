#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
translate_passages.py -- Context-aware Sanskrit passage translation.

Phase 4 upgrades:
- Live progress output to data/translation_progress.json (for UI dashboard)
- Runtime config from data/translation_config.json (mid-run model switch + pause)
- Quality threshold gate: skips passages with quality_score below --min-quality
- Gemini 2.5 Flash as default engine

Phase Q (2026-07-20):
- Provenance: writes mt_prompt_version + translated_at + translation_qa with
  every translation (heuristic QA from text_filters.score_translation_quality).
- Supersede, never destroy: when --retranslate overwrites an existing
  translation, the old one is archived to translation_history first.
- --min-quality default raised 0.0 → 0.35: OCR sludge is no longer attempted
  by default (pass --min-quality 0 to restore the old behaviour).

GRETIL_FIRST_P0_2026_12_11 (the owner, 11 Dec: one translation per text; the Gandharva Veda's scan
and its e-text witness were both translated, $18.20 and $19.61): a whole-text run on a scan whose
e-text witness (<doc>__w_<site>) already has the translation, or on a witness whose scan has it,
is refused (exit 4, as the register's hold) with the counts and the commands, unless --both (or
SA_ALLOW_BOTH=1). One verse (--only-page) is never refused. The owner's confirmed decision
(data/witness_confirmed.jsonl, the latest line a scan; SA_WITNESS_CONFIRMED names another file)
lets through the witness it adopts and a scan it keeps as the base ("scan"); the measured decision
(data/witness_decisions.json; SA_WITNESS_DECISIONS) is only named in the refusal.

TRANSLATED_ELSEWHERE_2026_12_11 (the owner, 11 Dec: one translation per passage), the default for a
whole-text English run: this text's passages that scripts/elsewhere.py finds in a full English
elsewhere on the desk (another text, its own scan or witness, the scholarly English), and those
inside a span so translated, are skipped, how many and where said (its map kept in
elsewhere/<doc>.json beside the database while the database's time and size are unchanged). The
rest is then translated without the refusal above, unless its own scan or witness has English on
80% of it or more and more than 2% of this text is not explained (the matching is then in doubt:
the refusal holds). Measured on 11 Dec: 91-100% of the passages known to be translated elsewhere
are found; what is not found is translated again. --include-elsewhere (or SA_INCLUDE_ELSEWHERE=1)
restores the text-level rule as it was; --include-from <doc> lets one text's English not count;
with --both (SA_ALLOW_BOTH=1) the text's own scan and witnesses do not count as elsewhere. A map
that cannot be made: the refusal holds. --only-page, --retranslate, --only-lacuna and the other
languages are as they were; a passage cleared by a heal (translation_history) is never left out.
"""
from __future__ import annotations
import argparse, sqlite3, time, sys, json, os
from pathlib import Path
from datetime import datetime, timezone

try:
    from env_loader import load_env
    load_env()
except Exception:
    pass

from normalize_text import normalize_sanskrit
from text_filters import (should_translate, clean_for_mt,
                          is_translation_boilerplate, score_translation_quality,
                          is_source_echo, salvage_translation,
                          strip_leading_source_echo,   # FILTERS3_2026_09_27
                          load_parked,                 # PARK_ILLEGIBLE_2026_09_27
                          strip_model_chatter, model_chatter)   # LEAK_GUARD_2026_10_19
from infer_mt import translate_batch, PROMPT_VERSION, PROMPT_VERSIONS, QuotaExhausted
from db_utils import ensure_schema, migrate_schema

CONTEXT_WINDOW = 5
RECENT_MAX     = 20

_PROGRESS_PATH = Path("data/translation_progress.json")
_CONFIG_PATH   = Path("data/translation_config.json")


def _read_runtime_cfg():
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_progress(data):
    try:
        _PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _PROGRESS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_PROGRESS_PATH)
    except Exception:
        pass


# TRANSLATION_FILTERS_2026_09_27. Every verse that ends EMPTY after a paid call,
# and every verse whose output was cut back by salvage, is recorded here with
# the model's raw output and the cause. Until now the raw output was thrown
# away, so "valid Sanskrit came back empty" could not be told apart from a
# model refusal, a filter false positive or a copied citation. Append-only,
# one JSON object per line, never raises.
def _log_outcome(rec):
    try:
        path = _PROGRESS_PATH.parent / "translate_outcomes.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = dict(rec, ts=datetime.now(timezone.utc).isoformat())
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _get_doc_meta(con, doc):
    row = con.execute(
        "SELECT id, category FROM docs WHERE code=?", (doc,)
    ).fetchone()
    if not row:
        return {"id": None, "category": None}
    return {"id": row[0], "category": row[1]}


def _fetch_context(con, doc, page_no, idx, n=CONTEXT_WINDOW):
    rows = con.execute("""
        SELECT p.verse_ref, p.text, p.translation, p.page_no, p.idx
        FROM passages p
        JOIN docs d ON d.id = p.doc_id
        WHERE d.code = ?
          AND TRIM(COALESCE(p.translation, '')) <> ''
          AND (p.page_no < ? OR (p.page_no = ? AND p.idx < ?))
        ORDER BY p.page_no DESC, p.idx DESC
        LIMIT ?
    """, (doc, page_no, page_no, idx, n)).fetchall()
    return [
        {"verse_ref": r[0], "text": r[1], "translation": r[2],
         "page_no": r[3], "idx": r[4]}
        for r in reversed(rows)
    ]


def _fetch_context_l10n(con, doc, lang, page_no, idx, n=CONTEXT_WINDOW):
    """Phase HI: preceding TARGET-language rows for the context window, so Hindi
    reads Hindi context (name/register consistency), not English."""
    rows = con.execute("""
        SELECT p.verse_ref, p.text, l.translation, p.page_no, p.idx
        FROM passages p
        JOIN docs d ON d.id = p.doc_id
        JOIN translations_l10n l ON l.passage_id = p.id AND l.lang = ?
        WHERE d.code = ?
          AND TRIM(COALESCE(l.translation, '')) <> ''
          AND (p.page_no < ? OR (p.page_no = ? AND p.idx < ?))
        ORDER BY p.page_no DESC, p.idx DESC
        LIMIT ?
    """, (lang, doc, page_no, page_no, idx, n)).fetchall()
    return [
        {"verse_ref": r[0], "text": r[1], "translation": r[2],
         "page_no": r[3], "idx": r[4]}
        for r in reversed(rows)
    ]


def _update_fts(cur, rowid, text, iast, translation):
    cur.execute("DELETE FROM passages_fts WHERE rowid=?", (rowid,))
    cur.execute(
        "INSERT INTO passages_fts(rowid, text, iast, translation) VALUES(?,?,?,?)",
        (rowid, text or "", iast or "", translation or "")
    )


def _archive_previous_translation(con, cur, rowid, reason="retranslate-overwrite"):
    """Phase Q: move an existing translation into translation_history before it
    is overwritten. No-op if the passage has no non-empty translation."""
    prev = con.execute(
        "SELECT translation, engine, mt_prompt_version, translation_score, "
        "translation_qa, translated_at FROM passages WHERE rowid=?",
        (rowid,),
    ).fetchone()
    if not prev or not (prev[0] or "").strip():
        return False
    cur.execute(
        "INSERT INTO translation_history(passage_id, translation, engine, "
        "mt_prompt_version, translation_score, translation_qa, translated_at, reason) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (rowid, prev[0], prev[1], prev[2], prev[3], prev[4], prev[5], reason),
    )
    return True


# TRANSLATE_DEBRIS_GUARD_2026_10_04 -------------------------------------------
def _source_state(doc):
    """REPAIR_HEAL_2026_10_11: the text's latest record in data/source_verdicts.jsonl (repair_text.py's
    register), or None. SA_SOURCE_VERDICTS names another file (the tests)."""
    p = Path(os.environ.get("SA_SOURCE_VERDICTS") or (Path(__file__).resolve().parent.parent / "data" / "source_verdicts.jsonl"))
    last = None
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("doc") == doc:
                    last = r
    except OSError:
        return None
    return last


def _hold_message(doc):
    """HOLD_2026_10_14: the refusal when the register has this text withdrawn or set aside, else None. Its pages are
    kept, and one page (--only-page) is never held. Exit 4, so that the Library does not take it for the debris
    guard's hold (exit 3)."""
    st = _source_state(doc) or {}
    if st.get("status") not in ("withdrawn", "set_aside"):
        return None
    w = st["status"] == "withdrawn"
    return ("REFUSING (HOLD_2026_10_14): %s is %s in data/source_verdicts.jsonl (%s: %s). Nothing was sent. A better "
            "%s first.\n  Translate it anyway: add --allow-held (dashboard: set SA_ALLOW_HELD=1)."
            % (doc, "withdrawn from the site" if w else "set aside", str(st.get("at") or "?")[:16],
               st.get("reason") or "", "source" if w else "scan"))


def _witness_confirmed(path=None):
    """GRETIL_FIRST_P0_2026_12_11: the owner's confirmed decisions (data/witness_confirmed.jsonl, witness_first.py
    --confirm): {scan: {"key": "adopt" or "scan", "witness"}}, the latest line a scan; a null key unconfirms. A file
    missing or unreadable: none. SA_WITNESS_CONFIRMED names another file (the tests)."""
    p = Path(path or os.environ.get("SA_WITNESS_CONFIRMED")
             or (Path(__file__).resolve().parent.parent / "data" / "witness_confirmed.jsonl"))
    out = {}
    try:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("doc"):
                out[str(r["doc"])] = {"key": r.get("key") if r.get("key") in ("adopt", "scan") else "",
                                      "witness": str(r.get("witness") or "")}
    except OSError:
        pass
    return {k: v for k, v in out.items() if v["key"]}


def _witness_measured(path=None):
    """GRETIL_FIRST_P0_2026_12_11: witness_first.py's measured keys (data/witness_decisions.json, "texts"): {scan or
    witness: adopt, scan, unsure or none}; a scan with several witnesses is "scan" only when every one says so. Named,
    never acted on; a file missing or unreadable: none. SA_WITNESS_DECISIONS names another file (the tests)."""
    p = Path(path or os.environ.get("SA_WITNESS_DECISIONS")
             or (Path(__file__).resolve().parent.parent / "data" / "witness_decisions.json"))
    rank = {"adopt": 0, "unsure": 1, "none": 2, "scan": 3}
    out = {}
    try:
        rows = json.loads(p.read_text(encoding="utf-8")).get("texts") or []
    except (OSError, ValueError, AttributeError):
        return out
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get("key") in rank:
            for k in (r.get("doc"), r.get("witness")):
                if k and rank[r["key"]] < rank.get(out.get(str(k)), 9):
                    out[str(k)] = r["key"]
    return out


def _one_translation(con, doc, lang="en", confirmed=None, measured=None):
    """GRETIL_FIRST_P0_2026_12_11: one translation per text. A scan (X) and its e-text witnesses (X__w_<site>) are
    one text. The refusal when the other copy already has the translation asked for, else None: for English, its
    English; for another language, its rows in that language, or its English when this copy has none (the other
    copy is the one translated). The owner's confirmed decision lets through the witness adopted ("adopt": the copy
    to translate now) and a scan kept as the base ("scan"). confirmed {scan: {key, witness}} and measured {doc: key}
    are read from their files when not given."""
    if "__w_" in doc:
        others = [doc.split("__w_")[0]]
    else:
        others = [c for (c,) in con.execute("SELECT code FROM docs WHERE substr(code, 1, ?) = ?",
                                            (len(doc) + 4, doc + "__w_"))]
    if not others:
        return None
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    scope = "AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if "text_type" in cols else ""
    l10n = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='translations_l10n'").fetchone())

    def counts(code):
        r = con.execute("SELECT COUNT(*), SUM(CASE WHEN TRIM(COALESCE(p.translation,'')) <> '' THEN 1 ELSE 0 END) "
                        "FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ? %s" % scope, (code,)).fetchone()
        ln = 0
        if lang != "en" and l10n:
            ln = con.execute("SELECT COUNT(DISTINCT l.passage_id) FROM translations_l10n l JOIN passages p ON "
                             "p.id = l.passage_id JOIN docs d ON d.id = p.doc_id WHERE d.code = ? AND l.lang = ? AND "
                             "TRIM(COALESCE(l.translation,'')) <> '' %s" % scope, (code, lang)).fetchone()[0]
        return int(r[0] or 0), int(r[1] or 0), int(ln or 0)
    mine = counts(doc)
    for o in others:
        n, en, ln = counts(o)
        if not n:
            continue
        if (en if lang == "en" else (ln or (en and not mine[1]))):
            scan = o if "__w_" in doc else doc
            c = (_witness_confirmed() if confirmed is None else confirmed).get(scan) or {}
            if "__w_" in doc and c.get("key") == "adopt" and c.get("witness") in ("", doc):
                return None   # the owner adopted this witness: the copy to translate now
            if "__w_" not in doc and c.get("key") == "scan":
                return None   # the owner keeps the scan as the base
            m = (_witness_measured() if measured is None else measured)
            m = m.get(doc) or m.get(scan) or ""
            want = "adopt" if "__w_" in doc else "scan"   # what lets this copy through
            cmd = "python scripts\\witness_first.py --confirm %s%s" % (scan, "" if m == want else " --as %s" % want)
            said = ("confirmed: %s%s" % (c["key"], (" (%s)" % c["witness"]) if c.get("witness") not in ("", doc) else "")
                    if c.get("key") else ("measured: %s, not yet confirmed: %s" % (m, cmd)) if m else
                    "no decision yet: compare first (below), then confirm on /witness-first")
            what = ("the e-text witness of the scan %s" % o) if "__w_" in doc else ("the scan of the e-text witness %s" % o)
            lng = "English" if lang == "en" else lang
            return ("REFUSING (GRETIL_FIRST_P0_2026_12_11): one translation per text (the owner, 11 Dec). %s is %s; %s "
                    "has English on %d of its %d passages%s; %s has English on %d of %d%s. The decision: %s. Nothing "
                    "was sent.\n"
                    "  The e-text first: python scripts\\witness_first.py --doc %s   (compares the two; free)\n"
                    "  %s has the %s already; to translate %s as well: python scripts\\translate_passages.py --doc %s%s "
                    "--both   (dashboard: set SA_ALLOW_BOTH=1)"
                    % (doc, what, o, en, n, (", %s on %d" % (lang, ln)) if lang != "en" else "", doc, mine[1], mine[0],
                       (", %s on %d" % (lang, mine[2])) if lang != "en" else "", said, scan, o, lng, doc, doc,
                       (" --lang %s" % lang) if lang != "en" else ""))
    return None


def _elsewhere_on(args):
    """TRANSLATED_ELSEWHERE_2026_12_11: one translation per passage, for a whole-text English run (not --only-page,
    --retranslate or --only-lacuna), unless --include-elsewhere or SA_INCLUDE_ELSEWHERE=1."""
    return not (args.only_page is not None or (args.lang or "en").strip() != "en" or args.retranslate
                or args.only_lacuna or args.include_elsewhere
                or os.environ.get("SA_INCLUDE_ELSEWHERE", "").strip().lower() in ("1", "true", "yes"))


def _elsewhere_map(con, args):
    """TRANSLATED_ELSEWHERE_2026_12_11: scripts/elsewhere.py's map of this text's passages without English that are
    in a full English elsewhere on the desk (kept in elsewhere/<doc>.json beside the database while its time and size
    are unchanged); with --both (SA_ALLOW_BOTH=1) its own scan and witnesses do not count, nor the texts of
    --include-from. None when it cannot be made (said)."""
    try:
        import elsewhere as _elsewhere_mod
        both = args.both or os.environ.get("SA_ALLOW_BOTH", "") in ("1", "true", "yes")
        ex = (_elsewhere_mod.partners(con, args.doc) if both else []) + list(args.include_from or [])
        res = _elsewhere_mod.for_docs(con, args.db, [args.doc], cache_dir=Path(args.db).resolve().parent / "elsewhere",
                                      exclude={args.doc: ex} if ex else None)[args.doc]
    except Exception as e:
        print("  [ELSEWHERE] the passages in English elsewhere could not be found (%s: %s)"
              % (type(e).__name__, str(e)[:200]))
        return None
    print("  [ELSEWHERE] one translation per passage (TRANSLATED_ELSEWHERE_2026_12_11): %d of this text's %d "
          "passage(s) without English are left out (found %d, inside translated spans %d, scholarly %d; %s)" % (
              res.get("left_out", 0), res["candidates"], res["found"], res.get("span", 0), res.get("scholar", 0),
              ("its map of %s, kept" % res.get("as_of")) if res.get("kept") else
              ("found in %.1f s" % float(res.get("seconds") or 0))))
    return res


def _elsewhere_hold(con, doc, res):
    """TRANSLATED_ELSEWHERE_2026_12_11: why the text-level refusal still holds ("" when the passages answer for it):
    no map, or elsewhere.text_level (its own scan or witness has English on 80% of it or more, and more than 2% of
    this text is not explained)."""
    if res is None:
        return "the passages in English elsewhere could not be found"
    try:
        import elsewhere as _elsewhere_mod
        return _elsewhere_mod.text_level(con, doc, res)
    except Exception as e:
        return "the text-level measure failed (%s: %s)" % (type(e).__name__, str(e)[:200])


def _leave_out_elsewhere(todo, res, doc):
    """TRANSLATED_ELSEWHERE_2026_12_11: (todo less its passages in English elsewhere, {"found": n, "span": n,
    "scholar": n} left out); each text where they are is said, with its pages."""
    m = res.get("map") or {}
    keep, by, kinds = [], {}, {"found": 0, "span": 0, "scholar": 0}
    for t in todo:
        e = m.get(t[0])
        if e is None:
            keep.append(t)
            continue
        how = (list(e) + [None, "found"])[3] or "found"
        kinds[how] = kinds.get(how, 0) + 1
        r = by.setdefault(e[0], [0, e[1], e[1], 0])
        r[0], r[1], r[2] = r[0] + 1, min(r[1], e[1]), max(r[2], e[1])
        r[3] += how == "span"
    for o, (n, p1, p2, sp) in sorted(by.items(), key=lambda kv: (-kv[1][0], kv[0])):
        print("  [ELSEWHERE] %d verse(s) skipped: already in English in %s (%s)%s"
              % (n, o, ("page %s" % p1) if p1 == p2 else ("pages %s-%s" % (p1, p2)),
                 ("; %d of them inside translated spans" % sp) if sp else ""))
    if by:
        print("  [ELSEWHERE] python scripts\\elsewhere.py --doc %s --list shows each; --include-elsewhere (or "
              "SA_INCLUDE_ELSEWHERE=1) translates them as well" % doc)
    return keep, kinds


def _debris_guard(con, doc, debris_max, inbox=None):
    """A refusal message when the doc's stored text is repairable Tesseract debris, else None."""
    _st = _source_state(doc)   # REPAIR_HEAL_2026_10_11: "translate as is" was decided for this text
    if _st and _st.get("status") == "translate_as_is":
        print("debris guard: %s is to be translated as is (data/source_verdicts.jsonl, %s: %s)"
              % (doc, str(_st.get("at") or "?")[:16], _st.get("reason") or ""))
        return None
    import re as _re
    junk = _re.compile(r"(?<![A-Za-z])[A-Za-z][A-Za-z'!\"]{1,}")     # = diag_hindi_ab.JUNK
    dev = _re.compile(r"[\u0900-\u097f]")
    cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    eng = "p.ocr_engine" if "ocr_engine" in cols else "NULL"
    scope = ("AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if "text_type" in cols else "")
    n = dn = bad = vis = 0
    for text, oe in con.execute(f"""SELECT p.text, {eng} FROM passages p JOIN docs d ON d.id = p.doc_id
                                    WHERE d.code = ? {scope}""", (doc,)):
        n += 1
        vis += 1 if "vision" in (oe or "").lower() else 0
        if len(dev.findall(text or "")) >= 8:
            dn += 1
            bad += 1 if junk.search(text) else 0
    if not dn:
        return None
    share, vshare = 100.0 * bad / dn, 100.0 * vis / max(1, n)
    inbox = Path(inbox or os.environ.get("SA_INBOX_DIR") or Path(__file__).resolve().parent.parent / "inbox")
    rx = _re.compile(r"^%s_\d{4}\.pdf$" % _re.escape(doc), _re.I)
    pdfs = sum(1 for p in inbox.iterdir() if rx.match(p.name)) if inbox.is_dir() else 0
    if share <= debris_max or vshare >= 50.0 or not pdfs:
        return None
    return ("REFUSING (TRANSLATE_DEBRIS_GUARD_2026_10_04): %.1f%% of %s's passages carry Tesseract debris "
            "(Latin letters inside Devanagari; vision text measures 0-2%%), %.0f%% come from vision OCR, and inbox "
            "holds %d page PDF(s), so the source can be repaired first. Translating now pays for text that "
            "consensus will replace.\n  Next (plan, no spend): python scripts\\ocr_consensus.py --doc %s "
            "--threshold 101 --include-unassessed\n  Translate anyway: add --allow-debris "
            "(dashboard: set SA_ALLOW_DEBRIS=1)." % (share, doc, vshare, pdfs, doc))


def main():
    global _PROGRESS_PATH, _CONFIG_PATH  # declared before first use (Python 3.12+)
    ap = argparse.ArgumentParser(description="Translate Sanskrit passages")
    ap.add_argument("--db",           default="data/context.db")
    ap.add_argument("--doc",          required=True)
    ap.add_argument("--since-page",   type=int,   default=1)
    ap.add_argument("--until-page",   type=int,   default=999999)
    ap.add_argument("--sleep",        type=float, default=0.6)
    ap.add_argument("--engine",       default=None,
                    help="e.g. gemini:gemini-2.5-flash. Overridable mid-run via config JSON.")
    ap.add_argument("--no-skip",      action="store_true")
    ap.add_argument("--min-dev",      type=float, default=0.05)
    ap.add_argument("--min-quality",  type=float, default=0.35,
                    help="Skip passages with quality_score below this. "
                         "Default 0.35 (Phase Q) — skips bad OCR. "
                         "Pass 0 to disable the gate entirely.")
    ap.add_argument("--limit",        type=int,   default=None)
    ap.add_argument("--only-page",    type=int,   default=None,
                    help="restrict to a single page_no (used by the reader's "
                         "per-verse on-demand translate)")
    ap.add_argument("--only-idx",     type=int,   default=None,
                    help="with --only-page, restrict to that single verse's idx")
    ap.add_argument("--context",      type=int,   default=CONTEXT_WINDOW)
    ap.add_argument("--retranslate",  action="store_true",
                    help="Also process passages that already have a translation. "
                         "The old translation is archived to translation_history "
                         "before being replaced (Phase Q).")
    ap.add_argument("--max-consecutive-failures", type=int, default=15,
                    help="Abort the run after this many consecutive empty/"
                         "failed translations (0 = never abort). Catches "
                         "quota exhaustion and bad-source docs instead of "
                         "grinding through hundreds of doomed calls.")
    ap.add_argument("--lang", default="en",
                    help="Target language. 'en' (default) writes passages."
                         "translation as always. 'hi' (Phase HI) translates "
                         "Sanskrit->Hindi DIRECTLY and writes translations_l10n; "
                         "a QA-passed English, when one exists, is passed only as "
                         "a meaning reference. Decision 2026-09-27 "
                         "(TRANSLATION_FILTERS2_2026_09_27): direct sa->hi for "
                         "fidelity; --require-anchor restores English gating.")
    ap.add_argument("--anchor-min-qa", type=float, default=0.6,
                    help="For --lang != en: when a QA-passed English translation "
                         "exists (translation_qa >= this), pass it to the model "
                         "as a meaning reference. English is an OPTIONAL aid, not "
                         "a prerequisite — Sanskrit is translated directly.")
    ap.add_argument("--require-anchor", action="store_true",
                    help="For --lang != en: STRICT mode — only translate passages "
                         "that already have a QA-passed English translation "
                         "(>= --anchor-min-qa). Use when you want Hindi gated to "
                         "English-validated passages only. Default: translate all "
                         "translatable Sanskrit directly, English used when present.")
    ap.add_argument("--progress",     default=str(_PROGRESS_PATH))
    ap.add_argument("--config",       default=str(_CONFIG_PATH))
    ap.add_argument("--park-after", type=int, default=2,
                    help="PARK_ILLEGIBLE_2026_09_27: skip a verse whose answer under the "
                         "current prompt was only the lacuna token on this many runs "
                         "(same source text). It needs re-OCR, not another call.")
    ap.add_argument("--allow-debris", action="store_true",
                    help="TRANSLATE_DEBRIS_GUARD_2026_10_04: translate even when the source is repairable "
                         "Tesseract debris (env SA_ALLOW_DEBRIS=1 does the same)")
    ap.add_argument("--allow-held", action="store_true",
                    help="HOLD_2026_10_14: translate a whole text the register (data/source_verdicts.jsonl) has "
                         "withdrawn or set aside (env SA_ALLOW_HELD=1 does the same)")
    ap.add_argument("--both", action="store_true",
                    help="GRETIL_FIRST_P0_2026_12_11: translate this text though its other copy (its scan, or its "
                         "e-text witness) has the translation already (env SA_ALLOW_BOTH=1 does the same)"
                         "; its own copies then do not count as elsewhere (TRANSLATED_ELSEWHERE_2026_12_11)")
    ap.add_argument("--include-elsewhere", action="store_true",
                    help="TRANSLATED_ELSEWHERE_2026_12_11: the text-level rule as it was: translate also the "
                         "passages already in English elsewhere on the desk (env SA_INCLUDE_ELSEWHERE=1 does the same)")
    ap.add_argument("--include-from", action="append", default=[], metavar="DOC",
                    help="TRANSLATED_ELSEWHERE_2026_12_11: this text's English does not count as elsewhere")
    ap.add_argument("--debris-max", type=float, default=float(os.environ.get("SA_DEBRIS_MAX") or 30.0),
                    help="TRANSLATE_DEBRIS_GUARD_2026_10_04: refuse above this %% of debris passages")
    ap.add_argument("--reference", choices=["auto", "none"], default="auto",
                    help="HI_PROMPT_FILE_2026_10_03: Hindi only. none = do not show the model the "
                         "English of the verse (prompt version gains +noref).")
    ap.add_argument("--only-lacuna", action="store_true",
                    help="HI_PROMPT_FILE_2026_10_03: re-translate only rows whose stored translation "
                         "carries the lacuna mark; implies --retranslate (old rows are archived).")
    ap.add_argument("--retry-illegible", action="store_true",
                    help="ask parked verses again anyway (this run only)")
    args = ap.parse_args()
    if args.only_lacuna:   # HI_PROMPT_FILE_2026_10_03
        args.retranslate = True

    _PROGRESS_PATH = Path(args.progress)
    _CONFIG_PATH   = Path(args.config)

    # busy_timeout: Python's default is 5s. Match db_utils' 30s so a brief overlap with
    # another writer (a maintenance tick, a heal, the dashboard) WAITS instead of raising
    # "database is locked" mid-run. Purely additive — never changes what is written.
    con = sqlite3.connect(args.db, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    ensure_schema(con)
    migrate_schema(con)

    doc_meta = _get_doc_meta(con, args.doc)
    if doc_meta["id"] is None:
        print(f"ERROR: doc '{args.doc}' not found in DB")
        sys.exit(1)
    if (args.only_page is None and not args.allow_held
            and os.environ.get("SA_ALLOW_HELD", "") not in ("1", "true", "yes")):   # HOLD_2026_10_14 (SCHOLAR_2026_10_14)
        _held = _hold_message(args.doc)
        if _held:
            print(_held)
            sys.exit(4)
    _twice = None
    if (args.only_page is None and not args.both
            and os.environ.get("SA_ALLOW_BOTH", "") not in ("1", "true", "yes")):   # GRETIL_FIRST_P0_2026_12_11
        _twice = _one_translation(con, args.doc, (args.lang or "en").strip())
        if _twice and not _elsewhere_on(args):   # TRANSLATED_ELSEWHERE_2026_12_11: else decided after the guards
            print(_twice)
            sys.exit(4)
    if (args.only_page is None and not args.allow_debris
            and os.environ.get("SA_ALLOW_DEBRIS", "") not in ("1", "true", "yes")):   # TRANSLATE_DEBRIS_GUARD_2026_10_04
        _msg = _debris_guard(con, args.doc, args.debris_max)
        if _msg:
            print(_msg)
            sys.exit(3)
    _elsewhere = _elsewhere_map(con, args) if _elsewhere_on(args) else None   # TRANSLATED_ELSEWHERE_2026_12_11
    if _twice:   # TRANSLATED_ELSEWHERE_2026_12_11: the text-level refusal, unless the passages answer for it
        _hold = _elsewhere_hold(con, args.doc, _elsewhere)
        if _hold:
            print(_twice)
            print("  [ELSEWHERE] the text-level rule holds: %s" % _hold)
            sys.exit(4)
        print("  [ELSEWHERE] GRETIL_FIRST_P0_2026_12_11 would refuse this text (its other copy has English): one "
              "translation per passage instead: its passages in English elsewhere are skipped (below); "
              "--include-elsewhere restores the refusal")

    base_engine = args.engine or None

    cols          = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    has_verse_ref = "verse_ref"          in cols
    has_chapter   = "chapter"            in cols
    has_chandas   = "chandas"            in cols
    has_text_type = "text_type"          in cols
    has_iast      = "iast"               in cols
    has_eng_col   = "engine"             in cols
    has_tr_score  = "translation_score"  in cols

    TGT = (args.lang or "en").strip()
    # 'both' is NOT a language — it means "English then Hindi" and must be run via
    # translate_both.py (two passes). If it ever reaches here it would be treated as
    # an l10n target and file English under lang='both', leaving passages.translation
    # empty. Refuse it loudly rather than corrupt silently (2026-08-28).
    if TGT == "both":
        print("ERROR: --lang both is invalid. Use translate_both.py (runs en then hi), "
              "or pass --lang en / --lang hi.")
        sys.exit(2)
    IS_L10N = TGT != "en"   # Phase HI: additional-language mode → translations_l10n
    if IS_L10N and args.reference == "none":   # HI_PROMPT_FILE_2026_10_03
        # A distinct prompt version: the cache key and mt_prompt_version both carry it,
        # so an answer made WITH the English reference is never served as one without.
        PROMPT_VERSIONS[TGT] = PROMPT_VERSIONS.get(TGT, PROMPT_VERSION) + "+noref"

    # Single-verse mode (reader's on-demand translate): pin the page range to the
    # one page and add an idx filter used by both the en and l10n selects below.
    if args.only_page is not None:
        args.since_page = args.until_page = args.only_page
    _idx_sql = "AND p.idx = ?" if args.only_idx is not None else ""

    extra_cols = ", ".join([
        c for c in
        ["p.verse_ref", "p.chapter", "p.chandas", "p.text_type", "p.iast", "p.quality_score"]
        if c.split(".")[1] in cols
    ])
    if extra_cols:
        extra_cols = ", " + extra_cols

    if IS_L10N:
        # Translate Sanskrit DIRECTLY to the target language. Hindi is closer to
        # Sanskrit than English, so no English detour is needed. A QA-passed
        # English translation, WHEN it exists, is carried as an optional meaning
        # reference (last selected column) — but its absence never blocks a verse.
        # --require-anchor restores the strict "only where good English exists" gate.
        params = [args.doc]
        where_extra = []
        if args.require_anchor:
            where_extra.append("TRIM(COALESCE(p.translation,'')) <> ''")
            where_extra.append("COALESCE(p.translation_qa, 1.0) >= ?")
            params.append(args.anchor_min_qa)
        if args.only_lacuna:   # HI_PROMPT_FILE_2026_10_03
            where_extra.append("EXISTS (SELECT 1 FROM translations_l10n l2 WHERE l2.passage_id=p.id "
                               "AND l2.lang=? AND l2.translation LIKE ?)")
            params.extend([TGT, "%[\u0905\u0938\u094d\u092a\u0937\u094d\u091f]%"])
        if not args.retranslate:
            where_extra.append("NOT EXISTS (SELECT 1 FROM translations_l10n l "
                               "WHERE l.passage_id=p.id AND l.lang=?)")
            params.append(TGT)
        params += [args.since_page, args.until_page]
        if args.only_idx is not None:
            params.append(args.only_idx)
        where_extra_sql = ("AND " + " AND ".join(where_extra) + " ") if where_extra else ""
        rows = list(con.execute(
            f"""SELECT p.rowid, p.page_no, p.idx, p.text{extra_cols},
                       COALESCE(p.translation_qa, 0.0) AS eng_qa, p.translation AS eng_ref
                FROM passages p
                JOIN docs d ON d.id = p.doc_id
                WHERE d.code = ?
                  {where_extra_sql}
                  AND p.page_no BETWEEN ? AND ?
                  {_idx_sql}
                  AND COALESCE(p.text_type, 'mula') NOT IN ('noise', 'frontmatter')
                ORDER BY p.page_no, p.idx""",
            params,
        ))
    else:
        translation_filter = ("AND p.translation LIKE '%[ILLEGIBLE]%'" if args.only_lacuna  # HI_PROMPT_FILE_2026_10_03
                              else "" if args.retranslate
                              else "AND COALESCE(TRIM(p.translation),'')=''")
        en_params = [args.doc, args.since_page, args.until_page]
        if args.only_idx is not None:
            en_params.append(args.only_idx)
        rows = list(con.execute(
            f"""SELECT p.rowid, p.page_no, p.idx, p.text{extra_cols}
                FROM passages p
                JOIN docs d ON d.id = p.doc_id
                WHERE d.code = ?
                  {translation_filter}
                  AND p.page_no BETWEEN ? AND ?
                  {_idx_sql}
                  AND COALESCE(p.text_type, 'mula') NOT IN ('noise', 'frontmatter')
                ORDER BY p.page_no, p.idx""",
            en_params,
        ))

    if not rows:
        # No ingested passages exist for this doc at all — this is NOT a completed
        # translation. It almost always means the doc's page-PDFs have not been
        # OCR'd + ingested yet (e.g. a freshly-split book). Report that distinctly
        # so the UI can say "run OCR + Ingest first" instead of a misleading "done".
        print(f"[NOTHING] doc {args.doc!r} has 0 ingested passages — "
              f"run OCR then Ingest before translating.")
        _write_progress({
            "status": "empty", "reason": "no_passages", "doc": args.doc,
            "message": "No ingested text for this document yet — run OCR, then "
                       "Ingest, then Translate.",
            "verses_done": 0, "verses_total": 0,
            "skipped_quality": 0, "errors": 0, "recent": [],
        })
        return

    # PARK_ILLEGIBLE_2026_09_27: verses answered only with the lacuna token
    # on --park-after runs (current prompt, same source) are not asked again.
    parked = {} if (args.retranslate or args.retry_illegible) else load_parked(
        _PROGRESS_PATH.parent / "translate_outcomes.jsonl", TGT,
        PROMPT_VERSIONS.get(TGT, PROMPT_VERSION), args.park_after)
    n_parked = 0
    todo = []
    for row in rows:
        rowid, page_no, idx, text = row[0], row[1], row[2], row[3]
        # In l10n mode the last two selected columns are the English anchor's
        # QA score and text. English is used as a reference ONLY when QA-passed;
        # its absence never blocks the verse (direct Sanskrit→target translation).
        eng_ref = row[-1] if IS_L10N else None
        eng_qa  = row[-2] if IS_L10N else None
        use_ref = bool(IS_L10N and args.reference != "none"   # HI_PROMPT_FILE_2026_10_03
                       and eng_ref and str(eng_ref).strip()
                       and (eng_qa or 0.0) >= args.anchor_min_qa)
        meta_row_end = (len(row) - 2) if IS_L10N else len(row)
        rest = {
            "verse_ref":     row[4]  if has_verse_ref and meta_row_end > 4 else None,
            "chapter":       row[5]  if has_chapter   and meta_row_end > 5 else None,
            "chandas":       row[6]  if has_chandas   and meta_row_end > 6 else None,
            "text_type":     row[7]  if has_text_type and meta_row_end > 7 else None,
            "iast":          row[8]  if has_iast      and meta_row_end > 8 else None,
            "quality_score": row[9]  if meta_row_end > 9  else 0.0,
            "eng_ref":       eng_ref if use_ref else None,
        }
        normed  = normalize_sanskrit(text or "")
        if not args.no_skip and not should_translate(normed, min_dev=args.min_dev):
            continue
        cleaned = clean_for_mt(normed)
        if not cleaned:
            continue
        if parked and (rowid, cleaned[:2000]) in parked:   # PARK_ILLEGIBLE_2026_09_27
            n_parked += 1
            continue
        todo.append((rowid, page_no, idx, cleaned, rest))

    _el_left = {}
    if _elsewhere is not None and todo:   # TRANSLATED_ELSEWHERE_2026_12_11
        todo, _el_left = _leave_out_elsewhere(todo, _elsewhere, args.doc)

    if args.limit:
        todo = todo[:args.limit]

    print(f"doc={args.doc!r}  engine={base_engine or 'default'}  lang={TGT}  "
          f"todo={len(todo)} verses  min_quality={args.min_quality}  "
          f"prompt={PROMPT_VERSIONS.get(TGT, PROMPT_VERSION)}"
          + (("  [strict: English-gated]" if args.require_anchor
              else "  [direct Sa->{}, English used as reference when present]".format(TGT))
             if IS_L10N else ""))
    if n_parked:   # PARK_ILLEGIBLE_2026_09_27
        print(f"  [PARKED] {n_parked} verse(s) skipped: only the lacuna token on "
              f"{args.park_after}+ runs under this prompt - re-OCR them, or pass "
              f"--retry-illegible")
    if not todo and sum(_el_left.values()):   # TRANSLATED_ELSEWHERE_2026_12_11: done, not to be asked again today
        _say = ("nothing to translate: %d left out (elsewhere), %d inside translated spans"
                % (_el_left.get("found", 0) + _el_left.get("scholar", 0), _el_left.get("span", 0)))
        print("[NOTHING] doc %r: %s; --include-elsewhere translates them as well" % (args.doc, _say))
        _write_progress({
            "status": "empty", "reason": "nothing_todo", "doc": args.doc,
            "message": "Nothing to translate in %s: %s (TRANSLATED_ELSEWHERE_2026_12_11)." % (TGT, _say),
            "verses_done": 0, "verses_total": 0,
            "skipped_quality": 0, "errors": 0, "recent": [],
        })
        return
    if not todo:
        # Passages exist, but none are translatable right now: either every verse
        # already has a translation in this language, or the remaining source text
        # is illegible OCR that should be re-OCR'd rather than translated. Distinct
        # from "no_passages" so the UI gives the right next step.
        print(f"[NOTHING] doc {args.doc!r}: 0 translatable verses "
              f"(all already translated in {TGT}, or remaining source is illegible).")
        _write_progress({
            "status": "empty", "reason": "nothing_todo", "doc": args.doc,
            "message": f"Nothing to translate in {TGT}: every verse is already "
                       f"translated, or the remaining source is illegible OCR "
                       f"(re-OCR rather than translate).",
            "verses_done": 0, "verses_total": 0,
            "skipped_quality": 0, "errors": 0, "recent": [],
        })
        return

    started_at   = datetime.now(timezone.utc).isoformat()
    cur          = con.cursor()
    ok_count     = 0
    skip_quality = 0
    err_count    = 0
    consec_fail  = 0   # consecutive empty/failed results (streak breaker)
    aborted      = None
    recent       = []
    empty_by     = {}   # TRANSLATION_FILTERS_2026_09_27: cause -> count

    _write_progress({
        "status": "running",
        "doc": args.doc,
        "engine": base_engine or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash"),
        "started_at": started_at,
        "updated_at": started_at,
        "verses_done": 0,
        "verses_total": len(todo),
        "skipped_quality": 0,
        "errors": 0,
        "current_page": None,
        "current_idx": None,
        "current_text": None,
        "current_translation": None,
        "current_quality": None,
        "min_quality": args.min_quality,
        "recent": [],
    })

    for i, (rowid, page_no, idx, cleaned, meta_row) in enumerate(todo, 1):
        try:
            # Read runtime config (engine switch / pause / skip list)
            cfg = _read_runtime_cfg()

            # Handle pause
            if cfg.get("paused"):
                print(f"  [PAUSED] waiting for resume...")
                _write_progress({
                    "status": "paused", "doc": args.doc,
                    "engine": cfg.get("engine", base_engine or ""),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "verses_done": ok_count, "verses_total": len(todo),
                    "skipped_quality": skip_quality, "errors": err_count,
                    "current_page": page_no, "current_idx": idx,
                    "current_text": cleaned[:200],
                    "current_translation": None,
                    "current_quality": meta_row.get("quality_score"),
                    "min_quality": args.min_quality,
                    "recent": recent,
                })
                while True:
                    time.sleep(2)
                    cfg = _read_runtime_cfg()
                    if not cfg.get("paused"):
                        print("  [RESUMED]")
                        break

            # User-skipped rowids (set from Queue tab)
            if rowid in cfg.get("skip_rowids", []):
                print(f"  [SKIP-UI] p{page_no}.{idx}: skipped by user")
                skip_quality += 1
                continue

            # Mid-run engine and threshold from runtime config
            active_engine      = cfg.get("engine") or base_engine or None
            active_min_quality = cfg.get("min_quality", args.min_quality)

            # Quality threshold gate
            quality = float(meta_row.get("quality_score") or 0.0)
            if active_min_quality > 0.0 and quality > 0.0 and quality < active_min_quality:
                print(f"  [SKIP-QUALITY] p{page_no}.{idx}: "
                      f"quality={quality:.3f} < {active_min_quality:.3f} "
                      f"-- OCR quality too low for accurate translation")
                skip_quality += 1
                _write_progress({
                    "status": "running", "doc": args.doc,
                    "engine": active_engine or "",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "verses_done": ok_count, "verses_total": len(todo),
                    "skipped_quality": skip_quality, "errors": err_count,
                    "current_page": page_no, "current_idx": idx,
                    "current_text": cleaned[:200],
                    "current_translation": (
                        f"[SKIPPED -- quality {quality:.2f} below threshold {active_min_quality:.2f}]"
                    ),
                    "current_quality": quality,
                    "min_quality": active_min_quality,
                    "recent": recent,
                })
                time.sleep(0.05)
                continue

            # Write "translating now" state
            _write_progress({
                "status": "running", "doc": args.doc,
                "engine": active_engine or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash"),
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "verses_done": ok_count, "verses_total": len(todo),
                "skipped_quality": skip_quality, "errors": err_count,
                "current_page": page_no, "current_idx": idx,
                "current_text": cleaned[:400],
                "current_translation": "translating...",
                "current_quality": quality,
                "current_context_n": 0,
                "min_quality": active_min_quality,
                "recent": recent,
            })

            # Fetch context + translate. In l10n mode the context window is the
            # preceding TARGET-language rows (Hindi context for Hindi
            # consistency), and the verified English is passed as the anchor.
            if IS_L10N:
                context_verses = _fetch_context_l10n(con, args.doc, TGT, page_no, idx, n=args.context)
            else:
                context_verses = _fetch_context(con, args.doc, page_no, idx, n=args.context)

            outs = translate_batch(
                con,
                [cleaned],
                engine=active_engine,
                src="sa", tgt=TGT,
                iast_list=[meta_row.get("iast") or ""],
                context_list=[context_verses] if context_verses else None,
                reference_list=[meta_row.get("eng_ref")] if IS_L10N else None,
                doc_code=args.doc,
                category=doc_meta["category"],
                chapters=[meta_row.get("chapter")],
                verse_refs=[meta_row.get("verse_ref")],
                chandas_list=[meta_row.get("chandas")],
                text_types=[meta_row.get("text_type")],
            )
            translation = outs[0] if outs else ""
            raw_out = translation      # TRANSLATION_FILTERS_2026_09_27
            empty_why = None if translation else "model-empty"
            if translation:   # LEAK_GUARD_2026_10_19: the model's words to us are not the translation
                _unchat, _what = strip_model_chatter(translation)
                if _what:
                    print(f"  [UNCHATTER] p{page_no}.{idx}: dropped the model's {_what}")
                    translation = _unchat
                _chat = model_chatter(translation)
                if _chat:
                    print(f"  [SKIP-CHATTER] p{page_no}.{idx}: {_chat!r}")
                    translation = ""
                    empty_why = "chatter-filter"

            tr_score = None
            tr_qa    = None
            if translation:
                # Fidelity guard: keep the faithful translation of a partly-
                # garbled verse and drop the trailing OCR caveat, instead of
                # emptying the whole verse. Returns unchanged if no caveat, the
                # salvaged text (+ […]) if caveat-after-good, "" if pure refusal.
                salvaged = salvage_translation(translation, lang=TGT)
                if salvaged != translation:
                    if salvaged:
                        print(f"  [SALVAGE] p{page_no}.{idx}: kept faithful part, dropped OCR caveat")
                    else:
                        print(f"  [SKIP-JUNK] p{page_no}.{idx}: {translation[:60]!r}")
                        empty_why = "refusal-filter"
                    translation = salvaged
                if translation:   # FILTERS3_2026_09_27: a repeated source line is not an echo
                    _unq = strip_leading_source_echo(cleaned, translation, TGT)
                    if _unq != translation:
                        print(f"  [UNQUOTE] p{page_no}.{idx}: dropped the repeated source line(s)")
                        translation = _unq
                if translation and is_source_echo(cleaned, translation, TGT):
                    # Model echoed the (garbled) source instead of translating —
                    # store empty so it is genuinely re-attempted, never shown.
                    print(f"  [SKIP-ECHO] p{page_no}.{idx}: source echoed, not translated")
                    translation = ""
                    empty_why = "echo-filter"
                if translation:
                    ratio    = len(translation) / max(1, len(cleaned))
                    tr_score = round(min(1.0, max(0.0, ratio / 5.0)), 3)
                    tr_qa    = score_translation_quality(cleaned, translation, lang=TGT)

            ver = PROMPT_VERSIONS.get(TGT, PROMPT_VERSION)
            now_iso = datetime.now(timezone.utc).isoformat()

            if IS_L10N:
                # Phase HI: write/replace the target-language row; archive the
                # prior one to translation_history (lang-tagged) if present.
                prev = con.execute(
                    "SELECT translation, engine, mt_prompt_version, "
                    "translation_score, translation_qa, translated_at "
                    "FROM translations_l10n WHERE passage_id=? AND lang=?",
                    (rowid, TGT),
                ).fetchone()
                if translation and prev and (prev[0] or "").strip():
                    cur.execute(
                        "INSERT INTO translation_history(passage_id, translation, "
                        "engine, mt_prompt_version, translation_score, "
                        "translation_qa, translated_at, reason, lang) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        (rowid, prev[0], prev[1], prev[2], prev[3], prev[4],
                         prev[5], "retranslate-overwrite", TGT),
                    )
                if translation:
                    cur.execute(
                        "INSERT INTO translations_l10n(passage_id, lang, translation, "
                        "engine, mt_prompt_version, translation_score, translation_qa, "
                        "translated_at) VALUES(?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(passage_id, lang) DO UPDATE SET "
                        "translation=excluded.translation, engine=excluded.engine, "
                        "mt_prompt_version=excluded.mt_prompt_version, "
                        "translation_score=excluded.translation_score, "
                        "translation_qa=excluded.translation_qa, "
                        "translated_at=excluded.translated_at",
                        (rowid, TGT, translation, active_engine, ver,
                         tr_score, tr_qa, now_iso),
                    )
                if not translation and prev and model_chatter(prev[0] or ""):
                    # LEAK_GUARD_2026_10_19: a row that is the model's words (its reasoning; a preamble over an echo of
                    # the source) was never a translation: archived, then taken away, so it is made again
                    cur.execute(
                        "INSERT INTO translation_history(passage_id, translation, "
                        "engine, mt_prompt_version, translation_score, "
                        "translation_qa, translated_at, reason, lang) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        (rowid, prev[0], prev[1], prev[2], prev[3], prev[4],
                         prev[5], "chatter-dropped", TGT),
                    )
                    cur.execute("DELETE FROM translations_l10n WHERE passage_id=? AND lang=?", (rowid, TGT))
                    print(f"  [DROPPED] p{page_no}.{idx}: its {TGT} was the model's words; archived to translation_history")
                # l10n rows are not in passages_fts (English FTS is unchanged).
                con.commit()
            else:
                # KEEP_ON_EMPTY_2026_10_19: an attempt that comes back empty (a refusal, an echo, the model's own words)
                # never wipes the English a passage has. On 14 and 18 Oct four T2 re-translations emptied their passages
                # and nothing went to translation_history. Only English that is itself the model's words is let go,
                # archived first.
                _prev_en = con.execute("SELECT translation FROM passages WHERE rowid=?", (rowid,)).fetchone()
                _prev_en = (_prev_en[0] or "") if _prev_en else ""
                _keep = not translation and bool(_prev_en.strip()) and not model_chatter(_prev_en)
                if _keep:
                    print(f"  [KEPT] p{page_no}.{idx}: the new attempt came back empty; the English it had is kept")
                # Phase Q: archive any existing English translation before
                # overwriting (no-op in default runs; preserves on --retranslate).
                if translation:
                    _archive_previous_translation(con, cur, rowid)
                elif _prev_en.strip() and not _keep:   # LEAK_GUARD_2026_10_19
                    _archive_previous_translation(con, cur, rowid, reason="chatter-dropped")
                    print(f"  [DROPPED] p{page_no}.{idx}: its English was the model's words; archived to translation_history")

                if not _keep:   # KEEP_ON_EMPTY_2026_10_19
                    update_parts = ["translation=?", "mt_prompt_version=?",
                                    "translated_at=?", "translation_qa=?"]
                    update_vals  = [translation,
                                    ver if translation else None,
                                    now_iso if translation else None,
                                    tr_qa]
                    if has_eng_col and active_engine:
                        update_parts.append("engine=?")
                        update_vals.append(active_engine)
                    if has_tr_score and tr_score is not None:
                        update_parts.append("translation_score=?")
                        update_vals.append(tr_score)
                    update_vals.append(rowid)
                    cur.execute(
                        f"UPDATE passages SET {', '.join(update_parts)} WHERE rowid=?",
                        update_vals,
                    )
                    iast_val = meta_row.get("iast") or ""
                    _update_fts(cur, rowid, cleaned, iast_val, translation or "")
                con.commit()
            ok_count += 1
            if translation:
                consec_fail = 0
                if translation != raw_out:
                    _log_outcome({"doc": args.doc, "lang": TGT, "passage_id": rowid,
                                  "page": page_no, "idx": idx, "quality": quality,
                                  "cause": "salvaged", "kept": translation, "prompt": ver,
                                  "raw": raw_out, "source": cleaned[:2000]})
            else:
                # An empty result HERE (no exception) means untranslatable content —
                # garbled OCR, or a refusal salvaged to nothing. That is NOT an API
                # failure, so it must NOT count toward the consecutive-failure abort:
                # otherwise a garbled patch stops the whole doc and it can never finish
                # (markandeya/nilamata, 2026-08-26). Real API errors and quota still
                # abort via the QuotaExhausted/except branches below. Track it as a skip
                # so the streak breaker only ever fires on genuine API trouble.
                skip_quality += 1
                consec_fail = 0
                why = empty_why or "model-empty"
                empty_by[why] = empty_by.get(why, 0) + 1
                print(f"  [EMPTY:{why}] p{page_no}.{idx} q={quality:.2f}")
                _log_outcome({"doc": args.doc, "lang": TGT, "passage_id": rowid,
                              "page": page_no, "idx": idx, "quality": quality,
                              "cause": why, "prompt": ver, "raw": raw_out, "source": cleaned[:2000]})

            # Update recent ring buffer
            recent.append({
                "page":        page_no,
                "idx":         idx,
                "verse_ref":   meta_row.get("verse_ref"),
                "text":        cleaned[:300],
                "translation": translation[:300] if translation else "",
                "quality":     quality,
                "tr_score":    tr_score,
                "tr_qa":       tr_qa,
                "engine":      active_engine or "",
                "skipped":     False,
                "ts":          datetime.now(timezone.utc).isoformat(),
            })
            if len(recent) > RECENT_MAX:
                recent.pop(0)

            ref_str  = f"[{meta_row.get('verse_ref')}] " if meta_row.get("verse_ref") else ""
            ctx_str  = f" ctx={len(context_verses)}" if context_verses else ""
            chan_str = f" [{meta_row.get('chandas')}]" if meta_row.get("chandas") else ""
            qa_str   = f" qa={tr_qa}" if tr_qa is not None else ""
            print(f"  [{i}/{len(todo)}] p{page_no}.{idx} {ref_str}{chan_str}{ctx_str}{qa_str}: "
                  f"{(translation or '[empty]')[:60]!r}")

            _write_progress({
                "status": "running", "doc": args.doc,
                "engine": active_engine or "",
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "verses_done": ok_count, "verses_total": len(todo),
                "skipped_quality": skip_quality, "errors": err_count,
                "current_page": page_no, "current_idx": idx,
                "current_text": cleaned[:400],
                "current_translation": translation or "",
                "current_quality": quality,
                "current_context_n": len(context_verses),
                "min_quality": active_min_quality,
                "recent": recent,
            })

            if (args.max_consecutive_failures
                    and consec_fail >= args.max_consecutive_failures):
                aborted = (f"{consec_fail} consecutive empty/failed translations "
                           f"— suspected quota exhaustion or unreadable source. "
                           f"Fix the cause, then re-run to resume (translated "
                           f"rows are never re-billed).")
                print(f"\n[ABORT] {aborted}")
                break

            time.sleep(args.sleep)

        except QuotaExhausted as exc:
            err_count += 1
            aborted = f"API quota/rate limit exhausted: {exc}"
            print(f"\n[ABORT] {aborted}")
            break

        except Exception as exc:
            err_count += 1
            consec_fail += 1
            print(f"  [ERR] p{page_no}.{idx}: {exc}")
            _write_progress({
                "status": "running", "doc": args.doc,
                "engine": cfg.get("engine", base_engine or ""),
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "verses_done": ok_count, "verses_total": len(todo),
                "skipped_quality": skip_quality, "errors": err_count,
                "current_page": page_no, "current_idx": idx,
                "current_text": cleaned[:200],
                "current_translation": f"[ERROR: {exc}]",
                "current_quality": meta_row.get("quality_score"),
                "min_quality": args.min_quality,
                "recent": recent,
            })
            if (args.max_consecutive_failures
                    and consec_fail >= args.max_consecutive_failures):
                aborted = (f"{consec_fail} consecutive failures — aborting; "
                           f"see errors above.")
                print(f"\n[ABORT] {aborted}")
                break
            time.sleep(args.sleep)

    print(f"\nDone. {ok_count}/{len(todo)} translated | "
          f"{skip_quality} quality-skipped | {err_count} errors")
    if empty_by:   # TRANSLATION_FILTERS_2026_09_27
        print("  of those, empty after a paid call: " + ", ".join(
            f"{k}={v}" for k, v in sorted(empty_by.items()))
              + "  (raw outputs: data/translate_outcomes.jsonl)")
    if n_parked:   # PARK_ILLEGIBLE_2026_09_27
        print(f"  parked (not asked, lacuna-only answers before): {n_parked}")
    _write_progress({
        "status": "aborted" if aborted else "done",
        "abort_reason": aborted,
        "doc": args.doc,
        "engine": base_engine or "",
        "started_at": started_at,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "verses_done": ok_count, "verses_total": len(todo),
        "skipped_quality": skip_quality, "errors": err_count,
        "current_page": None, "current_idx": None,
        "current_text": None, "current_translation": None,
        "current_quality": None,
        "min_quality": args.min_quality,
        "recent": recent,
    })


if __name__ == "__main__":
    main()
