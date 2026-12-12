#!/usr/bin/env python3
# -*- coding: ascii -*-
"""
desk_counts.py  DESK_READ_2026_12_12

The counts of every text, read once and kept: data\\desk_counts.json, for the desk's pages that would otherwise count
the whole database on each visit (/read, and the totals of /library: its count scanned all 225,862 passages, 49 s on a
cold disk, and restart_dashboard.ps1 waits 10 s for /library). One grouped query a table (passages, translations_l10n,
scholar_translations; docs for the codes), the database opened read only (mode=ro); the file written whole (a temporary
file beside it, then renamed), so a reader sees the old counts or the new, never half. Free: no model is called.

  python scripts\\desk_counts.py                   (data\\context.db -> data\\desk_counts.json)
  python scripts\\desk_counts.py --db <db> --out <json>

The dashboard builds it as a desk job (kind repair, doc desk_counts) when it is missing or older than 12 hours, and on
"Refresh counts (free)" on /read and /library; each page says the time the counts are of.

Per text: "passages" and "en_all" (the Library's: every passage but noise and front matter, and those with English),
"mula" and "en" (the desk's: the verses, and those with the working English), "hi_all" (the Library's Hindi rows) and
"hi" (the verses with Hindi), "qa" (the mean translation_qa, as the Library shows it), "sc" (the scholarly English as
the dashboard's _scholar_cover counts it: each verse's latest row whose Sanskrit is unchanged; passed, flagged, source
doubts, accepted, rejected, stale, set aside).
"""
from __future__ import annotations
import argparse, datetime, json, os, sqlite3, sys, time
from pathlib import Path

MARK = "DESK_READ_2026_12_12"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "context.db"
DEFAULT_OUT = ROOT / "data" / "desk_counts.json"
SC_KEYS = ("verses", "passed", "flagged", "source_doubt", "accepted", "rejected", "stale", "set_aside")


def open_ro(db) -> sqlite3.Connection:
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    return con


def _cols(con, t: str) -> set:
    try:
        return {r[1] for r in con.execute("PRAGMA table_info(%s)" % t)}
    except sqlite3.Error:
        return set()


def _src_hash():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import scholar_translate as _st
    return _st.src_hash


def count(con) -> dict:
    """{"docs": {code: {...}}, "missing": [tables not there], "errors": [...]}: one grouped query a table."""
    docs, missing, errors = {}, [], []
    tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "docs" not in tabs:
        return {"docs": {}, "missing": ["docs"], "errors": []}
    code_of = {int(i): str(c) for i, c in con.execute("SELECT id, code FROM docs") if c is not None}
    blank = lambda: {"passages": 0, "en_all": 0, "mula": 0, "en": 0, "hi_all": 0, "hi": 0, "qa": None, "sc": None}
    for c in code_of.values():
        docs[c] = blank()
    pc = _cols(con, "passages")
    tt = "COALESCE(p.text_type, 'mula')" if "text_type" in pc else "'mula'"
    has_en = "TRIM(COALESCE(p.translation, '')) <> ''" if "translation" in pc else "0"
    if "passages" not in tabs:
        missing.append("passages")
    else:
        try:
            qa = "AVG(p.translation_qa)" if "translation_qa" in pc else "NULL"
            for did, n, en_all, mula, en, avg in con.execute(
                    "SELECT p.doc_id, SUM(CASE WHEN {tt} NOT IN ('noise', 'frontmatter') THEN 1 ELSE 0 END), "
                    "SUM(CASE WHEN {tt} NOT IN ('noise', 'frontmatter') AND {en} THEN 1 ELSE 0 END), "
                    "SUM(CASE WHEN {tt} = 'mula' THEN 1 ELSE 0 END), SUM(CASE WHEN {tt} = 'mula' AND {en} THEN 1 ELSE 0 "
                    "END), {qa} FROM passages p GROUP BY p.doc_id".format(tt=tt, en=has_en, qa=qa)):
                c = code_of.get(did)
                if c is None:
                    continue
                docs[c].update(passages=int(n or 0), en_all=int(en_all or 0), mula=int(mula or 0), en=int(en or 0),
                               qa=round(float(avg), 2) if avg is not None else None)
        except sqlite3.Error as ex:
            errors.append("passages: %s" % ex)
    if "translations_l10n" not in tabs:
        missing.append("translations_l10n")
    elif "passages" in tabs:
        try:
            for did, n, nm in con.execute(
                    "SELECT p.doc_id, COUNT(*), COUNT(DISTINCT CASE WHEN {tt} = 'mula' THEN l.passage_id END) FROM "
                    "translations_l10n l JOIN passages p ON p.id = l.passage_id WHERE l.lang = 'hi' AND "
                    "TRIM(COALESCE(l.translation, '')) <> '' GROUP BY p.doc_id".format(tt=tt)):
                c = code_of.get(did)
                if c is not None:
                    docs[c].update(hi_all=int(n or 0), hi=int(nm or 0))
        except sqlite3.Error as ex:
            errors.append("translations_l10n: %s" % ex)
    if "scholar_translations" not in tabs:
        missing.append("scholar_translations")
    elif "passages" in tabs:
        try:   # as dashboard._scholar_cover counts it (LIBRARY_SCHOLAR_2026_10_16, CLASSIFY_HINDI_2026_10_16)
            h_of = _src_hash()
            sc = {}
            for doc, st, h, rv, ptext, ptype in con.execute(
                    "SELECT s.doc_code, s.status, s.src_hash, s.review_verdict, p.text, %s FROM scholar_translations s "
                    "LEFT JOIN passages p ON p.id = s.passage_id WHERE s.id IN (SELECT MAX(id) FROM scholar_translations "
                    "GROUP BY passage_id)" % tt):
                x = sc.setdefault(str(doc), dict.fromkeys(SC_KEYS, 0))
                if ptext is None or h_of(ptext) != h:
                    x["stale"] += 1
                    continue
                if ptype in ("noise", "frontmatter"):
                    x["set_aside"] += 1
                    continue
                x["verses"] += 1
                if st in ("passed", "flagged", "source_doubt"):
                    x[st] += 1
                if rv == "accept":
                    x["accepted"] += 1
                elif rv == "reject":
                    x["rejected"] += 1
            for doc, x in sc.items():
                docs.setdefault(doc, blank())["sc"] = x
        except (sqlite3.Error, ImportError) as ex:
            errors.append("scholar_translations: %s" % ex)
    return {"docs": docs, "missing": missing, "errors": errors}


def write(out, data: dict, tries: int = 5, pause: float = 0.2) -> None:
    """The file written whole: a temporary file beside it, then renamed over it. On Windows the rename fails with
    PermissionError while a reader has the old file open for a moment: tried again up to `tries` times, `pause` s
    apart. The temporary file is removed whatever happens."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp_%d" % os.getpid())
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=True, sort_keys=True, indent=0), encoding="ascii")
        for k in range(max(1, tries)):
            try:
                os.replace(str(tmp), str(out))
                return
            except PermissionError:
                if k >= max(1, tries) - 1:
                    raise
                time.sleep(pause)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="DESK_READ_2026_12_12: the counts of every text, kept in one file (free)")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args(argv)
    if not Path(a.db).exists():
        print("REFUSE: the database is not here: %s. Nothing written." % a.db)
        return 1
    t0 = time.time()
    try:
        con = open_ro(a.db)
        try:
            got = count(con)
        finally:
            con.close()
    except sqlite3.Error as ex:
        print("FAIL: the database could not be read (%s). Nothing written." % ex)
        return 2
    data = {"mark": MARK, "as_of": datetime.datetime.now().isoformat(timespec="seconds"), "db": str(a.db),
            "secs": round(time.time() - t0, 2), "docs": got["docs"], "missing": got["missing"], "errors": got["errors"]}
    try:
        write(a.out, data)
    except OSError as ex:
        print("FAIL: %s could not be written (%s: %s). The counts before stay as they were." % (
            a.out, type(ex).__name__, ex))
        return 3
    for m in got["missing"]:
        print("  the %s table is not in the database: its counts are 0" % m)
    for x in got["errors"]:
        print("  WARNING: %s" % x)
    print("VERDICT: counted %d texts in %.1f s: %s" % (len(got["docs"]), data["secs"], a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
