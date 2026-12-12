#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sanskrit Automaton v2 — Enhanced Dashboard (Flask)

Features:
- Rich dark-mode UI with Sanskrit-inspired gold/saffron palette
- Corpus Browser: browse D: drive categories, select & import PDFs
- Per-doc pipeline progress (OCR → Ingest → Translate → Export)
- Engine selector: OpenAI / Gemini (configurable per run)
- Auto-split multi-page PDFs on import
- Live job log with stdout/stderr streaming
- Batch actions: OCR All, Ingest All, Translate All

Run:
  python scripts/dashboard.py --inbox inbox --db data/context.db --raw data/raw --exports exports --host 127.0.0.1 --port 5057
"""
from __future__ import annotations
import os, sys, re, json, time, threading, uuid, pathlib, subprocess, sqlite3, traceback, shutil
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional
from flask import Flask, jsonify, request, send_from_directory, Response

ROOT   = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

# Load .env early so CORPUS_ROOT etc. are available
def _load_env():
    env_path = ROOT / ".env"
    if not env_path.exists() or os.environ.get("SA_NO_DOTENV") == "1":   # TESTS_HERMETIC_2026_11_11: not under the tests
        return
    for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        k, sep, v = s.partition("=")
        if sep:
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

# DESK_FRESH_2026_11_11: the Claude credit's three settings the dashboard was started with from its shell win, as at
# start; the others are read from .env again whenever it changes (_credit_env_fresh), for the desk, the Usage tab and
# every job it starts (they inherit its environment): on 11 Nov the dashboard, started before .env had them (9 Nov),
# showed "$0.00 left (it expires 2026-11-11)", the defaults, beside the CLI's $163.39 until 2026-12-11.
_CREDIT_SHELL = {k for k in ("SA_CLAUDE_CREDIT_USD", "SA_CLAUDE_CREDIT_SINCE", "SA_CLAUDE_CREDIT_EXPIRES")
                 if k in os.environ}
_load_env()
_CREDIT_ENV_SEEN = {"key": None}


def _credit_env_fresh() -> None:
    """DESK_FRESH_2026_11_11: the credit's settings as .env has them now (claude_engine.dotenv_credit: those three keys
    only), when .env changed since last read; never raises."""
    if os.environ.get("SA_NO_DOTENV") == "1":   # TESTS_HERMETIC_2026_11_11: the tests never read this PC's .env
        return
    try:
        p = ROOT / ".env"
        st = p.stat()
        key = (st.st_mtime_ns, st.st_size)
        if _CREDIT_ENV_SEEN["key"] == key:
            return
        import claude_engine as _ce
        got = _ce.dotenv_credit(p)
        for k in _ce.CREDIT_KEYS:
            if k in _CREDIT_SHELL:
                continue
            if k in got:
                os.environ[k] = got[k]
            else:
                os.environ.pop(k, None)
        _CREDIT_ENV_SEEN["key"] = key
    except Exception:
        pass


CORPUS_ROOT = pathlib.Path(os.environ.get("CORPUS_ROOT", r"D:\hindu.holy.scriptures.all.sanskrit.pdf.entIDity"))

app = Flask("dashboard")

# ──────────────────────────────────────────────────────────────────────────────
# Job runner
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class Job:
    id: str
    kind: str
    doc: str
    cmd: List[str]
    start: float = field(default_factory=time.time)
    end: Optional[float] = None
    ok: Optional[bool] = None
    out: str = ""
    err: str = ""
    proc: Optional[object] = field(default=None, repr=False)  # subprocess.Popen, not serialized
    rc: Optional[int] = None   # child exit code, copied off proc before it is
                               # cleared. (JOB_DIAG_2026_09_06)
    killed: bool = False
    active: bool = False   # True once the job's semaphore is acquired and it is
                           # ACTUALLY executing (vs. still queued behind the lock).
    mode: str = ""         # EXPORT_MODE_JOBLOG_2026_09_30: edition (en/hi/tri) for exports; "" otherwise.

JOBS: Dict[str, Job] = {}
JOBS_LOCK = threading.Lock()

# ── Persistent job log (survives restarts) ────────────────────────────────────
JOBS_LOG_PATH = ROOT / "data" / "jobs.jsonl"

def _persist_job(job: Job):
    """Append a completed job record to data/jobs.jsonl."""
    try:
        JOBS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "id":    job.id,
            "kind":  job.kind,
            "doc":   job.doc,
            "start": job.start,
            "end":   job.end,
            "ok":    job.ok,
            "duration_s": round((job.end or job.start) - job.start, 1),
            "out_lines": len((job.out or "").splitlines()),
            "err_preview": (job.err or "")[:300],
            # (JOB_DIAG_2026_09_06) "ok: false" on its own is not a diagnosis.
            # rc separates a crash (1) from bad arguments (2) from a kill, and
            # out_tail is usually the last thing the job managed to say.
            "rc": job.rc,
            "out_tail": (job.out or "")[-400:],
        }
        if job.mode:  # EXPORT_MODE_JOBLOG_2026_09_30 - only when set; other records keep their shape
            record["mode"] = job.mode
        # REPAIR_HEAL_2026_10_11: a repair step's verdict in full (the 400-character tail can lose its start)
        _v = [ln.strip() for ln in (job.out or "").splitlines() if ln.startswith(("VERDICT: ", "NEXT: "))]
        if _v:
            for _ln in _v:
                record["verdict" if _ln.startswith("VERDICT: ") else "next"] = _ln.split(": ", 1)[1][:700]
        with open(JOBS_LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass  # never let logging crash the server

def _load_job_history(limit: int = 200) -> List[dict]:
    """Read last N records from jobs.jsonl."""
    if not JOBS_LOG_PATH.exists():
        return []
    lines = JOBS_LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
    records = []
    for line in reversed(lines[-limit:]):
        try:
            records.append(json.loads(line))
        except Exception:
            pass
    return records

def _kill_proc(proc) -> bool:
    """Kill a subprocess and its entire process tree (Windows-safe)."""
    if proc is None:
        return False
    try:
        import signal
        pid = proc.pid
        # On Windows use taskkill /F /T to kill the whole tree
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           capture_output=True, timeout=10)
        else:
            import os, signal
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        return True
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        return False

def _child_env() -> dict:
    """Child processes inherit our env plus a hard UTF-8 stdio guarantee.
    Without this, a child printing Devanagari/IAST to its captured pipe on
    Windows encodes as cp1252 and raises UnicodeEncodeError('charmap'), which
    shows up as spurious per-verse errors (the infamous err:NNN counter)."""
    _credit_env_fresh()   # DESK_FRESH_2026_11_11: a job bills the credit as .env has it now
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"                 # interpreter-wide UTF-8 mode
    env["PYTHONIOENCODING"] = "utf-8:replace"
    return env

LIVE_LINES = 200   # LIVE_LOG_2026_10_10: how many of a running job's last lines /api/job shows


def _pump(stream, chunks: list, job: Job, attr: str) -> None:
    """LIVE_LOG_2026_10_10: read one of a job's pipes line by line while it runs. Every line is kept for
    the end, as communicate() kept them, and the job's .out/.err show the last LIVE_LINES meanwhile, so
    /api/job and the page's Log follow the run instead of waiting for it to end."""
    try:
        for raw in iter(stream.readline, b""):
            chunks.append(raw)
            setattr(job, attr, b"".join(chunks[-LIVE_LINES:]).decode("utf-8", "replace"))
    except (OSError, ValueError):
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def _run_job(job: Job):
    if job.killed:   # COST_TRUTH_2026_10_15: stopped while it waited for its lock: it never starts
        job.ok, job.out, job.err = False, "", "[KILLED by user] while queued: it never started"
        job.end = time.time()
        _persist_job(job)
        try:
            _status_forget()
        except NameError:
            pass
        return
    try:
        proc = subprocess.Popen(
            job.cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=str(ROOT), env=_child_env()
        )
        job.proc = proc  # store so it can be killed
        # LIVE_LOG_2026_10_10: two readers, as communicate() has, so neither pipe fills and blocks the job
        out_chunks: list = []
        err_chunks: list = []
        readers = [threading.Thread(target=_pump, args=(proc.stdout, out_chunks, job, "out"), daemon=True),
                   threading.Thread(target=_pump, args=(proc.stderr, err_chunks, job, "err"), daemon=True)]
        for t in readers:
            t.start()
        proc.wait()
        for t in readers:
            t.join(timeout=15)
        out, err = b"".join(out_chunks), b"".join(err_chunks)
        job.rc = proc.returncode          # (JOB_DIAG_2026_09_06)
        if job.killed:
            job.ok  = False
            job.out = (out or b"").decode("utf-8", "replace")   # LIVE_LOG_2026_10_10: what it did before
            job.err = "[KILLED by user]"
        else:
            job.ok  = proc.returncode == 0
            job.out = (out or b"").decode("utf-8", "replace")
            job.err = (err or b"").decode("utf-8", "replace")
    except Exception as e:
        job.ok  = False
        job.err = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
    finally:
        job.end  = time.time()
        job.proc = None  # clear reference
        _persist_job(job)  # write to disk immediately
        try:
            _status_forget()   # DESK_HEAL_2026_10_10: the counts changed
        except NameError:
            pass

# ── Job concurrency limits ───────────────────────────────────────────────────
# Max parallel OCR jobs (Tesseract is RAM/CPU heavy — 2 is the safe max on most machines)
_OCR_SEM       = threading.Semaphore(2)
# Max parallel translation jobs (API rate limit protection)
_TRANSLATE_SEM = threading.Semaphore(1)
# General semaphore for other jobs
_GENERAL_SEM   = threading.Semaphore(3)

_KIND_SEM = {
    "ocr":              _OCR_SEM,
    "translate":        _TRANSLATE_SEM,
    "advance_pipeline": _TRANSLATE_SEM,
    "pipeline":         _TRANSLATE_SEM,
}

# ── Keep-awake: don't let the PC sleep while it is translating ────────────────
def _any_unfinished_job() -> bool:
    with JOBS_LOCK:
        return any(j.ok is None for j in JOBS.values())

def _keep_awake_loop():
    """While ANY job is unfinished, ask Windows to keep the SYSTEM awake (the
    display may still sleep to save the panel) so long overnight translation runs
    are never paused by idle sleep. The request is released as soon as all jobs
    finish, so the machine sleeps normally when the automaton is idle. No-op off
    Windows. This maximises unattended translation time (2026-08-26)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
    except Exception:
        return
    ES_CONTINUOUS        = 0x80000000
    ES_SYSTEM_REQUIRED   = 0x00000001
    ES_AWAYMODE_REQUIRED = 0x00000040
    held = False
    while True:
        try:
            busy = _any_unfinished_job()
            if busy and not held:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED)
                held = True
                print("[keep-awake] jobs running — system sleep suppressed")
            elif not busy and held:
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
                held = False
                print("[keep-awake] idle — normal sleep restored")
        except Exception:
            pass
        time.sleep(20)

def launch(kind: str, doc: str, argv: List[str], then=None, mode: str = "") -> str:
    """Launch a job under its kind's semaphore. Optional `then(job)` runs AFTER the
    job finishes AND its semaphore is released, but only if the job succeeded — this
    is how the pipeline chains OCR (OCR lock, parallel to translation) → ingest →
    translate (translate lock) without holding the translate lock during OCR."""
    # ── Duplicate job prevention ──────────────────────────────────────────────
    with JOBS_LOCK:
        for j in JOBS.values():
            # EXPORT_MODE_JOBLOG_2026_09_30: mode is part of the identity, so a
            # trilingual export is not swallowed by a running Hindi one.
            if j.ok is None and j.kind == kind and j.doc == doc and j.mode == mode:
                print(f"[launch] SKIPPED duplicate: kind={kind} doc={doc} (job {j.id} still running)")
                return j.id  # Return existing job ID

    job = Job(id=str(uuid.uuid4()), kind=kind, doc=doc, cmd=argv, mode=mode)
    with JOBS_LOCK:
        JOBS[job.id] = job

    # Any translation-family kind (translate, translate_hi, advance_pipeline,
    # pipeline) shares the single translate semaphore so DB writers serialize —
    # even across languages. This is what keeps English and Hindi jobs from
    # writing concurrently (2026-08-02). The QA-panel writers (qa_scan, qa_heal)
    # also mutate the DB (translation_qa / archive+clear+refill) so they share
    # the same semaphore — a heal can never run while a translate is writing,
    # and vice versa (2026-08-16).
    # 'classify' UPDATEs passages.text_type, so it is a DB writer and must
    # serialize with the translators like qa_scan/qa_heal do (2026-08-29).
    # embeddings and entities WRITE to the DB (passage_embeddings, entity_*),
    # so they serialize with the translators exactly as classify/qa_scan do.
    # Leaving them out would reintroduce concurrent writers. (PHASE_G_2026_09_06)
    if (kind.startswith("translate")
            or kind in ("advance_pipeline", "pipeline", "qa_scan", "qa_heal", "classify",
                        "embeddings", "entities",
                        "repair_use")):   # REPAIR_PATH_2026_10_10: re-ingesting a repaired text writes the DB
        sem = _TRANSLATE_SEM
    else:
        sem = _KIND_SEM.get(kind, _GENERAL_SEM)

    def run_with_sem():
        sem.acquire()
        job.active = True   # semaphore held → this job is now REALLY executing
        try:
            _run_job(job)
        finally:
            sem.release()
        # Chain the next stage only on success, AFTER our semaphore is released so
        # the follow-up can take whatever lock it needs (e.g. the translate lock).
        if then is not None and job.ok:
            try:
                then(job)
            except Exception as e:
                print(f"[chain] then() for job {job.id} ({kind}/{doc}) failed: {e}")

    threading.Thread(target=run_with_sem, daemon=True).start()
    return job.id


# ──────────────────────────────────────────────────────────────────────────────
# Inbox / JSONL scanner
# ──────────────────────────────────────────────────────────────────────────────

# Doc part allows hyphens (e.g. "2015_405693_Shatpath-Brahmanam") to match
# _sanitize_doc_name / DOC_RE — otherwise hyphenated docs' pages were scanned as
# non-matching and the whole document stayed invisible in the dashboard (2026-08-26).
PDF_RE  = re.compile(r"^([A-Za-z0-9_\-]+)_(\d{4})\.pdf$",           re.IGNORECASE)
JSONL_RE = re.compile(r"^([A-Za-z0-9_\-]+)_(\d{4})(?:_norm)?\.jsonl$", re.IGNORECASE)

def scan_inbox(inbox: pathlib.Path) -> Dict[str, List[int]]:
    docs: Dict[str, List[int]] = {}
    if not inbox.exists():
        return docs
    for p in inbox.iterdir():
        m = PDF_RE.match(p.name)
        if not m:
            continue
        doc, pg = m.group(1), int(m.group(2))
        docs.setdefault(doc, []).append(pg)
    for k in docs:
        docs[k].sort()
    return docs

def scan_jsonl(raw: pathlib.Path) -> Dict[str, List[int]]:
    docs: Dict[str, List[int]] = {}
    if not raw.exists():
        return docs
    for p in raw.iterdir():
        m = JSONL_RE.match(p.name)
        if not m:
            continue
        doc, pg = m.group(1), int(m.group(2))
        docs.setdefault(doc, []).append(pg)
    for k in docs:
        docs[k].sort()
    return docs

def connect(db_path: pathlib.Path) -> sqlite3.Connection:
    # busy_timeout 30s (Python's default is 5s), matching db_utils: a dashboard read that
    # overlaps a translate/maintenance write WAITS rather than raising "database is
    # locked". Additive only — WAL already allows readers alongside one writer.
    con = sqlite3.connect(str(db_path), timeout=30)
    try:
        con.execute("PRAGMA busy_timeout=30000")
    except Exception:
        pass
    con.row_factory = sqlite3.Row
    return con

def _tables(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}

def _cols(con, t):
    try:
        return {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
    except sqlite3.OperationalError:
        return set()

def detect_schema(con):
    pc = _cols(con, "passages")
    pg_col  = "page_no" if "page_no" in pc else ("pageno" if "pageno" in pc else ("page" if "page" in pc else "rowid"))
    idx_col = "idx" if "idx" in pc else "rowid"
    tset = _tables(con)
    if "docs" in tset and {"id", "code"}.issubset(_cols(con, "docs")) and "doc_id" in pc:
        doc_mode = "join_docs"
    elif "doc" in pc:
        doc_mode = "passages_doc"
    elif "doc_code" in pc:
        doc_mode = "passages_doc_code"
    else:
        doc_mode = "unknown"
    return {"pg_col": pg_col, "idx_col": idx_col, "doc_mode": doc_mode}

def count_ingested(con, schema, doc):
    pg = schema["pg_col"]
    dm = schema["doc_mode"]
    if dm == "join_docs":
        sql = f"SELECT COUNT(DISTINCT p.{pg}) FROM passages p JOIN docs d ON d.id=p.doc_id WHERE d.code=?"
    elif dm == "passages_doc":
        sql = f"SELECT COUNT(DISTINCT {pg}) FROM passages WHERE doc=?"
    elif dm == "passages_doc_code":
        sql = f"SELECT COUNT(DISTINCT {pg}) FROM passages WHERE doc_code=?"
    else:
        return 0, 0, 0
    pages = int(con.execute(sql, (doc,)).fetchone()[0] or 0)
    # Non-verse rows (English front matter, noise) are excluded from the translation
    # counts so the pipeline table matches the Library and the QA panel — all three
    # now count real Sanskrit verses only (2026-08-28).
    try:
        _has_tt = "text_type" in {r[1] for r in con.execute("PRAGMA table_info(passages)")}
    except Exception:
        _has_tt = False
    _ttp = " AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')" if _has_tt else ""
    _tt  = " AND COALESCE(text_type,'mula') NOT IN ('noise','frontmatter')"   if _has_tt else ""
    if dm == "join_docs":
        sql_tot = f"SELECT COUNT(*) FROM passages p JOIN docs d ON d.id=p.doc_id WHERE d.code=?{_ttp}"
        sql_tr  = f"SELECT COUNT(*) FROM passages p JOIN docs d ON d.id=p.doc_id WHERE d.code=? AND TRIM(COALESCE(p.translation,''))<>''{_ttp}"
    elif dm == "passages_doc":
        sql_tot = f"SELECT COUNT(*) FROM passages WHERE doc=?{_tt}"
        sql_tr  = f"SELECT COUNT(*) FROM passages WHERE doc=? AND TRIM(COALESCE(translation,''))<>''{_tt}"
    else:
        sql_tot = f"SELECT COUNT(*) FROM passages WHERE doc_code=?{_tt}"
        sql_tr  = f"SELECT COUNT(*) FROM passages WHERE doc_code=? AND TRIM(COALESCE(translation,''))<>''{_tt}"
    total = int(con.execute(sql_tot, (doc,)).fetchone()[0] or 0)
    trans = int(con.execute(sql_tr,  (doc,)).fetchone()[0] or 0)
    return pages, total, trans

def doc_times(inbox, raw, doc: str) -> dict:
    """When was this book added, and when did work last touch it?

    /api/status carried no dates at all, so the pipeline table could not be
    ordered by anything but name. first_seen is the OLDEST inbox page (when the
    book arrived); last_ocr is the NEWEST OCR output (when work last ran).
    Epoch seconds, or None. Cheap: a directory stat, no DB. (PHASE_G_2026_09_06)
    """
    out = {"first_seen": None, "last_ocr": None, "last_activity": None}
    try:
        ins = [p.stat().st_mtime for p in pathlib.Path(inbox).glob(f"{doc}_*.pdf")]
        if ins:
            out["first_seen"] = min(ins)
    except Exception:
        pass
    try:
        js = [p.stat().st_mtime for p in pathlib.Path(raw).glob(f"{doc}_*.jsonl")]
        if js:
            out["last_ocr"] = max(js)
    except Exception:
        pass
    cands = [v for v in (out["first_seen"], out["last_ocr"]) if v]
    out["last_activity"] = max(cands) if cands else None
    return out


def doc_composition(con, doc: str) -> dict:
    """What IS this book? Counts of passages by text_type, so the UI can show
    that e.g. a 664-passage edition is 453 Sanskrit verses + 180 English preface
    + 31 OCR crumbs, instead of implying 664 untranslated verses (2026-08-29)."""
    try:
        pcols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        if "text_type" not in pcols:
            return {}
        rows = con.execute(
            """SELECT COALESCE(p.text_type,'mula'), COUNT(*)
               FROM passages p JOIN docs d ON d.id = p.doc_id
               WHERE d.code = ? GROUP BY 1""", (doc,)).fetchall()
        return {str(tt): int(n) for tt, n in rows}
    except Exception:
        return {}


def count_exports(exports_dir: pathlib.Path, doc: str) -> int:
    if not exports_dir.exists():
        return 0
    pref = f"{doc}_"
    return sum(1 for p in exports_dir.iterdir() if p.suffix.lower() == ".html" and p.name.startswith(pref))


# ──────────────────────────────────────────────────────────────────────────────
# Doc name validation
# ──────────────────────────────────────────────────────────────────────────────

DOC_RE = re.compile(r"^[A-Za-z0-9_\-]+$")

def _validate_doc(doc) -> Optional[str]:
    if not doc or not isinstance(doc, str):
        return None
    return doc if DOC_RE.match(doc) else None

def py(*args: str) -> List[str]:
    # -u is load-bearing. (JOB_DIAG_2026_09_06)
    # _run_job pipes stdout and stderr, and CPython block-buffers stdout at 8 KB
    # when it is a pipe. A job that does not exit cleanly therefore loses
    # EVERYTHING it printed - which is how the entities job on 2026-09-06 came to
    # be recorded as ok:false, out_lines:0, err_preview:"" after 32.9 seconds of
    # work. Unbuffered, each line is delivered as it is printed.
    return [sys.executable, "-u", *args]

def script(name: str) -> str:
    return str(SCRIPTS / name)


# ──────────────────────────────────────────────────────────────────────────────
# Status API
# ──────────────────────────────────────────────────────────────────────────────

def build_status(inbox, raw, dbp, exports):
    try:
        inbox_map = scan_inbox(inbox)
        raw_map   = scan_jsonl(raw)
        rows = []
        seen = set()
        with connect(dbp) as con:
            schema = detect_schema(con)
            # Docs with PDFs in inbox (primary — being actively processed)
            for doc, pdf_pages in sorted(inbox_map.items()):
                jsonl_pages = set(raw_map.get(doc, []))
                ing_pages, total_lines, trans_lines = count_ingested(con, schema, doc)
                rows.append({
                    "doc":              doc,
                    "pdf_count":        len(pdf_pages),
                    "jsonl_count":      len(jsonl_pages),
                    "ingested_pages":   int(ing_pages),
                    "total_lines":      int(total_lines),
                    "translated_lines": int(trans_lines),
                    "exports":          count_exports(exports, doc),
                    "composition":      doc_composition(con, doc),
                    **doc_times(inbox, raw, doc),
                })
                seen.add(doc)
            # Docs already in DB (inbox empty after prior import — show them too)
            try:
                # Retired docs (code suffixed '-RETIRED') are hidden from the
                # sidebar but never deleted — fully reversible by renaming back.
                db_docs = [r[0] for r in con.execute(
                    "SELECT code FROM docs WHERE code NOT LIKE '%-RETIRED' ORDER BY code")]
            except Exception:
                db_docs = []
            for doc in db_docs:
                if doc in seen:
                    continue
                jsonl_pages = set(raw_map.get(doc, []))
                ing_pages, total_lines, trans_lines = count_ingested(con, schema, doc)
                rows.append({
                    "doc":              doc,
                    "pdf_count":        0,          # not in inbox — already imported
                    "jsonl_count":      len(jsonl_pages),
                    "ingested_pages":   int(ing_pages),
                    "total_lines":      int(total_lines),
                    "translated_lines": int(trans_lines),
                    "exports":          count_exports(exports, doc),
                    "composition":      doc_composition(con, doc),
                    **doc_times(inbox, raw, doc),
                })
        rows.sort(key=lambda r: r["doc"])
        return rows
    except Exception:
        traceback.print_exc()
        return []


# ──────────────────────────────────────────────────────────────────────────────
# Corpus Browser API
# ──────────────────────────────────────────────────────────────────────────────

_CORPUS_CACHE: dict = {"ts": 0.0, "data": []}
_CORPUS_CACHE_TTL = 60  # seconds — D: drive scan is expensive (Google Drive sync)

def _corpus_tree() -> List[dict]:
    """Return list of {category, pdfs:[{name, size, path}]} from CORPUS_ROOT.
    Result is cached for CORPUS_CACHE_TTL seconds to avoid hammering the D: drive."""
    now = time.time()
    if now - _CORPUS_CACHE["ts"] < _CORPUS_CACHE_TTL:
        return _CORPUS_CACHE["data"]
    if not CORPUS_ROOT.exists():
        return []
    categories = []
    for cat_dir in sorted(CORPUS_ROOT.iterdir()):
        if not cat_dir.is_dir():
            continue
        pdfs = sorted(
            [
                {"name": p.name, "size": p.stat().st_size, "path": str(p)}
                for p in cat_dir.glob("*.pdf")
            ],
            key=lambda x: x["name"],
        )
        if pdfs:
            categories.append({"category": cat_dir.name, "pdfs": pdfs})
    _CORPUS_CACHE["data"] = categories
    _CORPUS_CACHE["ts"]   = now
    return categories


def _invalidate_corpus_cache():
    """Call after a successful import so the sidebar reflects new inbox state."""
    _CORPUS_CACHE["ts"] = 0.0


def _sanitize_doc_name(stem: str) -> str:
    """Convert a raw filename stem to a safe doc code."""
    s = re.sub(r"[^A-Za-z0-9_\-]", "_", stem)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "unknown"


def _count_pdf_pages(pdf_path: pathlib.Path) -> int:
    """Count pages in a PDF. Tries pypdf in tolerant mode, then Poppler's pdfinfo
    (reliable on large/linearised/slightly-malformed scans where pypdf throws).
    Returns 0 when the count truly can't be determined — callers must NOT treat 0
    as '1 page' (that silently dumps a whole book as one un-OCRable blob)."""
    try:
        from pypdf import PdfReader
        n = len(PdfReader(str(pdf_path), strict=False).pages)
        if n > 0:
            return n
    except Exception:
        pass
    try:
        import subprocess
        try:
            from env_loader import poppler_path as _pp
            pp = _pp()
        except Exception:
            pp = ""
        exe = str(pathlib.Path(pp) / "pdfinfo") if pp else "pdfinfo"
        out = subprocess.run([exe, str(pdf_path)], capture_output=True, text=True, timeout=90)
        for line in (out.stdout or "").splitlines():
            if line.lower().startswith("pages:"):
                return int(line.split(":", 1)[1].strip())
    except Exception:
        pass
    return 0


@app.get("/api/corpus")
def api_corpus():
    return jsonify({"corpus_root": str(CORPUS_ROOT), "categories": _corpus_tree()})


def _do_import(inbox_dir, files, auto_split):
    """Copy a list of {path, doc} PDFs into the inbox, splitting multi-page PDFs.
    Shared by the corpus browser and the from-disk importer."""
    inbox_dir.mkdir(parents=True, exist_ok=True)
    try:
        inbox_resolved = inbox_dir.resolve()
    except Exception:
        inbox_resolved = inbox_dir
    split_script = ROOT / "tools" / "split_pdf_pages.py"
    if not split_script.exists():
        split_script = ROOT / "inbox" / "split_pdf_pages.py"
    have_splitter = split_script.exists()

    results = []
    for item in files:
        src_path = pathlib.Path(item.get("path", ""))
        doc_name = _sanitize_doc_name(item.get("doc") or src_path.stem)
        if not src_path.exists():
            results.append({"path": str(src_path), "error": "file not found"})
            continue
        # Already an inbox page (X_NNNN.pdf living in the inbox)? Leave it — importing
        # the inbox folder must not re-copy the thousands of pages already there.
        try:
            already = (src_path.resolve().parent == inbox_resolved) and bool(PDF_RE.match(src_path.name))
        except Exception:
            already = False
        if already:
            results.append({"doc": doc_name, "action": "already-in-inbox"})
            continue

        n_pages = _count_pdf_pages(src_path)          # 0 when unknown
        is_pdf  = src_path.suffix.lower() == ".pdf"
        # Split when auto_split is on AND the file is a PDF that is NOT definitively
        # single-page (n_pages != 1). Unknown count (0, e.g. a big scan pypdf can't
        # parse) routes to the splitter too — the splitter reports a real error in
        # the job log instead of silently dumping the whole book as one blob.
        if auto_split and is_pdf and have_splitter and n_pages != 1:
            cmd = py(str(split_script), str(src_path), "-o", str(inbox_dir), "-p", doc_name)
            jid = launch("import_split", doc_name, cmd)
            results.append({"doc": doc_name, "pages": (n_pages or "?"),
                            "action": "splitting", "job": jid})
        else:
            # Definitely single page, or splitting off/unavailable → copy as _0001
            stem = src_path.stem
            m = re.match(r"^([A-Za-z0-9_\-]+)_(\d+)$", stem, re.I) if PDF_RE.match(src_path.name) else None
            if m:
                d, pg = _sanitize_doc_name(m.group(1)), m.group(2).zfill(4)
                dest = inbox_dir / f"{d}_{pg}.pdf"
            else:
                dest = inbox_dir / f"{doc_name}_0001.pdf"
            shutil.copy2(str(src_path), str(dest))
            results.append({"doc": doc_name, "pages": (n_pages or 1),
                            "action": "copied", "dest": dest.name})
    _invalidate_corpus_cache()
    try:
        _status_forget()   # DESK_HEAL_2026_10_10: a copied page shows on the next status read
    except NameError:
        pass
    return results


@app.post("/api/corpus/import")
def api_corpus_import():
    """Copy selected corpus PDFs into inbox/. Body: {inbox, files:[{path,doc}], auto_split}."""
    data       = request.get_json(force=True) or {}
    inbox_dir  = pathlib.Path(data.get("inbox") or "inbox")
    auto_split = bool(data.get("auto_split", True))
    files      = data.get("files", [])
    if not files:
        return jsonify({"error": "no files specified"}), 400
    return jsonify({"imported": _do_import(inbox_dir, files, auto_split)})


@app.post("/api/import_path")
def api_import_path():
    """Import a PDF (or every PDF in a folder) from ANY absolute path on the local
    disk — the 'choose from disk' path the corpus browser (limited to CORPUS_ROOT)
    can't reach. Body: {path, inbox, auto_split}. The dashboard runs locally, so it
    can read any path the user names."""
    data       = request.get_json(force=True) or {}
    raw        = (data.get("path") or "").strip().strip('"').strip("'")
    inbox_dir  = pathlib.Path(data.get("inbox") or "inbox")
    auto_split = bool(data.get("auto_split", True))
    if not raw:
        return jsonify({"error": "no path given"}), 400
    p = pathlib.Path(raw)
    if not p.exists():
        return jsonify({"error": f"path not found: {raw}"}), 400
    files = []
    if p.is_dir():
        for pdf in sorted(p.glob("*.pdf")):
            files.append({"path": str(pdf), "doc": pdf.stem})
        if not files:
            return jsonify({"error": f"no PDFs found in folder: {raw}"}), 400
    elif p.suffix.lower() == ".pdf":
        files.append({"path": str(p), "doc": p.stem})
    else:
        return jsonify({"error": "path must be a .pdf file or a folder containing PDFs"}), 400
    return jsonify({"imported": _do_import(inbox_dir, files, auto_split), "count": len(files)})


@app.post("/api/upload")
def api_upload():
    """Receive PDF file(s) chosen via the browser's native OS file dialog (multipart)
    and import them — no path typing. The uploaded bytes are saved into the inbox and
    split like any other import. Works for a file anywhere on the user's computer."""
    inbox_dir  = pathlib.Path(request.form.get("inbox") or "inbox")
    auto_split = (request.form.get("auto_split", "true").lower() != "false")
    uploads = request.files.getlist("files")
    if not uploads:
        return jsonify({"error": "no files uploaded"}), 400
    inbox_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for f in uploads:
        name = f.filename or ""
        if not name.lower().endswith(".pdf"):
            continue
        doc = _sanitize_doc_name(pathlib.Path(name).stem)
        # Persist the uploaded source under a name scan_inbox ignores (not _NNNN);
        # _do_import then splits it into <doc>_NNNN.pdf pages.
        src = inbox_dir / f"{doc}__upload.pdf"
        try:
            f.save(str(src))
        except Exception as e:
            items.append({"doc": doc, "error": f"save failed: {e}"})
            continue
        items.append({"path": str(src), "doc": doc})
    good = [i for i in items if "path" in i]
    if not good:
        return jsonify({"error": "no PDF files in upload", "imported": items}), 400
    return jsonify({"imported": _do_import(inbox_dir, good, auto_split), "count": len(good)})


# ──────────────────────────────────────────────────────────────────────────────
# Pipeline Action Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/")
def index():
    return send_from_directory(str(SCRIPTS), "dashboard_static.html")

# DESK_HEAL_2026_10_10 -------------------------------------------------------------------------
# /api/status is the dashboard's heaviest read: the inbox, data/raw and two queries per text (7.2 s
# on 2026-10-10 with 68 texts, 2,166 inbox pages and 10,903 page files). The page asked for it every
# 5 s while a job ran and the Srangam Hub every 5 s more, so the reads overlapped and each slowed the
# next ("Automaton down (ReadTimeout)" in the hub). It is now worked out once at a time, shared by
# every caller that arrives meanwhile, and kept STATUS_TTL_S seconds; a job that ends clears it.
STATUS_TTL_S = 10.0
_STATUS_LOCK = threading.Lock()
_STATUS_CACHE: dict = {}      # (inbox, raw, db, exports) -> (time, rows)
_STATUS_GEN = [0]             # bumped by _status_forget: a read that began before it is not kept
_STARTED_AT = time.time()


def _status_forget() -> None:
    _STATUS_GEN[0] += 1
    _STATUS_CACHE.clear()


def _status_cached(inbox, raw, dbp, exports):
    key = (str(inbox), str(raw), str(dbp), str(exports))
    hit = _STATUS_CACHE.get(key)
    if hit and time.time() - hit[0] < STATUS_TTL_S:
        return hit[1]
    with _STATUS_LOCK:        # one read at a time; a caller that waited finds the fresh answer here
        hit = _STATUS_CACHE.get(key)
        if hit and time.time() - hit[0] < STATUS_TTL_S:
            return hit[1]
        gen = _STATUS_GEN[0]
        rows = build_status(inbox, raw, dbp, exports)
        if gen == _STATUS_GEN[0]:   # nothing ended or was imported meanwhile
            _STATUS_CACHE[key] = (time.time(), rows)
        return rows


@app.get("/api/status")
def api_status():
    inbox   = pathlib.Path(request.args.get("inbox")   or "inbox")
    raw     = pathlib.Path(request.args.get("raw")     or "data/raw")
    dbp     = pathlib.Path(request.args.get("db")      or "data/context.db")
    exports = pathlib.Path(request.args.get("exports") or "exports")
    if request.args.get("fresh") == "1":
        _status_forget()
    rows = _status_decorate(_status_cached(inbox, raw, dbp, exports), dbp)   # BENCH_DESK_2026_10_16: the register, the scholarly English
    return jsonify(_rd_status(rows, dbp))   # DESK_READ_2026_12_12: the ways to read each text ("read")


@app.get("/api/health")
def api_health():
    """DESK_HEAL_2026_10_10: is the dashboard up, and what is it doing - from memory only (no disk, no
    database), so it answers in milliseconds while jobs run. For the Srangam Hub and the scripts."""
    now = time.time()
    with JOBS_LOCK:
        running = [{"id": j.id, "kind": j.kind, "doc": j.doc, "state": "running" if j.active else "queued",
                    "elapsed_s": round(now - j.start, 1)} for j in JOBS.values() if j.ok is None]
    active = sum(1 for r in running if r["state"] == "running")
    return jsonify({"ok": True, "mark": "DESK_HEAL_2026_10_10", "pid": os.getpid(),
                    "up_s": round(now - _STARTED_AT, 1),
                    "jobs": {"count": len(running), "active": active, "queued": len(running) - active,
                             "running": running}})

@app.get("/api/job/<jid>")
def api_job(jid):
    with JOBS_LOCK:
        job = JOBS.get(jid)
    if not job:
        return jsonify({"error": "unknown job"}), 404
    return jsonify({
        "id": job.id, "kind": job.kind, "doc": job.doc,
        "ok": job.ok, "start": job.start, "end": job.end,
        "out": job.out[-6000:], "err": job.err[-2000:],
        "running": job.ok is None, "killed": job.killed, "mode": job.mode or None,
        # active=True: executing now; False while ok is None: queued behind its lock.
        "active": bool(job.active), "state": ("running" if job.active else "queued") if job.ok is None else "done",
    })

@app.post("/api/job/<jid>/kill")
def api_job_kill(jid):
    """Kill a single running job."""
    with JOBS_LOCK:
        job = JOBS.get(jid)
    if not job:
        return jsonify({"error": "unknown job"}), 404
    if job.ok is not None:
        return jsonify({"message": "job already finished", "ok": job.ok})
    job.killed = True
    killed = _kill_proc(job.proc)
    return jsonify({"killed": killed, "jid": jid, "doc": job.doc, "kind": job.kind,
                    "queued": not job.active})   # COST_TRUTH_2026_10_15: a queued job will not start

@app.post("/api/jobs/kill_all")
def api_jobs_kill_all():
    """Pause/stop ALL currently running jobs."""
    killed = []
    with JOBS_LOCK:
        running = [j for j in JOBS.values() if j.ok is None]
    for job in running:
        job.killed = True
        ok = _kill_proc(job.proc)
        killed.append({"jid": job.id, "doc": job.doc, "kind": job.kind, "killed": ok})
    return jsonify({"stopped": len(killed), "jobs": killed})

@app.get("/api/jobs/running")
def api_jobs_running():
    """List all currently running jobs."""
    with JOBS_LOCK:
        unfinished = [
            {"id": j.id, "kind": j.kind, "doc": j.doc,
             "start": j.start, "elapsed_s": round(time.time() - j.start, 1),
             # active=True → executing now; active=False → queued behind its lock
             # (e.g. waiting for the single translate lock). This lets the UI show
             # "1 running · 4 queued" instead of a misleading "5 running".
             "active": bool(j.active), "state": "running" if j.active else "queued",
             "mode": j.mode or None}   # REPAIR_HEAL_2026_10_11: a vision repair and an assessment differ
            for j in JOBS.values() if j.ok is None
        ]
    active_n = sum(1 for j in unfinished if j["active"])
    return jsonify({"running": unfinished, "count": len(unfinished),
                    "active": active_n, "queued": len(unfinished) - active_n})

@app.post("/api/doc/<doc>/stop")
def api_doc_stop(doc):
    """Kill all running jobs for a specific doc (translate, pipeline, etc.)."""
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    killed = []
    with JOBS_LOCK:
        running = [j for j in JOBS.values() if j.ok is None and j.doc == doc]
    for job in running:
        job.killed = True
        ok = _kill_proc(job.proc)
        killed.append({"jid": job.id, "kind": job.kind, "killed": ok})
    return jsonify({"doc": doc, "stopped": len(killed), "jobs": killed})


@app.get("/api/jobs/history")
def api_jobs_history():
    """Return persistent job history from data/jobs.jsonl (survives restarts)."""
    limit = int(request.args.get("limit", 200))
    doc   = request.args.get("doc", "").strip()
    kind  = request.args.get("kind", "").strip()
    records = _load_job_history(limit=limit * 4)   # load extra, then filter
    if doc:
        records = [r for r in records if r.get("doc") == doc]
    if kind:
        records = [r for r in records if r.get("kind") == kind]
    return jsonify(records[:limit])

@app.get("/api/usage")
def api_usage():
    """Return real cost tracking data: usage_log totals, budget state, per-engine breakdown."""
    db_path = request.args.get("db", "data/context.db")
    try:
        import sys as _sys
        _sys.path.insert(0, str(SCRIPTS))
        try:
            from cost_tracker import get_summary, ensure_usage_schema, migrate_cache_costs
            with sqlite3.connect(db_path) as con:
                ensure_usage_schema(con)
                # Backfill from mt_cache on first call (idempotent)
                totals = con.execute("SELECT SUM(total_calls) FROM usage_totals").fetchone()[0] or 0
                cache_entries = con.execute("SELECT COUNT(*) FROM mt_cache").fetchone()[0]
                if totals == 0 and cache_entries > 0:
                    migrate_cache_costs(con)
                return jsonify(_usage_more(con, get_summary(con)))   # BENCH_DESK_2026_10_16: the Claude credit, the steps, BM1
        except ImportError:
            pass  # fall through to legacy estimation

        # ── Legacy fallback: estimate from mt_cache ──────────────────────────
        # FIXED: column is 'output' not 'translation'
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "mt_cache" not in tables:
            return jsonify({"error": "mt_cache table not found"})

        # Pricing: (in_usd_per_M_tokens, out_usd_per_M_tokens), 4 chars ≈ 1 token
        PRICING = {
            "gemini:gemini-2.5-pro":   (1.25,  10.00),
            "gemini:gemini-2.0-flash": (0.075,  0.30),
            "openai:gpt-4o-mini":      (0.15,   0.60),
            "openai:gpt-4o":           (2.50,  10.00),
        }

        rows = con.execute(
            # mt_cache real schema: engine, lang_in, lang_out, text_hash, text, output, context_hash, created_at
            "SELECT engine, COUNT(*) as calls, "
            "SUM(LENGTH(text)) as in_chars, SUM(LENGTH(output)) as out_chars "
            "FROM mt_cache GROUP BY engine ORDER BY calls DESC"
        ).fetchall()
        total_calls = con.execute("SELECT COUNT(*) FROM mt_cache").fetchone()[0]
        cost_estimate = 0.0
        by_engine = []
        for r in rows:
            eng = r["engine"] or "unknown"
            calls = r["calls"]
            in_chars  = r["in_chars"]  or 0
            out_chars = r["out_chars"] or 0
            in_tok  = in_chars  / 4 / 1_000_000
            out_tok = out_chars / 4 / 1_000_000
            # Match engine string to pricing
            in_p, out_p = (1.25, 10.00)  # default: Gemini 2.5 Pro
            for k, (ip, op) in PRICING.items():
                if k in eng or eng in k:
                    in_p, out_p = ip, op
                    break
            cost = in_p * in_tok + out_p * out_tok
            cost_estimate += cost
            by_engine.append({
                "engine": eng, "calls": calls,
                "in_chars": in_chars, "out_chars": out_chars,
                "cost_usd": round(cost, 6),
            })
        budget_usd = float(os.environ.get("SA_GPT_BUDGET_USD", "8.0"))
        con.close()
        return jsonify({
            "budget": {"budget_usd": budget_usd, "spent_usd": round(cost_estimate, 6), "paused": False},
            "by_engine": {r["engine"]: {
                "calls": r["calls"], "cost_usd": r["cost_usd"],
                "in_chars": r["in_chars"], "out_chars": r["out_chars"]
            } for r in by_engine},
            "recent": [],
            "total_calls": total_calls,
            "note": "Legacy estimate from mt_cache (install cost_tracker.py for real tracking)"
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.get("/api/budget")
def api_budget_get():
    """Get current budget state: {budget_usd, spent_usd, paused, remaining_usd}."""
    db_path = request.args.get("db", "data/context.db")
    try:
        import sys as _sys; _sys.path.insert(0, str(SCRIPTS))
        from cost_tracker import ensure_usage_schema, get_summary
        con = sqlite3.connect(db_path)
        ensure_usage_schema(con)
        s = get_summary(con)
        b = s["budget"]
        b["remaining_usd"] = round(b["budget_usd"] - b["spent_usd"], 6)
        con.close()
        return jsonify(b)
    except Exception as e:
        return jsonify({"error": str(e), "budget_usd": 8.0, "spent_usd": 0.0, "paused": False})


@app.post("/api/budget")
def api_budget_set():
    """Set the cap or resume. Body: {budget_usd: 30} or {resume: true}. LIVE_BUDGET_2026_10_08: the
    value is checked (a number above 0, at most BUDGET_MAX_USD), the connection is always closed,
    the answer carries the new state, and every change is appended to data/budget_changes.jsonl."""
    db_path = request.args.get("db", "data/context.db")
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("resume") and "budget_usd" not in data:
        return jsonify({"error": "specify budget_usd or resume:true"}), 400
    new = None
    if "budget_usd" in data:
        try:
            new = float(data["budget_usd"])
        except (TypeError, ValueError):
            return jsonify({"error": "budget_usd must be a number"}), 400
        if new != new or new <= 0 or new > BUDGET_MAX_USD:   # NaN, zero, negative, or absurd
            return jsonify({"error": "budget_usd must be above 0 and at most %g" % BUDGET_MAX_USD}), 400
    con = None
    try:
        import sys as _sys; _sys.path.insert(0, str(SCRIPTS))
        from cost_tracker import ensure_usage_schema, set_budget, resume_budget, get_summary
        con = sqlite3.connect(db_path, timeout=30)
        ensure_usage_schema(con)
        before = dict(get_summary(con)["budget"])
        if new is None:
            resume_budget(con)
        else:
            set_budget(con, new)
        after = dict(get_summary(con)["budget"])
        _log_budget_change("resume" if new is None else "set", before, after)
        out = {"budget_usd": after["budget_usd"], "spent_usd": after["spent_usd"], "paused": after["paused"],
               "remaining_usd": round(after["budget_usd"] - after["spent_usd"], 6)}
        out["resumed" if new is None else "set"] = True
        if after["spent_usd"] >= after["budget_usd"]:
            out["warning"] = "the cap is at or below what is already spent, so paid steps stop at once"
        return jsonify(out)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if con is not None:
            con.close()




# LIVE_BUDGET_2026_10_08 ------------------------------------------------------------------------
PROGRESS_PATH = ROOT / "data" / "translation_progress.json"
BUDGET_LOG_PATH = ROOT / "data" / "budget_changes.jsonl"
PROGRESS_STALE_S = 20 * 60
BUDGET_MAX_USD = 1000.0


def _translation_job_live() -> bool:
    with JOBS_LOCK:
        return any(j.ok is None and (j.kind.startswith("translate") or j.kind in ("pipeline", "advance_pipeline"))
                   for j in JOBS.values())


def _progress_truth(d):
    """translation_progress.json says 'running' until the run itself rewrites it. A run that dies
    with the dashboard or the computer never does, so the Live tab kept showing 'Calling API' (Ganita,
    from 2026-10-07 14:18 UTC to the next morning, with no job running). With no translation-family
    job unfinished here and the file unchanged for PROGRESS_STALE_S, it is reported as 'interrupted'.
    A recent file is left alone: a run started from a terminal writes it too."""
    if not isinstance(d, dict) or d.get("status") not in ("running", "paused") or _translation_job_live():
        return d
    import datetime as _dt
    try:
        ts = _dt.datetime.fromisoformat(str(d.get("updated_at") or "").replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=_dt.timezone.utc)
        age = (_dt.datetime.now(_dt.timezone.utc) - ts).total_seconds()
    except ValueError:
        age = None
    if age is not None and age < PROGRESS_STALE_S:
        return d
    if age is None:
        ago = "at an unknown time"
    elif age >= 3600:
        ago = "%.0f h ago" % (age / 3600)
    else:
        ago = "%.0f min ago" % (age / 60)
    out = dict(d)
    out["status"] = "interrupted"
    out["stale_since"] = d.get("updated_at")
    out["message"] = ("No translation is running. This run stopped at p%s.%s with %s of %s verses done and last "
                      "wrote its progress %s: the dashboard or the computer was closed, or the process was "
                      "stopped, while it ran. Start Translate for this text again; verses already translated "
                      "are kept and skipped." % (d.get("current_page"), d.get("current_idx"),
                                                 d.get("verses_done", 0), d.get("verses_total", 0), ago))
    return out


def _log_budget_change(action, before, after):
    try:
        BUDGET_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(BUDGET_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "action": action,
                                "cap_before": before.get("budget_usd"), "cap_after": after.get("budget_usd"),
                                "spent_usd": after.get("spent_usd"), "paused_after": after.get("paused"),
                                "from": request.remote_addr}) + "\n")
    except Exception:
        pass


@app.get("/api/progress")
def api_progress():
    """Return live translation progress from data/translation_progress.json."""
    prog_path = PROGRESS_PATH   # LIVE_BUDGET_2026_10_08
    try:
        if prog_path.exists():
            return jsonify(_progress_truth(json.loads(prog_path.read_text(encoding="utf-8"))))
        return jsonify({"status": "idle"})
    except Exception as e:
        return jsonify({"status": "idle", "error": str(e)})

@app.post("/api/ocr")
def api_ocr():
    data  = request.get_json(force=True) or {}
    doc   = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    dpi        = str(data.get("dpi") or 400)
    langs      = str(data.get("langs") or "san+hin+eng").strip()
    lang_tries = [langs]
    for fb in ("san", "hin", "eng"):
        if fb not in lang_tries:
            lang_tries.append(fb)
    inbox = pathlib.Path(data.get("inbox") or "inbox")
    raw   = pathlib.Path(data.get("raw")   or "data/raw")
    missing: List[pathlib.Path] = []
    for p in inbox.glob(f"{doc}_*.pdf"):
        m = PDF_RE.match(p.name)
        if not m:
            continue
        pg = m.group(2)
        if not (raw / f"{doc}_{pg}.jsonl").exists() and not (raw / f"{doc}_{pg}_norm.jsonl").exists():
            missing.append(p)
    if not missing:
        return jsonify({"message": "Nothing to OCR"}), 200
    batch_script = str(SCRIPTS / "ocr_batch.py")
    # Pass the page list as a MANIFEST FILE, never as N arguments. Windows caps a
    # command line at ~32,767 chars; 1,064 Rgveda pages is ~80,000, so the job died
    # in 0.0s with "[WinError 206] The filename or extension is too long" and the UI
    # showed a red 0/1064 with no cause. Books under ~430 pages happened to fit,
    # which made the failure look arbitrary. (2026-08-29)
    man_dir = pathlib.Path("data") / "manifests"
    man_dir.mkdir(parents=True, exist_ok=True)
    manifest = man_dir / f"ocr_{doc}.txt"
    manifest.write_text("\n".join(str(p.resolve()) for p in sorted(missing)) + "\n",
                        encoding="utf-8")
    cmd = py(batch_script,
             "--pdfs-from", str(manifest.resolve()),
             "--outdir",    str(raw.resolve()),
             "--dpi",       dpi,
             "--max-dpi",   "600",
             "--lang-tries", *lang_tries)
    jid = launch("ocr", doc, cmd)
    return jsonify({"job": jid, "pages": len(missing), "manifest": str(manifest)})


# BUTTONS_2026_10_17 -----------------------------------------------------------------------------------------------
# The main page's buttons, read on 17 Oct against what they run (docs/BUTTONS_2026-10-17.md). Ingest (and Full, whose
# second step is the same ingest) writes a text's pages into the database again: ingest_jsonl_fast.py updates each
# passage in place by its page and its place on the page and keeps its English, so when the pages read differently
# now (a repair, a new OCR) an English can stand beside a verse it was not made from. For a text that has English the
# re-ingest of the changed pages (reingest_pages.py: the Repair page, the plan free) is the safe way; Ingest asks
# first. Translate All OCR'd (advance_pipeline.py, 8 Sep) is retired: it re-ingested 22 texts named then from
# Tesseract's pages, some since repaired, renamed or retired, and translated them with flash whatever their path.
def _ingest_warning(doc: str, db: str):
    """Why an ingest of doc asks first ({"say", "english", "passages", "mark"}), or None. Never raises."""
    try:
        p = pathlib.Path(db)
        if not p.exists():
            return None
        con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            n, en = con.execute("SELECT COUNT(*), SUM(CASE WHEN TRIM(COALESCE(p.translation, '')) <> '' THEN 1 ELSE 0 "
                                "END) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ?", (doc,)).fetchone()
        finally:
            con.close()
    except Exception:
        return None
    n, en = int(n or 0), int(en or 0)
    if not en:
        return None
    return {"passages": n, "english": en, "mark": "BUTTONS_2026_10_17",
            "say": ("%s has %d passages, %d of them with English. Ingesting its pages again writes their reading over the "
                    "passages in place and keeps each English where it stands: where the pages now read differently (a "
                    "repair, a new OCR), an English can stand beside a verse it was not made from. The safe way is the "
                    "re-ingest of the changed pages: the Repair page plans it, free (python scripts\\reingest_pages.py "
                    "--doc %s)." % (doc, n, en, doc))}


@app.post("/api/ingest")
def api_ingest():
    data = request.get_json(force=True) or {}
    doc  = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    db   = data.get("db")  or "data/context.db"
    raw  = data.get("raw") or "data/raw"
    if not data.get("force"):   # BUTTONS_2026_10_17: a text with English: the re-ingest of the changed pages first
        _w = _ingest_warning(doc, db)
        if _w:
            return jsonify(dict(_w, error=_w["say"], needs_force=True)), 409
    glob = str(pathlib.Path(raw) / f"{doc}_*.jsonl")
    cmd = py(script("ingest_jsonl_fast.py"), "--doc", doc, "--glob", glob, "--db", db)
    # Phase L1 (2026-08-29): classification is now an automatic pipeline stage,
    # not something to remember. A freshly ingested book arrives already sorted
    # into mula / frontmatter / noise, so the counters, the Library and the
    # translator all see real Sanskrit verses from the first moment. Chained via
    # `then=` so it runs only on a successful ingest and takes the write lock
    # itself rather than holding it through the ingest.
    def _classify_after(job, _doc=doc, _db=db):
        launch("classify", _doc,
               py(script("classify_doc.py"), "--doc", _doc, "--db", _db, "--apply"))
    return jsonify({"job": launch("ingest", doc, cmd, then=_classify_after)})


# REPAIR_PATH_2026_10_10 ---------------------------------------------------------------------
# The repair path, there and then. A translation that stops because of its scan (held by the
# OCR-debris guard, or most of what is left below the OCR quality bar) offers its next step where the
# stop is seen: in the Library, on /repair/<doc>, and from the dashboard's Log. Every step is a run of
# scripts/repair_text.py, whose last lines (JUDGED:, VERDICT:, NEXT:, ALSO:) are the advice; the page
# offers NEXT and ALSO as buttons. The register (data/source_verdicts.jsonl, beside the database) holds
# a text's state: set aside (a better scan is wanted), translate as is (the guard lets it through),
# complete (what is left is not to be translated), in repair (the site keeps its last version).
# REPAIR_HEAL_2026_10_11: those states, the debris judged, "Translate it now" after a repair, the texts
# with no English offered their translation, and the Source desk (scripts/source_desk.py): a better
# edition found on archive.org, the local wisdomlib archive and the e-text sites, previewed in the page.
_REPAIR_STEPS = ("assess", "repair", "use", "set_aside", "restore", "as_is", "accept", "hold", "release",
                 "find", "fetch", "judge_all", "witness",   # JUDGE_DESK_2026_10_11: judge_all; ETEXT_WITNESS_2026_10_11: witness
                 "benchmark", "benchmark_all",              # BENCHMARK_2026_10_11
                 "reingest_plan", "reingest",               # REINGEST_2026_10_12: only the pages that changed
                 "withdraw", "path_all",                    # PATH_2026_10_12: off the site; the path of every text
                 "redeem_all",                              # REDEEM_2026_10_14: what of the translation is kept
                 "path_doc",                                # DESK_FRESH_2026_11_11: one text charted again (free)
                 "witness_first")                           # WITNESS_FIRST_2026_12_11: each witness against its scan (free)
_REPAIR_MAX_USD = 5.0      # the most one press spends on vision OCR; above it, run repair_text.py by hand
_REPAIR_STATES = ("set_aside", "translate_as_is", "complete", "in_repair", "witness",   # ETEXT_WITNESS_2026_10_11: witness
                  "withdrawn")                                                          # PATH_2026_10_12
SOURCES_DIR = ROOT / "sources"                       # ETEXT_WITNESS_2026_10_11: what source_desk.py and etext_witness.py fetch
WITNESS_DIR = ROOT / "data" / "raw_witness"          # the witnesses' pages, witness.json and align.json
WITNESSES_LOG = ROOT / "data" / "witnesses.jsonl"
SOURCE_DESK_DIR = ROOT / "data" / "source_desk"

_REPAIR_CSS = r"""/* REPAIR_PATH_2026_10_10, REPAIR_HEAL_2026_10_11 */
.repairbar{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap;align-items:center}
.tr-rest.rp{flex:0 0 auto}
.tr-rest.rpnext{border-color:var(--gold);color:var(--gold)}
.tr-rest.rpalso{border-color:var(--border);color:var(--cream)}
.rplink{font-family:'Inter',sans-serif;font-size:10.5px;color:var(--muted);text-decoration:none}
.rplink:hover{color:var(--gold)}
.rpout{flex-basis:100%;font-family:'Inter',sans-serif;font-size:10.5px;line-height:1.45;color:var(--cream);opacity:.85}
.rpout:empty{display:none}
.rpjudge{flex-basis:100%;font-family:'Inter',sans-serif;font-size:10.5px;line-height:1.45;padding:4px 7px;border-radius:6px;border:1px solid var(--border)}
.rpjudge:empty{display:none}
.rpjudge[data-level=cosmetic]{border-color:#2f6b4a;color:#9fd8b5}
.rpjudge[data-level=moderate]{border-color:#6b5420;color:#e6c27a}
.rpjudge[data-level=material]{border-color:#7a3a3a;color:#e8a3a3}
.cardnote.aside{color:#d98a8a;border-left-color:#7a3a3a}
.cardnote.state{color:#a9c7e8;border-left-color:#3a5a7a}
.cardnote.repaired{color:#9fd8b5;border-left-color:#2f6b4a}
.rpintro{color:var(--muted);font-family:'Inter',sans-serif;font-size:12px;margin:-4px 0 12px}
.card-wrap.waiting .card{cursor:default}"""

_REPAIR_JS = r"""/* REPAIR_PATH_2026_10_10, REPAIR_HEAL_2026_10_11: the repair path, there and then. Each step is a run of
   repair_text.py (or source_desk.py, or a translation); its last lines (JUDGED:, VERDICT:, NEXT:, ALSO:) say
   what it found, and the next steps are offered as buttons. */
var _RP_DOING = {assess: 'assessing...', repair: 'repairing the scan...', use: 're-ingesting the repaired text...',
                 set_aside: 'setting it aside...', restore: 'restoring...', as_is: 'noting: translate as is...',
                 accept: 'noting: complete...', hold: 'holding it from the site...', release: 'publishing...',
                 find: 'looking for a better edition...', fetch: 'fetching...', translate: 'translating...',
                 judge_all: 'judging the texts (about a minute)...', witness: 'reading the e-text as a witness...',
                 benchmark: 'benchmarking the readings (free)...', benchmark_all: 'benchmarking every text (a minute or two)...',
                 reingest_plan: 'planning the re-ingest (free)...', reingest: 're-ingesting the changed pages...',   /* REINGEST_2026_10_12 */
                 withdraw: 'withdrawing it from the site...', path_all: 'charting the path of every text (a few minutes)...',   /* PATH_2026_10_12 */
                 redeem_all: 'counting what of the translation is kept (free, a minute)...',   /* REDEEM_2026_10_14 */
                 witness_first: 'reading each witness against its scan (free, a minute or two)...'};   /* WITNESS_FIRST_2026_12_11 */
var _RP_NL = String.fromCharCode(10), _RP_CR = String.fromCharCode(13), _RP_BS = String.fromCharCode(92);
function _rpLines(s){
  return String(s || '').split(_RP_NL).map(function(l){ return l.split(_RP_CR).join(''); })
    .filter(function(l){ return l.trim(); });
}
function _rpVerdict(out){
  var v = '', n = '', j = '', also = [], done = [];
  _rpLines(out).forEach(function(l){
    if (l.indexOf('VERDICT: ') === 0){ v = l.slice(9); also = []; }
    if (l.indexOf('NEXT:') === 0) n = l.slice(5).trim();
    if (l.indexOf('ALSO:') === 0) also.push(l.slice(5).trim());
    if (l.indexOf('JUDGED: ') === 0) j = l.slice(8);
    var m = l.match(/Done[.] ([0-9]+)[/]([0-9]+) translated [|] ([0-9]+) quality-skipped/);
    if (m) done.push(m[1] + ' of ' + m[2] + ' translated' + (+m[3] ? ', ' + m[3] + ' below the OCR bar' : ''));
  });
  return {verdict: v, next: n, also: also, judged: j, done: done};
}
function _rpQuoted(n){ var m = String(n || '').match(/"([^"]*)"/); return m ? m[1] : ''; }
function _rpNext(next){
  var n = String(next || ''), m;
  if (n.indexOf('reingest_pages.py') >= 0){   /* REINGEST_2026_10_12: only the pages that changed */
    m = n.match(/--replace ([0-9]+)/);
    var pg = n.match(/--pages ([0-9,-]+)/);
    if (n.indexOf('--apply') < 0) return {step: 'reingest_plan', pages: pg ? pg[1] : '', label: 'Plan: only the changed pages (free)'};
    return {step: 'reingest', pages: pg ? pg[1] : '', replace: m ? +m[1] : null,
            label: (m && +m[1]) ? 'Re-ingest the changed pages (removes ' + m[1] + ' English)' : 'Re-ingest the changed pages'};
  }
  if (n.indexOf('etext_witness.py') >= 0){   /* ETEXT_WITNESS_2026_10_11 */
    if (n.indexOf('--ingest') >= 0){
      m = n.match(/--witness ([A-Za-z0-9_-]+)/);
      return m ? {step: 'witness', ingest: m[1], label: 'Ingest the witness as its own text'} : null;
    }
    m = n.match(/--file "([^"]+)"/);
    if (!m || n.indexOf('--page') >= 0) return null;
    var fname = m[1].split(_RP_BS).pop().split('/').pop();
    return n.indexOf('--write') >= 0 ? {step: 'witness', write: 1, file: fname, label: 'Make it a witness (its pages; not the database)'}
                                     : {step: 'witness', file: fname, label: 'Read it as a witness (free)'};
  }
  if (n.indexOf('--use-repaired') >= 0){
    m = n.match(/--replace ([0-9]+)/);
    return {step: 'use', replace: m ? +m[1] : null,
            label: m ? 'Use the repaired text (replaces ' + m[1] + ' English)' : 'Use the repaired text'};
  }
  if (n.indexOf('--as-is') >= 0) return {step: 'as_is', reason: _rpQuoted(n), label: 'Translate as is'};
  if (n.indexOf('--accept') >= 0) return {step: 'accept', reason: _rpQuoted(n), label: 'Accept as complete'};
  if (n.indexOf('--set-aside') >= 0) return {step: 'set_aside', label: 'Set aside: a better scan is wanted'};
  if (n.indexOf('--withdraw') >= 0) return {step: 'withdraw', reason: _rpQuoted(n), label: 'Withdraw it from the site'};   /* PATH_2026_10_12 */
  if (n.indexOf('--restore') >= 0) return {step: 'restore', label: 'Restore'};
  if (n.indexOf('--release') >= 0) return {step: 'release', label: 'Publish it to the site'};
  if (n.indexOf('--find-source') >= 0) return {step: 'find', label: 'Find a better source'};
  if (n.indexOf('--repair') >= 0){
    m = n.match(/--max-usd ([0-9.]+)/);
    var usd = m ? +m[1] : 1;
    return {step: 'repair', max_usd: usd, label: 'Repair the scan (at most $' + usd.toFixed(2) + ')'};
  }
  if (n.indexOf('Finish EN') >= 0) return {step: 'translate', label: 'Translate it now: English, then Hindi'};
  return null;
}
function _rpBox(doc){ return document.getElementById('rp-' + doc); }
function _rpSay(doc, text){
  var b = _rpBox(doc), o = b ? b.querySelector('.rpout') : null;
  if (o) o.textContent = text;
}
function _rpJudge(doc, text){
  if (!text) return;
  var el = document.getElementById('rpjudge-' + doc), b = _rpBox(doc);
  if (!el && b){ el = document.createElement('div'); el.className = 'rpjudge'; b.insertBefore(el, b.querySelector('.rpout')); }
  if (!el) return;
  el.textContent = 'The debris, judged: ' + text;
  var lv = text.split(':')[0].trim();
  if (lv === 'cosmetic' || lv === 'moderate' || lv === 'material') el.setAttribute('data-level', lv);
}
function _rpOffer(doc, next, also){
  var box = _rpBox(doc); if (!box) return;
  Array.prototype.slice.call(box.querySelectorAll('.rpnext')).forEach(function(x){ x.parentNode.removeChild(x); });
  var list = [_rpNext(next)].concat((also || []).map(_rpNext)), seen = {};
  list.forEach(function(s, i){
    if (!s || seen[s.step]) return;
    seen[s.step] = 1;
    var b = document.createElement('button');
    b.className = 'tr-rest rp rpnext' + (i ? ' rpalso' : ''); b.textContent = s.label;
    b.title = i ? (also[i - 1] || '') : next;
    b.onclick = function(){ repairStep(doc, s.step, b, s); };
    box.insertBefore(b, box.querySelector('.rpnext') ? box.querySelector('.rpnext').nextSibling : box.firstChild);
  });
}
async function repairStep(doc, step, btn, opt){
  opt = opt || {};
  if (step === 'library'){ location.href = '/library'; return; }
  var body = {doc: doc, step: step}, url = '/api/repair';
  if (step === 'translate'){
    if (!confirm('Translate ' + doc + ' now: English, then Hindi (one job, after the running translation). Passages '
                 + 'whose text did not change come from the cache at no cost. Go?')) return;
    url = '/api/translate'; body = {doc: doc, lang: 'both', limit: 0};
  }
  if (step === 'repair'){
    body.max_usd = opt.max_usd || 1;
    if (body.max_usd > 5){
      _rpSay(doc, 'The estimate is above the $5.00 one press may spend. Run it by hand: python scripts' + _RP_BS
             + 'repair_text.py --doc ' + doc + ' --repair --max-usd ' + body.max_usd.toFixed(2));
      return;
    }
    if (!confirm('Repair the scan of ' + doc + ': vision OCR on its pages, at most $' + body.max_usd.toFixed(2)
                 + ' (it stops before spending more). The database is not touched. Go?')) return;
  }
  if (step === 'use'){
    if (!confirm(opt.replace
        ? ('Use the repaired text of ' + doc + '. Its passages are replaced: ' + opt.replace + ' English translations, and the '
           + 'Hindi, vectors and pictures that point at the old passages, go with them. A backup is made first, and the '
           + 'site keeps its last version until you publish the new one. Go?')
        : ('Use the repaired text of ' + doc + '. Nothing translated is lost; a backup is made first. Go?'))) return;
    if (opt.replace != null) body.replace = opt.replace;   /* REINGEST_2026_10_12: --replace 0 (pictures) was never sent */
  }
  if (step === 'reingest_plan' || step === 'reingest'){   /* REINGEST_2026_10_12 */
    if (opt.pages) body.pages = opt.pages;
    if (step === 'reingest'){
      if (!confirm('Re-ingest the pages of ' + doc + ' that differ from its repaired text. A backup first; on those pages a '
                   + 'passage whose text is unchanged keeps its translations, the others are replaced'
                   + (opt.replace ? ' (' + opt.replace + ' English translations go)' : '') + '; the other pages are not '
                   + 'touched. Go?')) return;
      if (opt.replace != null) body.replace = opt.replace;
    }
  }
  if (step === 'set_aside' || step === 'as_is' || step === 'accept' || step === 'hold' || step === 'withdraw'){   /* PATH_2026_10_12: withdraw */
    var ask = {set_aside: 'Set ' + doc + ' aside: why? Its files are kept; the Library stops offering its translation until '
                          + 'it is restored.',
               as_is: 'Translate ' + doc + ' as is: the debris guard will let it through. Why?',
               accept: 'Accept ' + doc + ' as complete: what is left is not to be translated. Why?',
               hold: 'Hold ' + doc + ' from the site: the site keeps its last version until you publish. Why?',
               withdraw: 'Withdraw ' + doc + ' from the site: at the next mirror run the site retires its passages, English '
                         + 'and Hindi (Restore brings them back); they are kept here, out of Ask the Corpus. Why?'}[step];
    var dflt = opt.reason || {set_aside: 'needs a better scan', as_is: 'debris judged cosmetic',
                              accept: 'what is left is not Sanskrit', hold: 're-translating after the repair',
                              withdraw: 'its text is damaged: a better source is wanted'}[step];
    var why = prompt(ask, dflt);
    if (why === null) return;
    body.reason = why || dflt;
  }
  if (step === 'release'){
    if (!confirm('Publish ' + doc + ': the next mirror run (every two hours) sends it to the site as it is now. Go?')) return;
  }
  if (step === 'find'){
    var ai = document.getElementById('srcai-' + doc);
    body.ai = !!(ai && ai.checked);
    if (body.ai && !confirm('Let the AI judge the editions it finds: one call, about $0.002. Go?')) return;
  }
  if (step === 'fetch'){
    body.identifier = opt.identifier; body.kind = opt.kind || 'pdf';
    if (!confirm('Download ' + (body.kind === 'pdf' ? 'the PDF (' + (opt.mb || '?') + ' MB)' : 'the OCR text') + ' of '
                 + opt.identifier + ' from archive.org into sources' + _RP_BS + doc + '? Nothing goes into the inbox: '
                 + 'import it as a witness once you have looked at it.')) return;
  }
  if (step === 'witness'){   /* ETEXT_WITNESS_2026_10_11 */
    if (opt.file) body.file = opt.file;
    if (opt.url) body.url = opt.url;
    if (opt.write){
      body.write = 1;
      if (!confirm('Make the witness of ' + doc + ': its pages go to data' + _RP_BS + 'raw_witness, a line to data' + _RP_BS
                   + 'witnesses.jsonl, and the register keeps it off the site until you adopt it. The database is not '
                   + 'touched. Go?')) return;
    }
    if (opt.ingest){
      body.ingest = opt.ingest;
      if (!confirm('Ingest ' + opt.ingest + ' as its own text: a backup first, then its passages go into the database '
                   + '(after the running translation). The scan is not touched, and the site does not have it until you '
                   + 'adopt it. Go?')) return;
    }
  }
  var orig = btn ? btn.textContent : '';
  if (btn){ btn.disabled = true; btn.textContent = 'starting...'; }
  try{
    var r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    var d = await r.json();
    if (!d.job){
      _toast('Could not start: ' + (d.error || 'unknown'));
      if (btn){ btn.textContent = orig; btn.disabled = false; }
      return;
    }
    _rpSay(doc, _RP_DOING[step] || 'running...');
    _watchRepair(d.job, doc, step, btn, orig, 0);
  }catch(e){ _toast('Request failed: ' + e); if (btn){ btn.textContent = orig; btn.disabled = false; } }
}
async function _watchRepair(id, doc, step, btn, orig, n){
  try{
    var j = await (await fetch('/api/job/' + encodeURIComponent(id))).json();
    if (j.error){
      _rpSay(doc, 'The dashboard no longer knows this run (restarted?). Its outcome is in the Dashboard History.');
      if (btn){ btn.textContent = orig; btn.disabled = false; }
      return;
    }
    var lines = _rpLines(j.out), pre = document.getElementById('rplog-' + doc);
    if (pre) pre.textContent = lines.slice(-40).join(_RP_NL);
    if (j.state === 'done'){
      if (btn){ btn.textContent = step === 'assess' ? 'Assess again' : orig; btn.disabled = false; }
      var all = (j.out || '') + _RP_NL + (j.err || ''), v = _rpVerdict(all);
      var text = v.verdict;
      if (!text && step === 'translate'){
        text = /TRANSLATE_DEBRIS_GUARD|allow-debris/.test(all) ? 'held by the debris guard: assess it again'
             : (v.done.length ? v.done.join('; ') : (j.ok ? 'done' : 'it did not finish'));
      }
      text = text || (j.ok ? 'done' : 'it did not finish: the Dashboard History has its last lines');
      _rpSay(doc, text); _rpJudge(doc, v.judged); _rpOffer(doc, v.next, v.also);
      _toast(doc + ': ' + text);
      if ((step === 'find' || step === 'fetch' || step === 'witness' || step === 'benchmark') && document.getElementById('srclist-' + doc)) _rpSources(doc);
      if (j.ok && pre && step === 'translate') repairStep(doc, 'assess', null);
      if (j.ok && !pre && /^(set_aside|restore|use|reingest|withdraw|as_is|accept|hold|release|translate|judge_all|benchmark_all|path_all|redeem_all|witness_first)$/.test(step))
        setTimeout(function(){ location.reload(); }, 3000);
      return;
    }
    _rpSay(doc, (j.state === 'queued' ? 'queued: after the running database writer' : (_RP_DOING[step] || 'running...'))
                + (lines.length ? '  ' + lines[lines.length - 1] : ''));
  }catch(e){ if (n > 400){ if (btn){ btn.textContent = orig; btn.disabled = false; } return; } }
  setTimeout(function(){ _watchRepair(id, doc, step, btn, orig, n + 1); }, n < 45 ? 2000 : 10000);
}
function _rpEsc(s){ var d = document.createElement('div'); d.textContent = String(s == null ? '' : s); return d.innerHTML; }
async function _rpSources(doc){
  var list = document.getElementById('srclist-' + doc);
  if (!list) return;
  var d;
  try { d = await (await fetch('/api/repair/sources?doc=' + encodeURIComponent(doc))).json(); } catch (e) { return; }
  if (!d || d.missing){ list.innerHTML = '<p class="srcnone">No search yet. Press Find a better source.</p>' + _rpWitness(doc, d || {}) + _rpBench(doc, d || {}); list._data = d || {}; return; }
  var h = '<div class="srclinks">Search by hand: ' + (d.links || []).map(function(l){
    return '<a href="' + _rpEsc(l.url) + '" target="_blank" rel="noopener">' + _rpEsc(l.name) + '</a>'; }).join(' &middot; ')
    + '</div>';
  (d.wisdomlib_local || []).slice(0, 3).forEach(function(b){
    h += '<div class="srccard wl"><b>wisdomlib (local archive)</b>: <a href="' + _rpEsc(b.url) + '" target="_blank" rel="noopener">'
       + _rpEsc(b.book) + '</a>, ' + b.pages + ' pages archived</div>';
  });
  (d.candidates || []).slice(0, 12).forEach(function(c, i){
    var meta = [c.creator, c.publisher, c.year, c.language, c.pages ? c.pages + ' pages' : ''].filter(function(x){ return x; })
      .map(_rpEsc).join(' &middot; ');
    h += '<div class="srccard' + (c.current_scan ? ' cur' : '') + '"><div class="srchead"><span class="srcscore">' + Math.round(c.score)
       + '</span><a href="' + _rpEsc(c.details_url) + '" target="_blank" rel="noopener">' + _rpEsc(c.title || c.identifier) + '</a>'
       + (c.current_scan ? ' <span class="srctag">the scan you have</span>' : '') + '</div>'
       + '<div class="srcmeta">' + meta + '</div><div class="srcwhy">' + _rpEsc((c.why || []).join('; '))
       + (c.ai && c.ai.why ? ' &mdash; AI: ' + _rpEsc(c.ai.why) : '') + '</div><div class="srcacts">'
       + '<button class="tr-rest rp" data-i="' + i + '" onclick="_rpPreview(&#39;' + doc + '&#39;,this.dataset.i)">Preview here</button>'
       + (c.pdf_url && !c.current_scan ? '<button class="tr-rest rp" data-i="' + i + '" onclick="_rpFetch(&#39;' + doc
          + '&#39;,this.dataset.i,&#39;pdf&#39;,this)">Fetch the PDF' + (c.pdf_mb ? ' (' + c.pdf_mb + ' MB)' : '') + '</button>' : '')
       + (c.txt_url && c.purity != null && c.purity >= 0.85 && !c.current_scan ? '<button class="tr-rest rp" data-i="' + i
          + '" title="The share of its letters that are Devanagari: its script, not its fidelity (UI_CLARITY_2026_10_22)"'
          + ' onclick="_rpFetch(&#39;' + doc + '&#39;,this.dataset.i,&#39;text&#39;,this)">Fetch the OCR text ('
          + Math.round(100 * c.purity) + '% Devanagari)</button>' : '')
       + '</div></div>';
  });
  if (!(d.candidates || []).length) h += '<p class="srcnone">archive.org offered nothing' + ((d.errors || []).length ? ' (' + _rpEsc(d.errors[0]) + ')' : '')
    + '. Try the e-text sites above.</p>';
  h += '<p class="srcnone">Searched ' + _rpEsc(d.at || '') + ' as: ' + _rpEsc((d.words || []).join(' ')) + '</p>';
  // UI_CLARITY_2026_10_22: a share of Devanagari is the script of an OCR text, not its fidelity
  h += '<p class="srcnone">"% Devanagari" is the script of an OCR text, not its fidelity: archive.org&#39;s text of our '
     + 'Satapatha scan is 100% Devanagari and misreads 25 aksharas in 100 (ours 3.3; FIDELITY_2026_10_22). Fetch a text, '
     + 'then Benchmark the readings (free) to read it against ours, akshara by akshara.</p>';
  h += _rpWitness(doc, d) + _rpBench(doc, d);   // BENCHMARK_2026_10_11
  list.innerHTML = h; list._data = d;
}
function _rpWitness(doc, d){
  /* ETEXT_WITNESS_2026_10_11: the e-texts fetched for this text, its witnesses, and the pages they offer */
  var f = (d && d.fetched) || [], w = (d && d.witnesses) || [], h = '';
  if (f.length) h += '<div class="srcsub">Fetched into sources' + _RP_BS + _rpEsc(doc) + _RP_BS + '</div>';
  f.forEach(function(x){
    var act = (x.kind === 'text' && x.ok)
      ? '<button class="tr-rest rp" data-f="' + _rpEsc(x.name) + '" onclick="repairStep(&#39;' + doc
        + '&#39;,&#39;witness&#39;,this,{file:this.dataset.f})">Read it as a witness (free)</button>'
      : (x.kind === 'pdf' ? '<span class="srcwhy">A PDF: import it from the dashboard (Import path to inbox) as its own '
                            + 'text, and OCR it with vision.</span>' : '');
    h += '<div class="srccard"><div class="srchead"><b>' + _rpEsc(x.name) + '</b><span class="srcmeta">'
       + Math.max(1, Math.round((x.bytes || 0) / 1024)) + ' KB' + (x.url ? ' &middot; <a href="' + _rpEsc(x.url)
       + '" target="_blank" rel="noopener">its source</a>' : '') + '</span></div><div class="srcacts">' + act + '</div></div>';
  });
  w.forEach(function(x){
    var offers = (x.offers || []).filter(function(o){ return o.text; });
    h += '<div class="srccard wit"><div class="srchead"><b>Witness</b><span>' + _rpEsc(x.witness) + '</span>'
       + (x.state ? '<span class="srctag">' + _rpEsc(x.state) + '</span>' : '') + '</div>'
       + '<div class="srcmeta">' + _rpEsc(x.site || '') + ' &middot; ' + (x.verses || 0) + ' verses in ' + (x.pages || 0) + ' pages'
       + (x.coverage != null ? ' &middot; it reads ' + Math.round(100 * x.coverage) + '% of the scan&#39;s readable pages, in order '
          + Math.round(100 * (x.order || 0)) + '%' : '')
       + (x.ingested != null ? ' &middot; ingested: ' + x.ingested + ' passages' : '') + '</div>'
       + '<div class="srcwhy">' + _rpEsc(x.opinion || '') + '</div>'
       + '<div class="repairbar wbar" id="rp-' + _rpEsc(x.witness) + '">'
       + (x.ingested == null
          ? '<button class="tr-rest rp" data-w="' + _rpEsc(x.witness) + '" onclick="repairStep(&#39;' + doc
            + '&#39;,&#39;witness&#39;,this,{ingest:this.dataset.w})">Ingest it as its own text</button>'
          : '<button class="tr-rest rp" data-w="' + _rpEsc(x.witness) + '" onclick="repairStep(this.dataset.w,&#39;translate&#39;,this)">'
            + 'Translate it: English, then Hindi</button><button class="tr-rest rp" data-w="' + _rpEsc(x.witness)
            + '" onclick="repairStep(this.dataset.w,&#39;release&#39;,this)">Adopt it: publish it to the site</button>')
       + '<div class="rpout"></div></div>';
    if (offers.length){
      h += '<div class="srcsub">The pages the scan cannot read, as this witness reads them (' + offers.length + ')</div>';
      offers.slice(0, 40).forEach(function(o){
        h += '<details class="srcoffer"><summary>page ' + o.page + (o.refs ? ' &middot; ' + _rpEsc(o.refs) : '')
           + ' &middot; ' + _rpEsc(o.why) + '</summary><pre class="srcpre">' + _rpEsc(o.text) + '</pre></details>';
      });
    }
    h += '</div>';
  });
  return h;
}
function _rpBench(doc, d){
  /* BENCHMARK_2026_10_11: the readings of the text compared (benchmark_sources.py), and the opinion */
  var b = d && d.benchmark;
  if (!b || !(b.readings || []).length)
    return '<div class="srcsub">Benchmark</div><p class="srcnone">Not benchmarked yet: press Benchmark the readings (free).</p>';
  var f = function(v, k){ return v == null ? '-' : (+v).toFixed(k == null ? 2 : k); };
  var h = '<div class="srcsub">Benchmark, ' + _rpEsc(String(b.at || '').replace('T', ' ').slice(0, 16))
        + (b.reference ? ', against ' + _rpEsc(b.reference) : '') + '</div><div class="benchwrap"><table class="bench"><thead><tr>'
        + '<th>Reading</th><th>Pages</th><th>Letters</th><th>Misread</th><th>Pages hit</th><th>Level</th><th>Noise</th>'
        + '<th>Plausible</th><th>F1 with ours</th>'   /* QUALITY_2026_10_11: noise in the Devanagari, plausibility */
        + '<th>F1 with the critical text</th></tr></thead><tbody>';
  (b.readings || []).forEach(function(x){
    h += '<tr><td>' + _rpEsc(x.label) + '</td><td>' + x.pages + '</td><td>' + x.letters + '</td><td>' + f(x.misread_letters_pct)
       + '%</td><td>' + f(x.pages_misread_pct, 0) + '%</td><td><span class="lv" data-level="' + _rpEsc(x.level || '') + '">'
       + _rpEsc(x.level || '-') + '</span></td><td>' + (x.noise_pct == null ? '-' : f(x.noise_pct, 1) + '%') + '</td><td>'
       + (x.plausible_pct == null ? '-' : f(x.plausible_pct, 1) + '%') + '</td><td>' + f(x.f1_ours) + '</td><td>' + f(x.f1_ref) + '</td></tr>';
  });
  h += '</tbody></table></div>';
  (b.lines || []).forEach(function(l){ h += '<p class="benchline">' + _rpEsc(l) + '</p>'; });
  return h;
}
function _rpPreview(doc, i){
  var list = document.getElementById('srclist-' + doc), view = document.getElementById('srcview-' + doc);
  var c = list && list._data ? list._data.candidates[+i] : null;
  if (!c || !view) return;
  view.innerHTML = '<div class="srcviewbar"><b>' + _rpEsc(c.title || c.identifier) + '</b> <a href="' + _rpEsc(c.details_url)
    + '" target="_blank" rel="noopener">open on archive.org</a> <button class="tr-rest rp" onclick="this.parentNode.parentNode.innerHTML=&#39;&#39;">Close</button></div>'
    + '<iframe src="' + _rpEsc(c.embed_url) + '" loading="lazy" allowfullscreen></iframe>';
  view.scrollIntoView({behavior: 'smooth', block: 'start'});
}
function _rpFetch(doc, i, kind, btn){
  var list = document.getElementById('srclist-' + doc);
  var c = list && list._data ? list._data.candidates[+i] : null;
  if (c) repairStep(doc, 'fetch', btn, {identifier: c.identifier, kind: kind, mb: c.pdf_mb});
}"""


def _source_verdicts(folder=None) -> Dict[str, dict]:
    """The texts not in the ordinary state: data/source_verdicts.jsonl beside the database, written by
    repair_text.py; the latest record of a text wins. Never the database; a missing file is none."""
    p = pathlib.Path(folder if folder is not None else (ROOT / "data")) / "source_verdicts.jsonl"
    last: Dict[str, dict] = {}
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("doc"):
                    last[str(r["doc"])] = r
    except OSError:
        return {}
    return {d: r for d, r in last.items() if r.get("status") in _REPAIR_STATES}


def _repair_bar(code: str, mode="standard") -> str:
    """The repair bar under a card's notes. mode: standard | aside | repaired | in_repair (True means
    aside, as REPAIR_PATH called it)."""
    import html as _html
    mode = "aside" if mode is True else ("standard" if mode is False else mode)
    c = _html.escape(code, quote=True)
    b = lambda step, label, title: ('<button class="tr-rest rp" data-doc="%s" title="%s" onclick="repairStep(this.dataset.doc,'
                                    '&#39;%s&#39;,this)">%s</button>' % (c, title, step, label))
    if mode == "aside":
        btns = (b("restore", "Restore", "A better scan is in the inbox: offer this text again")
                + b("find", "Find a better source", "archive.org, the wisdomlib archive and the e-text sites"))
    elif mode == "repaired":
        btns = (b("translate", "&#9889; Translate it now: English, then Hindi", "One job; unchanged passages come from the cache")
                + b("assess", "Repair path: what now?", "Free: says what holds it, if anything"))
    elif mode == "in_repair":
        btns = (b("translate", "&#9889; Translate it now: English, then Hindi", "One job; unchanged passages come from the cache")
                + b("release", "Publish it to the site", "The next mirror run sends it to the site as it is now"))
    else:
        btns = (b("assess", "&#128295; Repair path: what now?", "Free: reads the database and the page files, judges the "
                  "debris, and says what the scan needs")
                + b("set_aside", "Set aside", "The scan cannot be repaired: set the text aside until a better scan is "
                    "found. Its files are kept."))
    return ('<div class="repairbar" id="rp-%s">%s<a class="rplink" href="/repair/%s" title="Its repair page: the steps, '
            'the debris judged, the Source desk, and the output of each run">details</a><div class="rpout"></div></div>'
            % (c, btns, c))


def _repair_html(code: str, acts_html: str, shown: list, rec, jd=None) -> str:   # JUDGE_DESK_2026_10_11: jd
    """The Library card's notes (as DESK_HEAL wrote them) and the repair bar under a note that the scan
    stopped the run. The text's state in the register changes what is shown."""
    import html as _html
    rec = rec or {}
    st = rec.get("status")
    at = _html.escape(str(rec.get("at") or "?")[:10])
    why = _html.escape(str(rec.get("reason") or ""))
    if st == "set_aside":
        return ('<div class="cardnote aside" title="data/source_verdicts.jsonl">Set aside on %s: %s. A better scan is '
                'wanted; its files are kept, and its translation is not offered until it is restored.</div>%s'
                % (at, why or "needs a better scan", _judged_note(jd, (), st) + _repair_bar(code, "aside")))
    if st == "complete":
        shown = [n for n in shown if n.get("kind") not in ("quality", "nothing")]
        acts_html += '<div class="cardnote state">Accepted as complete on %s: %s.</div>' % (at, why)
    elif st == "translate_as_is":
        shown = [n for n in shown if n.get("kind") != "held"]
        acts_html += ('<div class="cardnote state">To be translated as is (since %s): %s. The debris guard lets it '
                      'through.</div>' % (at, why))
    elif st == "witness":   # ETEXT_WITNESS_2026_10_11
        acts_html += ('<div class="cardnote state">A witness of %s (%s), made on %s: an e-text, local only. The site '
                      'does not have it until you adopt it (publish it), once it is translated.</div>'
                      % (_html.escape(str(rec.get("of") or "?")), _html.escape(str(rec.get("site") or "e-text")), at))
    elif st == "in_repair":
        acts_html += ('<div class="cardnote state">In repair since %s (%s): the site keeps its last version (%s English, '
                      '%s Hindi) until you publish this one. The repair replaced its Sanskrit, so the English and the '
                      'Hindi made from the old reading were cleared (the backup taken before the repair keeps them): '
                      'EN counts the working English made since, SC the scholarly English. Publishing waits for the '
                      'working English and the Hindi (Finish EN, then Add Hindi), or publishes it now with what it '
                      'has (repair_text.py --release --force).</div>'   # UI_CLARITY_2026_10_22
                      % (at, why, rec.get("en_before", "?"), rec.get("hi_before", "?")))
    elif st == "withdrawn":   # PATH_2026_10_12
        acts_html += ('<div class="cardnote aside" title="data/source_verdicts.jsonl">Withdrawn from the site on %s: %s. The '
                      'site has retired its passages; they are kept here, out of Ask the Corpus, until a better source '
                      'replaces them (Restore sends them back).</div>' % (at, why))
    for n in shown:
        acts_html += ('<div class="cardnote%s" title="%s">%s</div>'
                      % (" repaired" if n.get("kind") == "repaired" else "",
                         _html.escape(n.get("detail") or ""), _html.escape(n.get("text") or "")))
    kinds = {n.get("kind") for n in shown}
    acts_html += _judged_note(jd, kinds, st)   # JUDGE_DESK_2026_10_11
    if st in ("in_repair", "witness"):   # ETEXT_WITNESS_2026_10_11: a witness too
        acts_html += _repair_bar(code, "in_repair")
    elif st == "withdrawn":   # PATH_2026_10_12: Restore, Find a better source
        acts_html += _repair_bar(code, "aside")
    elif "repaired" in kinds:
        acts_html += _repair_bar(code, "repaired")
    elif kinds & {"held", "quality", "nothing"}:
        acts_html += _repair_bar(code, "standard")
    return acts_html


def _repair_waiting(rows, cats, notes, aside, judged=None) -> str:   # JUDGE_DESK_2026_10_11: judged
    """The texts the Library does not list (no English yet) whose last run stopped because of the scan,
    that were repaired, or that are in the register: each with its notes, its translate buttons (unless
    set aside) and its repair path."""
    import html as _html
    listed = {d[0] for docs in cats.values() for d in docs}
    cards = ""
    rdm = _redeem()   # REDEEM_2026_10_14: a text paid for whose English a better reading replaced says so
    for code, title, _cat, total, en in rows:
        if code in listed or not (notes.get(code) or code in aside):
            continue
        rec = aside.get(code) or {}
        c = _html.escape(str(code), quote=True)
        _hold = _hold_reason(code, rec, rdm)   # HOLD_2026_10_14: no translate buttons while the scan or the source comes first
        acts = _hold_note(code, _hold, rec) if (rec.get("status") == "set_aside" or _hold) else (
            '<div class="cardacts"><button class="tr-rest" data-doc="%s" title="Translate its English" '
            'onclick="translateRest(this.dataset.doc,&#39;en&#39;,this)">&#9889; Finish EN</button>'
            '<button class="tr-rest hi" data-doc="%s" title="Translate its Hindi" '
            'onclick="translateRest(this.dataset.doc,&#39;hi&#39;,this)">&#2361;&#2367; Add Hindi</button></div>' % (c, c))
        inner = _repair_html(code, acts, list(notes.get(code, [])), aside.get(code), (judged or {}).get(code))
        if not inner:
            continue
        cards += ('<div class="card-wrap waiting"><div class="card"><div class="ttl">%s</div><div class="code">%s</div>'
                  '<div class="meta"><span class="badge en">EN %d/%d</span></div></div>%s%s</div>'
                  % (_html.escape(str(title)), _html.escape(str(code)), int(en or 0), int(total or 0),
                     _redeem_note(code, rdm), inner))   # REDEEM_2026_10_14
    if not cards:
        return ""
    return ('<h2 class="cat">Not yet readable</h2><p class="rpintro">No English yet. Each card says what held its last run '
            'and offers the next step: translate it when nothing holds it, repair the scan, or look for a better source.'
            '</p><div class="grid">%s</div>' % cards)


@app.route("/api/repair", methods=["GET", "POST"])
def api_repair():
    """POST {doc, step, ...}: one step of a text's repair path, as a run of repair_text.py (kind
    "repair"; "use" is kind "repair_use", under the translate lock) or, for "fetch", of source_desk.py.
    GET says the path is there (the dashboard page asks before it links to /repair/<doc>)."""
    if request.method == "GET":
        return jsonify({"ok": True, "mark": "REPAIR_PATH_2026_10_10", "heal": "REPAIR_HEAL_2026_10_11",
                        "steps": list(_REPAIR_STEPS), "max_usd": _REPAIR_MAX_USD})
    data = request.get_json(silent=True) or {}
    step = str(data.get("step") or "assess")
    doc = "corpus" if step in ("judge_all", "benchmark_all", "path_all", "redeem_all", "witness_first") else _validate_doc(data.get("doc"))   # WITNESS_FIRST_2026_12_11   # REDEEM_2026_10_14: redeem_all   # PATH_2026_10_12: path_all   # JUDGE_DESK_2026_10_11; BENCHMARK_2026_10_11
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    if step not in _REPAIR_STEPS:
        return jsonify({"error": "unknown step %r (one of %s)" % (step, ", ".join(_REPAIR_STEPS))}), 400
    reason = " ".join(str(data.get("reason") or "").split())[:300]
    argv = [script("repair_text.py"), "--doc", doc, "--from-dashboard"]
    if step == "repair":
        try:
            usd = float(data.get("max_usd") or 1.0)
        except (TypeError, ValueError):
            return jsonify({"error": "max_usd must be a number"}), 400
        if usd > _REPAIR_MAX_USD:
            return jsonify({"error": "$%.2f is above the $%.2f one press may spend; run it by hand: python "
                                     "scripts\\repair_text.py --doc %s --repair --max-usd %.2f"
                                     % (usd, _REPAIR_MAX_USD, doc, usd)}), 400
        argv += ["--repair", "--max-usd", "%.2f" % max(0.05, usd)]
    elif step == "use":
        argv.append("--use-repaired")
        if data.get("replace") not in (None, ""):
            try:
                argv += ["--replace", str(int(data.get("replace")))]
            except (TypeError, ValueError):
                return jsonify({"error": "replace must be a whole number"}), 400
    elif step == "set_aside":
        argv += ["--set-aside", reason or "needs a better scan"]
    elif step == "as_is":
        argv += ["--as-is", reason or "debris judged cosmetic"]
    elif step == "accept":
        argv += ["--accept", reason or "what is left is not Sanskrit"]
    elif step == "hold":
        argv += ["--hold", reason or "re-translating after the repair"]
    elif step in ("restore", "release"):
        argv.append("--" + step)
    elif step == "find":
        argv.append("--find-source")
        if data.get("ai"):
            argv.append("--ai")
    elif step == "fetch":
        ident = str(data.get("identifier") or "")
        kind = str(data.get("kind") or "pdf")
        if not re.match(r"^[A-Za-z0-9._\-]{1,120}$", ident) or kind not in ("pdf", "text"):
            return jsonify({"error": "fetch needs an archive.org identifier and kind pdf or text"}), 400
        argv = [script("source_desk.py"), "--doc", doc, "--fetch", ident, "--kind", kind]
    elif step == "witness":   # ETEXT_WITNESS_2026_10_11: read, write or ingest an e-text witness
        argv = [script("etext_witness.py"), "--doc", doc, "--from-dashboard"]
        f, url, ing = str(data.get("file") or ""), str(data.get("url") or "").strip(), str(data.get("ingest") or "")
        if ing:
            if not re.match(r"^[A-Za-z0-9_\-]{1,200}$", ing) or not ing.startswith(doc + "__w_"):
                return jsonify({"error": "ingest needs a witness of this text (<doc>__w_<site>)"}), 400
            argv += ["--ingest", "--witness", ing]
        elif f:
            if not re.match(r"^[A-Za-z0-9._\- ()]{1,160}$", f) or f.startswith("."):
                return jsonify({"error": "file must be the name of a file in sources\\<doc>\\"}), 400
            argv += ["--file", str(SOURCES_DIR / doc / f)]
        elif url:
            if not re.match(r"^https?://[^\s\"'<>]{4,500}$", url):
                return jsonify({"error": "url must be an http(s) link"}), 400
            argv += ["--url", url]
        else:
            return jsonify({"error": "witness needs a file, a url, or a witness to ingest"}), 400
        if data.get("write") and not ing:
            argv.append("--write")
    elif step == "benchmark":   # BENCHMARK_2026_10_11: free and read-only
        argv = [script("benchmark_sources.py"), "--doc", doc, "--from-dashboard"]
    elif step == "benchmark_all":
        argv = [script("benchmark_sources.py"), "--all", "--from-dashboard"]
    elif step == "judge_all":   # JUDGE_DESK_2026_10_11
        argv = [script("repair_text.py"), "--judge-all"]
    elif step == "withdraw":   # PATH_2026_10_12: off the site (the mirror retires it there), out of Ask here
        argv += ["--withdraw", reason or "its text is damaged: a better source is wanted"]
    elif step == "path_all":   # PATH_2026_10_12: free and read-only
        argv = [script("text_path.py"), "--from-dashboard"]
    elif step == "path_doc":   # DESK_FRESH_2026_11_11: free; the database read-only, its row put into the chart
        argv = [script("text_path.py"), "--doc", doc, "--write", "--from-dashboard"]
    elif step == "witness_first":   # WITNESS_FIRST_2026_12_11: free and read-only; /witness-first shows it
        argv = [script("witness_first.py"), "--from-dashboard"]
    elif step == "redeem_all":   # REDEEM_2026_10_14: free and read-only
        argv = [script("redeem.py"), "--from-dashboard"]
    elif step in ("reingest_plan", "reingest"):   # REINGEST_2026_10_12: the plan is read-only; the re-ingest a writer
        argv = [script("reingest_pages.py"), "--doc", doc, "--from-dashboard"]
        pages = str(data.get("pages") or "")
        if pages:
            if not re.match(r"^[0-9][0-9,\-]{0,199}$", pages):
                return jsonify({"error": "pages must be numbers and ranges: 2,20-21"}), 400
            argv += ["--pages", pages]
        if step == "reingest":
            argv.append("--apply")
            if data.get("replace") not in (None, ""):
                try:
                    argv += ["--replace", str(int(data.get("replace")))]
                except (TypeError, ValueError):
                    return jsonify({"error": "replace must be a whole number"}), 400
    kind = "repair_use" if step in ("use", "reingest") or (step == "witness" and data.get("ingest")) else "repair"   # ETEXT_WITNESS_2026_10_11; REINGEST_2026_10_12
    return jsonify({"job": launch(kind, doc, py(*argv), mode=step), "kind": kind, "step": step})


def _witness_info(doc: str) -> dict:
    """ETEXT_WITNESS_2026_10_11: the files fetched into sources/<doc>/ and the witnesses of the text (from
    data/witnesses.jsonl, their align.json and the register), for the repair page. Small files only."""
    import re as _re
    ok_name = _re.compile(r"^[A-Za-z0-9._\- ()]{1,160}$")
    ok_url = _re.compile(r"^https?://[^\s\"'<>]{4,500}$")
    fetched, wits = [], []
    try:
        for f in sorted((SOURCES_DIR / doc).iterdir()):
            if not f.is_file() or f.name.endswith((".json", ".part")):
                continue
            side = {}
            try:
                side = json.loads(f.with_name(f.name + ".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            url = str(side.get("url") or side.get("details") or "")
            fetched.append({"name": f.name, "bytes": f.stat().st_size, "ok": bool(ok_name.match(f.name)) and not f.name.startswith("."),
                            "kind": "pdf" if f.suffix.lower() == ".pdf" else "text", "url": url if ok_url.match(url) else ""})
    except OSError:
        pass
    seen = {}
    try:
        for line in WITNESSES_LOG.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("doc") == doc and r.get("witness"):
                seen[r["witness"]] = dict(seen.get(r["witness"], {}), **r)
    except OSError:
        pass
    reg = {}
    try:
        for line in (WITNESSES_LOG.parent / "source_verdicts.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("doc") in seen:
                reg[r["doc"]] = r.get("status")
    except OSError:
        pass
    for w, r in sorted(seen.items(), key=lambda x: str(x[1].get("at") or "")):
        al = {}
        try:
            al = json.loads((WITNESS_DIR / w / "align.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        offers = [dict(o, text=str(o.get("text") or "")[:1500]) for o in (al.get("offers") or [])[:40] if isinstance(o, dict)]
        url = str(r.get("url") or "")
        wits.append({"witness": w, "site": r.get("site"), "verses": r.get("verses"), "pages": r.get("pages"),
                     "coverage": r.get("coverage"), "order": r.get("order"), "opinion": r.get("opinion"),
                     "ingested": r.get("ingested"), "at": r.get("at"), "url": url if ok_url.match(url) else "",
                     "state": {"witness": "local only", "released": "adopted"}.get(reg.get(w), reg.get(w) or ""),
                     "offers": offers})
    return {"fetched": fetched, "witnesses": wits}


# BENCHMARK_2026_10_11 -------------------------------------------------------------------------
# The readings of each text compared (scripts/benchmark_sources.py: Tesseract, vision, the repair, the
# database, the text before its repair, archive.org's OCR, the witnesses and the critical e-texts), and
# the effect of the debris on the translation, measured. Small files only (data/benchmarks/).
BENCH_DIR = ROOT / "data" / "benchmarks"


# BENCH_DESK_2026_10_16 -------------------------------------------------------------------------------------------
# What the dashboard shows of the state of things, wired to what can be done about it:
#   - BM1 (scripts/bench_mitra.py, our English against published translations) at the head of the Benchmarks page:
#     what each arm has made, what the judge has read, what it cost, the last report's numbers (marked stale when a
#     step has run since), the caps, and the next step as a button: a job of kind "bench", a paid one asks first and
#     is capped (--max-usd, at most _BM1_MAX_USD a press). Its report is served here, on this computer only.
#   - each row of the dashboard's table says what the register holds of its text (withdrawn, set aside, in repair)
#     and how much of it has scholarly English (a link to /scholar/<doc>);
#   - the Usage tab: the Claude credit beside the spend cap, the steps since the credit began by name (BM1's apart),
#     and BM1's line.
BM1_DIR = pathlib.Path(os.environ.get("SA_BENCH_DIR") or (ROOT.parent / "benchmarks" / "bm1"))
BM1_LEDGER = "data/context.db"   # the real ledger: the caps, and the prices measured
_BM1_MAX_USD = 12.0     # the most one press may spend; above it, run bench_mitra.py by hand
_BM1_CACHE = {"at": 0.0, "res": None}
_BM1_ARMS = ("flash", "sonnet1", "scholar")
_BM1_BILL = {"flash": "the spend cap (Google)", "sonnet1": "the Claude credit",
             "scholar": "the Claude credit (its judge on the spend cap)", "score": "the spend cap (Google)"}


def _bm1_jobs() -> list:
    """BM1's jobs running or waiting (kind "bench")."""
    with JOBS_LOCK:
        return [{"id": j.id, "mode": j.mode, "state": "running" if j.active else "queued",
                 "elapsed_s": round(time.time() - j.start, 1)} for j in JOBS.values() if j.kind == "bench" and j.ok is None]


def _bm1_state(fresh: bool = False, db: str = None) -> dict:
    """BM1 as it stands (read-only): the sample, each arm's verses per text with its price, the judge's reading, the
    spend per arm, the last report's numbers, the caps, and the next step with its price. {"error"} when it cannot be
    read; {"made": False} before its sample is made."""
    now_ = time.time()
    if not fresh and _BM1_CACHE["res"] is not None and now_ - _BM1_CACHE["at"] < 20:
        return dict(_BM1_CACHE["res"], running=_bm1_jobs())
    res = {"dir": str(BM1_DIR), "made": False, "mark": "BENCH_DESK_2026_10_16"}
    db = db or BM1_LEDGER
    try:
        import bench_mitra as bm
        sample = bm.load_sample(BM1_DIR)
        if sample:
            specs = list(bm.FILES)
            res["made"] = True
            res["texts"] = [{"key": f["key"], "title": f["title"], "verses": len(bm.window(sample, f["key"]))}
                            for f in specs]
            p, caps = dict(bm.PRIOR, judge=bm.ST.JUDGE_COST_NOW, how={}), None
            if pathlib.Path(db).exists():
                mcon = bm.open_ro(db)
                try:
                    p = bm.prices(mcon, BM1_DIR)
                    _credit_env_fresh()   # DESK_FRESH_2026_11_11
                    caps = bm.caps(mcon)
                finally:
                    mcon.close()
            res["prices"] = {k: v for k, v in p.items() if k != "how"}
            res["caps"] = caps
            arms = {}
            for arm in bm.ARMS:
                todo = bm.todo_of(BM1_DIR, sample, specs, arm)
                left = sum(todo.values())
                c_, g_ = bm.split_cost(arm, left, p)
                arms[arm] = {"label": bm.ARM[arm]["label"], "todo": todo, "left": left, "usd": round(c_ + g_, 4),
                             "max_usd": max(0.25, round((c_ + g_) * 1.3 + 0.05, 2)), "bill": _BM1_BILL[arm],
                             "how": (p.get("how") or {}).get(arm, "")}
            res["arms"] = arms
            miss = bm.missing_arms(BM1_DIR, sample, specs)
            res["missing"] = [list(m) for m in miss]
            res["judged"] = len(bm.judged(BM1_DIR))
            res["to_judge"] = None if miss else len(bm.judge_tasks(BM1_DIR, sample, specs, True))
            res["spend"] = {a: {"claude": round(v["claude"], 4), "google": round(v["google"], 4)}
                            for a, v in bm.spend(BM1_DIR).items()}
            sp_path, jl, summ = BM1_DIR / "spend.jsonl", BM1_DIR / "judge.jsonl", BM1_DIR / "BM1_summary.json"
            last = max([x.stat().st_mtime for x in (sp_path, jl) if x.exists()] or [0.0])
            if summ.exists():
                try:
                    res["summary"] = json.loads(summ.read_text(encoding="utf-8"))
                    res["summary_at"] = time.strftime("%d %b, %H:%M", time.localtime(summ.stat().st_mtime))
                    res["stale"] = summ.stat().st_mtime < last
                except (OSError, ValueError):
                    pass
            nxt = None
            for arm in bm.ARMS:
                if arms[arm]["left"]:
                    nxt = {"step": "arm", "arm": arm, "usd": arms[arm]["usd"], "max_usd": arms[arm]["max_usd"],
                           "bill": arms[arm]["bill"],
                           "label": "Run %s on the %d verse(s) it has not made" % (arm, arms[arm]["left"])}
                    break
            if nxt is None and res["to_judge"]:
                est = res["to_judge"] * float(p.get("judge") or bm.ST.JUDGE_COST_NOW)
                nxt = {"step": "score", "usd": round(est, 4), "max_usd": max(0.25, round(est * 1.3 + 0.05, 2)),
                       "bill": _BM1_BILL["score"],
                       "label": "Judge the %d English not yet read (the arms' and the published)" % res["to_judge"]}
            if nxt is None and (not summ.exists() or res.get("stale")):
                nxt = {"step": "report", "usd": 0.0, "max_usd": 0.0, "bill": "free", "label": "Make the report again (free)"}
            res["next"] = nxt
    except Exception as ex:   # the dashboard is never stopped by BM1
        res["error"] = "%s: %s" % (type(ex).__name__, str(ex)[:300])
    _BM1_CACHE.update(at=now_, res=res)
    return dict(res, running=_bm1_jobs())


def _bm1_line(s: dict) -> dict:
    """BM1 in one line, for the Usage tab."""
    if not s.get("made"):
        return {"made": False, "error": s.get("error")}
    total = sum(int(t.get("verses") or 0) for t in s.get("texts") or [])
    arms = s.get("arms") or {}
    sp = s.get("spend") or {}
    cl = sum(float(v.get("claude") or 0) for v in sp.values())
    gg = sum(float(v.get("google") or 0) for v in sp.values())
    judge = ("the judge waits for every arm" if s.get("missing") else
             ("the judge has %d English to read" % s["to_judge"]) if s.get("to_judge") else "the judge has read them all")
    return {"made": True, "next": (s.get("next") or {}).get("label") or "",
            "line": "%s of %d verses made; %s; $%.2f spent (Claude $%.2f, Google $%.2f)" % (
                ", ".join("%s %d" % (a, total - int(v.get("left") or 0)) for a, v in arms.items()), total, judge,
                cl + gg, cl, gg)}


def _bm1_usd(x) -> str:
    x = float(x or 0.0)
    return ("$%.2f" % x) if (x >= 0.995 or x == 0) else ("$%.3f" % x)


def _bm1_btn(label: str, step: str, arm: str = "", usd: float = 0.0, ask: str = "", nxt: bool = False) -> str:
    import html as _h
    return ('<button class="tr-rest rp%s" data-step="%s" data-arm="%s" data-usd="%s" data-ask="%s" '
            'onclick="bm1Step(this)">%s</button>' % (" rpnext" if nxt else "", _h.escape(step, quote=True),
                                                     _h.escape(arm, quote=True), ("%.2f" % usd) if usd else "",
                                                     _h.escape(ask, quote=True), _h.escape(label)))


def _bm1_ci(d: dict, key: str) -> str:
    """A difference and its interval, in bold when the interval leaves out nought."""
    v, ci = d.get(key), d.get(key + "_ci")
    if v is None:
        return "-"
    s = "%+.2f" % float(v) + (" [%+.2f, %+.2f]" % (ci[0], ci[1]) if ci else "")
    return ("<b>%s</b>" % s) if ci and (ci[0] > 0 or ci[1] < 0) else s


def _bm1_row(name: str, v: dict, arms: list) -> str:
    import html as _h
    e = _h.escape
    ch = "".join('<td class="n" title="folded: %s">%s</td>' % (e(str((v.get("chrf_folded") or {}).get(a, "-"))),
                                                              e(str((v.get("chrf") or {}).get(a, "-")))) for a in arms)
    jd = v.get("judge") or {}
    js = "".join('<td class="n">%s</td>' % (("%.2f / %.2f &middot; %.0f%%" % (jd[a]["fidelity"], jd[a]["fluency"],
                                                                         jd[a]["pass"])) if a in jd else "-")
                 for a in list(arms) + ["reference"])
    df = v.get("diff") or {}
    ds = "<br>".join("%s: chrF %s%s" % (e(k.replace("-", " - ")), _bm1_ci(d, "chrf"),
                                        ("; fidelity %s" % _bm1_ci(d, "fidelity")) if d.get("fidelity") is not None else "")
                     for k, d in df.items())
    return ('<tr><td>%s%s</td><td class="n">%s (%s)</td>%s%s<td class="bmsmall">%s</td></tr>'
            % (e(name), ('<br><span class="bmsmall">%d unit(s) whose published English seems a neighbour\'s</span>'
                          % v["misaligned"]) if v.get("misaligned") else "", v.get("units", 0), v.get("verses", 0), ch, js,
               ds or "-"))


def _bm1_html() -> str:
    """BM1's section of the Benchmarks page. Never raises."""
    import html as _h
    e = _h.escape
    try:
        s = _bm1_state(fresh=True)
    except Exception as ex:
        s = {"error": "%s: %s" % (type(ex).__name__, ex)}
    head = (_BM1_CSS + '<div class="srcpage bm1" id="bm1"><h2 class="bmh">Translation benchmark: BM1</h2>'
            '<p class="rpintro" style="margin:0 0 10px">Our three ways of making English (gemini-2.5-flash in one pass, as '
            'the working English is made; Claude Sonnet 5.5 in one pass; the scholarly pipeline), on the same 200 verses of '
            'eight Hindu texts, scored against the published English of the Mitrasamgraha test set (chrF) and by our judge '
            'on the Sanskrit alone (judge-v1, unchanged). Private evaluation: the dataset\'s text stays in <code>%s</code>, '
            'outside the repository, and never reaches the site. The method: docs/BENCH_MITRA_2026-10-16.md.</p>'
            % e(s.get("dir") or str(BM1_DIR)))
    out_box = '<div class="rpout" id="bm1out"></div></div><pre class="bmlog" id="bm1log"></pre>'
    if s.get("error"):
        return head + '<p class="srcnone">BM1 could not be read: %s</p></div>' % e(s["error"])
    if not s.get("made"):
        return (head + '<div class="repairbar">' + _bm1_btn("Make the sample (free)", "sample", nxt=True) + out_box
                + '</div>')
    texts, arms, nxt = s.get("texts") or [], s.get("arms") or {}, s.get("next") or {}
    run = s.get("running") or []
    h = [head]
    if run:
        h.append('<p class="bmrun" id="bm1running" data-job="%s">Running: %s (%s, %d min). Its last lines are below; the '
                 'page shows the outcome when it ends.</p>' % (e(run[0]["id"], quote=True), e(run[0]["mode"] or "bench"),
                                                              e(run[0]["state"]), int(run[0]["elapsed_s"] // 60)))
    cp = s.get("caps") or {}
    if cp:
        h.append('<p class="bmcaps">The Claude credit: <b>%s</b> left of %s (it expires %s). The spend cap (Google): '
                 '<b>%s</b> left of %s%s.</p>' % (_bm1_usd(cp.get("credit_left")), _bm1_usd(cp.get("credit_cap")),
                                                  e(str(cp.get("credit_expires") or "")), _bm1_usd(cp.get("cap_left")),
                                                  _bm1_usd(cp.get("cap")), ", paused" if cp.get("paused") else ""))
    if nxt:
        h.append('<p class="bmnextline"><b>Next:</b> %s%s.</p>' % (e(nxt["label"]), (", about %s on %s" % (
            _bm1_usd(nxt["usd"]), e(nxt["bill"]))) if nxt.get("usd") else ""))
    elif not run:
        h.append('<p class="bmnextline"><b>Done:</b> every arm has its English, the judge has read it, and the report is '
                 'up to date. Next come BM3 (the blind side-by-side) and BM2 (a person\'s gold set).</p>')
    th = "".join("<th>%s</th>" % e(a) for a in arms)
    rows = ""
    for t in texts:
        cells = ""
        for a in arms:
            n = int(t["verses"])
            done = n - int((arms[a].get("todo") or {}).get(t["key"], 0))
            cells += ('<td class="bmok">%d/%d &#10003;</td>' % (done, n)) if done >= n else ('<td class="bmtodo">%d/%d</td>'
                                                                                              % (done, n))
        rows += "<tr><td>%s</td>%s</tr>" % (e(t["title"]), cells)
    sp = s.get("spend") or {}

    def spent(a):
        v = sp.get(a) or {}
        parts = [("%s Claude" % _bm1_usd(v["claude"])) if v.get("claude") else "",
                 ("%s Google" % _bm1_usd(v["google"])) if v.get("google") else ""]
        return " + ".join(x for x in parts if x) or "-"
    rows += '<tr class="bmfoot"><td>Spent</td>%s</tr>' % "".join("<td>%s</td>" % e(spent(a)) for a in arms)
    rows += '<tr class="bmfoot"><td>A verse</td>%s</tr>' % "".join(
        '<td title="%s">%s</td>' % (e(arms[a].get("how") or "", quote=True), _bm1_usd((s.get("prices") or {}).get(a)))
        for a in arms)
    h.append('<table class="srct bmgrid"><thead><tr><th>Text</th>%s</tr></thead><tbody>%s</tbody></table>' % (th, rows))
    jline = ("The judge waits until every arm has its English (%s): the scholarly arm's sentences decide the units "
             "every arm is judged on." % e(", ".join("%s on %s" % (m[0], m[1]) for m in (s.get("missing") or [])[:6]))
             if s.get("missing") else ("The judge: %d read, %d to read." % (s.get("judged") or 0, s.get("to_judge") or 0)))
    h.append('<p class="bmcaps">%s</p>' % jline)
    bar = ""
    if not run:
        for a, v in arms.items():
            if v["left"]:
                bar += _bm1_btn("Run %s: %d verse(s), about %s, at most %s" % (a, v["left"], _bm1_usd(v["usd"]),
                                                                            _bm1_usd(v["max_usd"])),
                                "arm", a, v["max_usd"],
                                "Run %s on the %d verse(s) it has not made: it spends at most %s, on %s, and stops before "
                                "spending more. Go?" % (a, v["left"], _bm1_usd(v["max_usd"]), v["bill"]),
                                nxt=(nxt.get("step") == "arm" and nxt.get("arm") == a))
        if not s.get("missing") and s.get("to_judge"):
            sn = nxt if nxt.get("step") == "score" else {}
            est = s["to_judge"] * float((s.get("prices") or {}).get("judge") or 0.0027)
            mx = sn.get("max_usd") or max(0.25, round(est * 1.3 + 0.05, 2))
            bar += _bm1_btn("Judge them: %d English, about %s, at most %s" % (s["to_judge"], _bm1_usd(est), _bm1_usd(mx)),
                            "score", "", mx, "Let judge-v1 read the %d English not yet read (and the published English, "
                            "as a calibration): it spends at most %s, on the spend cap (Google), and stops before "
                            "spending more. Go?" % (s["to_judge"], _bm1_usd(mx)), nxt=bool(sn))
        bar += _bm1_btn("Make the report again (free)", "report", nxt=(nxt.get("step") == "report"))
        bar += _bm1_btn("Settle the ledger (free)", "settle")
    bar += ('<a class="rplink" href="/benchmarks/bm1/report" target="_blank">The full report (private: the dataset\'s '
            'text)</a>')
    h.append('<div class="repairbar">' + bar + out_box)
    summ = s.get("summary") or {}
    sc = summ.get("scopes") or {}
    if sc.get("all", {}).get("units"):
        al = sc["all"]
        aa = [a for a in _BM1_ARMS if a in (al.get("chrf") or {})]
        scored = [t for t in texts if (sc.get(t["key"]) or {}).get("units")]
        note = []
        if len(scored) < len(texts):
            note.append("scored on %d of the %d texts" % (len(scored), len(texts)))
        if not al.get("judge"):
            note.append("the judge has not read them yet: chrF only")
        if s.get("stale"):
            note.append("a step has run since this report: make it again")
        hd = ("<th>Scope</th><th>Units (verses)</th>" + "".join("<th>chrF %s</th>" % e(a) for a in aa)
              + "".join("<th>judge %s</th>" % e(a) for a in aa + ["reference"]) + "<th>Differences [95%]</th>")
        body = "".join(_bm1_row((sc.get(k) or {}).get("name") or k, sc[k], aa) for k in ("all", "core", "aligned")
                       if (sc.get(k) or {}).get("units"))
        per = "".join(_bm1_row(t["title"], sc[t["key"]], aa) for t in scored)
        h.append('<h3 class="bmh3">The last report (%s)%s</h3>' % (e(s.get("summary_at") or ""), (
            ' <span class="bmwarn">%s</span>' % e("; ".join(note))) if note else ""))
        h.append('<table class="srct bmres"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (hd, body))
        if per:
            h.append('<details><summary class="bmsmall">Text by text</summary><table class="srct bmres"><thead><tr>%s</tr>'
                     '</thead><tbody>%s</tbody></table></details>' % (hd, per))
        h.append('<p class="bmsmall">How to read it: chrF is how close an English is to the published 19th-century '
                 'English (higher is closer), not how faithful it is; the scholarly register (modern prose, names in IAST, '
                 'notes apart) is further from it by design. The judge reads the Sanskrit alone: fidelity / fluency, 1 to '
                 '5, and the share of verses with both 4 or more. A difference is in bold when its 95% interval leaves out '
                 'nought.</p>')
    h.append("</div>")
    return "".join(h)


_BM1_CSS = """<style>/* BENCH_DESK_2026_10_16 */
.bm1{margin-bottom:22px;border-bottom:1px solid var(--border);padding-bottom:16px}
.bmh{font-size:15px;color:var(--gold);margin:0 0 6px;font-weight:700}
.bmh3{font-size:13px;color:var(--gold);margin:14px 0 6px;font-weight:600}
.bmcaps,.bmnextline,.bmrun{font-size:12px;margin:6px 0;color:var(--cream)}
.bmrun{color:#e6c27a}
.bmgrid td,.bmgrid th,.bmres td,.bmres th{font-size:11.5px;padding:4px 8px}
.bmok{color:#9fd8b5}.bmtodo{color:#e6c27a}
.bmfoot td{color:var(--muted);font-size:11px}
.bmsmall{font-size:11px;color:var(--muted)}
.bmwarn{font-size:11px;color:#e6c27a;font-weight:400}
td.n{text-align:right;font-variant-numeric:tabular-nums}
@media (max-width:900px){.bm1{overflow-x:auto}}   /* BENCH_DUEL_2026_10_16: on a phone the section scrolls, its tables whole */
.bmlog{display:none;white-space:pre-wrap;font-size:10.5px;line-height:1.4;background:var(--card2);border:1px solid var(--border);border-radius:6px;padding:8px;margin-top:8px;max-height:260px;overflow:auto;color:var(--cream)}
</style>"""

_BM1_JS = r"""
/* BENCH_DESK_2026_10_16: BM1's steps from the page. Each is a run of scripts/bench_mitra.py (a job of kind "bench");
   a paid one asks first and is capped. Its last lines are shown while it runs; its VERDICT and NEXT when it ends. */
var _BM_NL = String.fromCharCode(10);
var _BM_BOX = 'bm1';   // BENCH_DUEL_2026_10_16: the section whose step runs (bm1, bm3)
function _bmOut(t){ var o = document.getElementById(_BM_BOX + 'out'); if (o) o.textContent = t; }
function _bmButtons(on){
  var all = document.querySelectorAll('.bm1 button.tr-rest');
  for (var i = 0; i < all.length; i++) all[i].disabled = !on;
}
async function bm1Step(btn){
  var step = btn.getAttribute('data-step'), arm = btn.getAttribute('data-arm') || '';
  var usd = +(btn.getAttribute('data-usd') || 0), ask = btn.getAttribute('data-ask') || '';
  _BM_BOX = btn.getAttribute('data-box') || 'bm1';   // BENCH_DUEL_2026_10_16
  if (ask && !confirm(ask)) return;
  var body = {step: step};
  if (arm) body.arm = arm;
  if (usd) body.max_usd = usd;
  if (btn.getAttribute('data-units')) body.units = +btn.getAttribute('data-units');   // BENCH_DUEL_2026_10_16
  if (btn.getAttribute('data-nonotes')) body.no_notes = true;   // BENCH_GOLD_2026_10_16: BM3's check
  _bmButtons(false); _bmOut('starting...');
  try{
    var r = await fetch('/api/bench', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    var d = await r.json();
    if (!d.job){ _bmOut('Could not start: ' + (d.error || 'unknown')); _bmButtons(true); return; }
    _bmWatch(d.job);
  }catch(e){ _bmOut('Request failed: ' + e); _bmButtons(true); }
}
async function _bmWatch(id){
  try{
    var j = await (await fetch('/api/job/' + encodeURIComponent(id))).json();
    if (j.error){ _bmOut('The dashboard no longer knows this run (restarted?): its outcome is in the History.'); _bmButtons(true); return; }
    var lines = String(j.out || '').split(_BM_NL).filter(function(l){ return l.trim(); });
    var pre = document.getElementById(_BM_BOX + 'log');   // BENCH_DUEL_2026_10_16
    if (pre){ pre.style.display = 'block'; pre.textContent = lines.slice(-16).join(_BM_NL); pre.scrollTop = pre.scrollHeight; }
    if (j.state === 'done'){
      var v = '', n = '';
      (String(j.out || '') + _BM_NL + String(j.err || '')).split(_BM_NL).forEach(function(l){
        if (l.indexOf('VERDICT: ') === 0) v = l.slice(9);
        if (l.indexOf('NEXT: ') === 0) n = l.slice(6);
      });
      _bmOut((v || (j.ok ? 'done' : 'it did not finish: the History has its last lines')) + (n ? '   Next: ' + n : '')
             + '   (the page shows the new state in a moment)');
      setTimeout(function(){ location.reload(); }, 4000);
      return;
    }
    _bmOut((j.state === 'queued' ? 'waiting for its turn' : 'running') + '... ' + Math.round(Date.now() / 1000 - (+j.start || 0)) + ' s');
    setTimeout(function(){ _bmWatch(id); }, 2500);
  }catch(e){ setTimeout(function(){ _bmWatch(id); }, 5000); }
}
(function(){
  var r = document.getElementById('bm1running');
  if (r && r.getAttribute('data-job')){ _bmButtons(false); _bmWatch(r.getAttribute('data-job')); }
})();
(function(){   // BENCH_DUEL_2026_10_16: a BM3 run going on when the page opens
  var r = document.getElementById('bm3running');
  if (r && r.getAttribute('data-job')){ _BM_BOX = 'bm3'; _bmButtons(false); _bmWatch(r.getAttribute('data-job')); }
})();
(function(){   // BENCH_GOLD_2026_10_16: BM2's report being made when the page opens
  var r = document.getElementById('bm2running');
  if (r && r.getAttribute('data-job')){ _BM_BOX = 'bm2'; _bmButtons(false); _bmWatch(r.getAttribute('data-job')); }
})();
"""


# BENCH_DUEL_2026_10_16 -------------------------------------------------------------------------------------------
# BM3 (scripts/bench_duel.py), the blind side-by-side of BM1's English, on the Benchmarks page under BM1: what each
# judge has read, the price of the next part, the caps, the last report's pairs, and the steps as buttons (a job of
# kind "bench3", doc BM3); a paid one asks first and runs with --yes --max-usd (at most _BM1_MAX_USD a press), the
# published English among the translations (--with-reference). Its report is served here, on this computer only.
BM3_DIR = pathlib.Path(os.environ.get("SA_BENCH3_DIR") or (ROOT.parent / "benchmarks" / "bm3"))
_BM3_CACHE = {"at": 0.0, "res": None}
_BM3_STEP = 40          # the units a press reads (the pilot, then 40 more)


def _bm3_jobs() -> list:
    """BM3's jobs running or waiting (kind "bench3")."""
    with JOBS_LOCK:
        return [{"id": j.id, "mode": j.mode, "state": "running" if j.active else "queued",
                 "elapsed_s": round(time.time() - j.start, 1)} for j in JOBS.values() if j.kind == "bench3" and j.ok is None]


def _bm3_state(fresh: bool = False) -> dict:
    """BM3 as it stands (read only, bench_duel.state), with the next part's price; {"error"} when it cannot be read."""
    now_ = time.time()
    if not fresh and _BM3_CACHE["res"] is not None and now_ - _BM3_CACHE["at"] < 20:
        return dict(_BM3_CACHE["res"], running=_bm3_jobs())
    try:
        import bench_duel as bd
        res = bd.state(BM1_DIR, BM3_DIR, BM1_LEDGER, step=_BM3_STEP)
        res["next_plan"] = (res.get("plans") or {}).get("next") or {}
        if res.get("summary_mtime"):
            res["summary_at"] = time.strftime("%d %b, %H:%M", time.localtime(res["summary_mtime"]))
    except Exception as ex:   # the dashboard is never stopped by BM3
        res = {"error": "%s: %s" % (type(ex).__name__, str(ex)[:300])}
    _BM3_CACHE.update(at=now_, res=res)
    return dict(res, running=_bm3_jobs())


def _bm3_btn(label: str, step: str, usd: float = 0.0, units: int = 0, ask: str = "", nxt: bool = False) -> str:
    import html as _h
    return ('<button class="tr-rest rp%s" data-box="bm3" data-step="%s" data-usd="%s" data-units="%s" data-ask="%s" '
            'onclick="bm1Step(this)">%s</button>' % (" rpnext" if nxt else "", _h.escape(step, quote=True),
                                                     ("%.2f" % usd) if usd else "", str(units) if units else "",
                                                     _h.escape(ask, quote=True), _h.escape(label)))


_BM3_SHORT = {"gemini:gemini-2.5-pro": "gemini-2.5-pro", "anthropic:claude-opus-5-5": "Claude Opus 5.5"}


def _bm3_pair(d: dict, key: str = "share", ci: str = "ci") -> str:
    v, c = d.get(key), d.get(ci)
    if v is None:
        return "-"
    s = "%.2f" % float(v) + (" [%.2f, %.2f]" % (c[0], c[1]) if c else "")
    return ("<b>%s</b>" % s) if c and (c[0] > 0.5 or c[1] < 0.5) else s


def _bm3_html() -> str:
    """BM3's section of the Benchmarks page. Never raises."""
    import html as _h
    e = _h.escape
    try:
        s = _bm3_state(fresh=True)
    except Exception as ex:
        s = {"error": "%s: %s" % (type(ex).__name__, ex)}
    head = ('<div class="srcpage bm1 bm3" id="bm3"><h2 class="bmh">The blind side-by-side: BM3</h2>'
            '<p class="rpintro" style="margin:0 0 10px">BM1\'s three Englishes of each sentence, and the published '
            'English, side by side: who made each is not said, and the order is shuffled for each judge. Two judges, one '
            'of each family (gemini-2.5-pro and Claude Opus 5.5: scholar_duel.py\'s duel-v1, the Debroy register), give '
            'each translation fidelity, prose and notes and its errors, and rank them. A judge may favour its own '
            'family\'s English, so each is read apart, and where they agree is shown. The method: '
            'docs/BENCH_DUEL_2026-10-16.md.</p>')
    out_box = '<div class="rpout" id="bm3out"></div></div><pre class="bmlog" id="bm3log"></pre>'
    if s.get("error"):
        return head + '<p class="srcnone">BM3 could not be read: %s</p></div>' % e(s["error"])
    if not s.get("ready"):
        return head + '<p class="srcnone">BM3 waits for BM1: %s.</p></div>' % e(s.get("why") or "not ready")
    h = [head]
    run = s.get("running") or []
    if run:
        h.append('<p class="bmrun" id="bm3running" data-job="%s">Running: %s (%s, %d min). Its last lines are below; the '
                 'page shows the outcome when it ends.</p>' % (e(run[0]["id"], quote=True), e(run[0]["mode"] or "duel"),
                                                              e(run[0]["state"]), int(run[0]["elapsed_s"] // 60)))
    cp = s.get("caps") or {}
    total = int(s.get("units_total") or 0)
    rd = s.get("read") or {}
    sp = s.get("spend") or {}
    pr = s.get("prices") or {}
    h.append('<p class="bmcaps">Read so far: %s, of %d units; spent %s (Claude %s, Google %s). The Claude credit: '
             '<b>%s</b> left; the spend cap (Google): <b>%s</b> left of %s%s.</p>' % (
                 e(", ".join("%s %d" % (_BM3_SHORT.get(j, j), rd.get(j, 0)) for j in s.get("judges") or [])), total,
                 _bm1_usd((sp.get("claude") or 0) + (sp.get("google") or 0)), _bm1_usd(sp.get("claude")),
                 _bm1_usd(sp.get("google")), _bm1_usd(cp.get("credit_left")), _bm1_usd(cp.get("cap_left")),
                 _bm1_usd(cp.get("cap")), ", paused" if cp.get("paused") else ""))
    h.append('<p class="bmsmall">A reading costs about %s.</p>' % e("; ".join(
        "%s %s (%s)" % (_BM3_SHORT.get(j, j), _bm1_usd(v.get("each")), v.get("how") or "") for j, v in pr.items())))
    np_ = s.get("next_plan") or {}
    bar = ""
    if np_.get("calls"):
        first = not any(rd.values())
        what = ("the pilot: the first %d units" % np_["units"]) if first else ("the units up to %d" % np_["units"])
        g_left = float(cp.get("cap_left") or 0)
        fits = np_["max_usd"] <= _BM1_MAX_USD and np_["google"] <= g_left
        h.append('<p class="bmnextline"><b>Next:</b> %s, %d readings, about %s (Claude %s, Google %s).%s</p>' % (
            e(what), np_["calls"], _bm1_usd(np_["usd"]), _bm1_usd(np_["claude"]), _bm1_usd(np_["google"]),
            "" if fits else (" The spend cap has %s left: fewer units by hand (python scripts\\bench_duel.py --units N "
                             "--with-reference), or the cap raised (python scripts\\set_budget.py)." % _bm1_usd(g_left))))
        if not run and fits:
            bar += _bm3_btn("Read %s: about %s, at most %s" % (what, _bm1_usd(np_["usd"]), _bm1_usd(np_["max_usd"])),
                            "duel", np_["max_usd"], np_["units"],
                            "Let the two judges read %s (%d readings), the published English among the translations "
                            "(sent to both judges: a private evaluation). It spends at most %s (Claude about %s, Google "
                            "about %s) and stops before spending more. Go?" % (what, np_["calls"], _bm1_usd(np_["max_usd"]),
                                                                              _bm1_usd(np_["claude"]),
                                                                              _bm1_usd(np_["google"])), nxt=True)
    elif total:
        h.append('<p class="bmnextline"><b>Done:</b> both judges have read all %d units. Next: BM2, a person\'s blind '
                 'reading of the same units.</p>' % total)
    if not run:
        bar += _bm3_btn("Make the report again (free)", "duel_report", nxt=bool(s.get("stale")))
        bar += _bm3_btn("Settle the ledger (free)", "duel_settle")
    bar += ('<a class="rplink" href="/benchmarks/bm3/report" target="_blank">The full report (private: the dataset\'s '
            'text)</a>')
    h.append('<div class="repairbar">' + bar + out_box)
    sc = ((s.get("summary") or {}).get("scopes") or {})
    rows = ""
    for k in ("all", "core"):
        v = sc.get(k) or {}
        if not v.get("units"):
            continue
        for j, jn in (v.get("by_judge") or {}).items():
            if not jn.get("units"):
                continue
            ps = jn.get("pairs") or {}
            mm = jn.get("means") or {}
            rows += ('<tr><td>%s</td><td>%s</td><td class="n">%d</td>%s<td class="bmsmall">%s</td></tr>' % (
                e(v.get("name") or k), e(_BM3_SHORT.get(j, j)), jn["units"],
                "".join('<td class="n">%s</td>' % _bm3_pair(ps.get(p) or {}) for p in
                        ("scholar>flash", "scholar>sonnet1", "sonnet1>flash", "scholar>reference")),
                e("; ".join("%s %s, %s major/10" % (a, m.get("fidelity", "-"), m.get("major_per_10", "-"))
                            for a, m in mm.items()))))
        b = v.get("both") or {}
        if b.get("units"):
            ps = b.get("pairs") or {}
            rows += ('<tr><td>%s</td><td>both, where they agree</td><td class="n">%d</td>%s<td class="bmsmall">%s</td>'
                     '</tr>' % (e(v.get("name") or k), b["units"],
                                "".join('<td class="n">%s</td>' % _bm3_pair(ps.get(p) or {}, "consensus", "consensus_ci")
                                        for p in ("scholar>flash", "scholar>sonnet1", "sonnet1>flash",
                                                  "scholar>reference")),
                                e("; ".join("%s: alike %.0f%%%s" % (p, 100 * d.get("agree", 0), (
                                    ", split by family %d" % d["split_own_family"]) if "split_own_family" in d else "")
                                    for p, d in ps.items() if not p.endswith("reference")))))
    if rows:
        h.append('<h3 class="bmh3">The last report (%s)%s</h3>' % (e(s.get("summary_at") or ""), (
            ' <span class="bmwarn">a reading has been made since: make it again</span>') if s.get("stale") else ""))
        h.append('<table class="srct bmres"><thead><tr><th>Scope</th><th>Judge</th><th>Units</th><th>scholar above '
                 'flash</th><th>scholar above sonnet1</th><th>sonnet1 above flash</th><th>scholar above the published'
                 '</th><th>Fidelity; major errors per 10 verses</th></tr></thead><tbody>%s</tbody></table>' % rows)
        h.append('<p class="bmsmall">How to read it: a share above 0.50 means the first is ranked above the second '
                 '(a tie counts a half), weighted by verses; in bold when its 95% interval leaves out 0.50. gemini-2.5-pro '
                 'may favour the flash arm (its family), Claude Opus the Sonnet arms: "scholar above sonnet1" is the '
                 'cleanest reading by gemini-2.5-pro (neither is its family), and a pair the two judges order alike is '
                 'the firmest.</p>')
    h.append(_bm3_check_html(s))   # BENCH_GOLD_2026_10_16: the check, the notes withheld
    h.append("</div>")
    return "".join(h)


def _bm3_post(data: dict, step: str):
    """BENCH_DUEL_2026_10_16: one step of scripts/bench_duel.py as a job of kind "bench3" (doc BM3)."""
    argv, mode = [script("bench_duel.py")], step
    if step == "duel":
        try:
            usd = float(data.get("max_usd"))
            units = int(data.get("units"))
        except (TypeError, ValueError):
            return jsonify({"error": "max_usd (a number) and units (a whole number) are needed"}), 400
        if not 0 < usd <= _BM1_MAX_USD:
            return jsonify({"error": "$%.2f is outside what one press may spend (up to $%.2f); run it by hand: python "
                                     "scripts\\bench_duel.py --units %d --with-reference --yes --max-usd %.2f"
                                     % (usd, _BM1_MAX_USD, units, usd)}), 400
        if not 0 < units <= 2000:
            return jsonify({"error": "units must be between 1 and 2000"}), 400
        argv += ["--units", str(units), "--with-reference", "--yes", "--max-usd", "%.2f" % usd]
        mode = "duel %d" % units
        if data.get("no_notes"):   # BENCH_GOLD_2026_10_16: BM3's check, the scholarly arm's notes withheld
            argv.append("--no-notes")
            mode += " no notes"
    else:
        argv.append("--report" if step == "duel_report" else "--settle")
        if step == "duel_report" and data.get("no_notes"):   # BENCH_GOLD_2026_10_16: the check's report
            argv.append("--no-notes")
            mode = "duel_report no notes"
    _BM3_CACHE.update(res=None)
    return jsonify({"job": launch("bench3", "BM3", py(*argv), mode=mode), "kind": "bench3", "step": step})


@app.get("/benchmarks/bm3/report")
def bm3_report():
    """BENCH_DUEL_2026_10_16: BM3's report (private: the dataset's text), from its folder, on this computer."""
    if not (BM3_DIR / "BM3_report.html").exists():
        return Response("BM3 has no report yet: press Make the report again on the Benchmarks page.", status=404,
                        mimetype="text/plain")
    r = send_from_directory(str(BM3_DIR), "BM3_report.html")
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


# BENCH_GOLD_2026_10_16 -------------------------------------------------------------------------------------------
# BM2 (scripts/bench_gold.py), a person's blind reading of BM3's units: on the Benchmarks page under BM3, what each
# reader has read and the last report (each judge against the person); the reading itself at /benchmarks/bm2 (the
# Sanskrit, the four translations as Translation 1 to 4, a pick and marks; then who made each and what each judge
# chose). Free: nothing is called. The picks go to BM2's folder (person.jsonl), outside every repository.
BM2_DIR = pathlib.Path(os.environ.get("SA_BENCH2_DIR") or (ROOT.parent / "benchmarks" / "bm2"))
_BM2_CACHE = {"at": 0.0, "res": None}


def _bm2_jobs() -> list:
    with JOBS_LOCK:
        return [{"id": j.id, "mode": j.mode, "state": "running" if j.active else "queued",
                 "elapsed_s": round(time.time() - j.start, 1)} for j in JOBS.values() if j.kind == "bench2" and j.ok is None]


def _bm2_state(fresh: bool = False) -> dict:
    now_ = time.time()
    if not fresh and _BM2_CACHE["res"] is not None and now_ - _BM2_CACHE["at"] < 20:
        return dict(_BM2_CACHE["res"], running=_bm2_jobs())
    try:
        import bench_gold as bg
        res = bg.state(BM1_DIR, BM2_DIR, BM3_DIR)
        if res.get("summary_mtime"):
            res["summary_at"] = time.strftime("%d %b, %H:%M", time.localtime(res["summary_mtime"]))
    except Exception as ex:   # the dashboard is never stopped by BM2
        res = {"error": "%s: %s" % (type(ex).__name__, str(ex)[:300])}
    _BM2_CACHE.update(at=now_, res=res)
    return dict(res, running=_bm2_jobs())


def _bm2_html() -> str:
    """BM2's section of the Benchmarks page. Never raises."""
    import html as _h
    e = _h.escape
    try:
        s = _bm2_state(fresh=True)
    except Exception as ex:
        s = {"error": "%s: %s" % (type(ex).__name__, ex)}
    head = ('<div class="srcpage bm1 bm2" id="bm2"><h2 class="bmh">Your blind reading: BM2</h2>'
            '<p class="rpintro" style="margin:0 0 10px">The same units as BM3, in its order (the units both judges have '
            'read come first): the Sanskrit, and four translations as Translation 1 to 4 in an order of their own. Pick '
            'the best, mark any that is wrong in meaning; then the page says who made each and what each judge chose. '
            'Your picks are the gold the judges are measured against. Free: nothing is called. The method: '
            'docs/BENCH_GOLD_2026-10-16.md.</p>')
    out_box = '<div class="rpout" id="bm2out"></div></div><pre class="bmlog" id="bm2log"></pre>'
    if s.get("error"):
        return head + '<p class="srcnone">BM2 could not be read: %s</p></div>' % e(s["error"])
    if not s.get("ready"):
        return head + '<p class="srcnone">BM2 waits for BM1: %s.</p></div>' % e(s.get("why") or "not ready")
    h = [head]
    run = s.get("running") or []
    if run:
        h.append('<p class="bmrun" id="bm2running" data-job="%s">Running: the report (%s).</p>' % (
            e(run[0]["id"], quote=True), e(run[0]["state"])))
    rd = s.get("read") or {}
    h.append('<p class="bmcaps">%d units; both judges have read %d. Read so far: %s.</p>' % (
        int(s.get("units_total") or 0), int(s.get("judged_both") or 0),
        e(", ".join("%s %d" % kv for kv in sorted(rd.items())) or "nobody yet")))
    bar = ('<a class="tr-rest rp rpnext" style="text-decoration:none;display:inline-block" href="/benchmarks/bm2" '
           'target="_blank">Read blind &rarr;</a>')
    if not run:
        bar += ('<button class="tr-rest rp%s" data-box="bm2" data-step="gold_report" data-usd="" data-units="" '
                'data-ask="" onclick="bm1Step(this)">Make the report (free)</button>' % (" rpnext" if s.get("stale") else ""))
    bar += ('<a class="rplink" href="/benchmarks/bm2/report" target="_blank">The full report (private: the dataset\'s '
            'text and your notes)</a>')
    h.append('<div class="repairbar">' + bar + out_box)
    sc = ((s.get("summary") or {}).get("scopes") or {})
    rows = ""
    for k in ("all", "core"):
        v = sc.get(k) or {}
        for p, pn in (v.get("by_person") or {}).items():
            if not pn.get("units"):
                continue
            rows += '<tr><td>%s</td><td>%s</td><td class="n">%d</td><td class="bmsmall">%s</td><td class="bmsmall">%s</td></tr>' % (
                e(v.get("name") or k), e(p), pn["units"],
                e("; ".join("%s %.0f%%" % (a, 100 * x) for a, x in (pn.get("best") or {}).items())),
                e("; ".join("%s: same best %.2f with the notes shown%s (chance %.2f); caught %d of %d you marked wrong" % (
                    _BM3_SHORT.get(j, j), d["same_best"],
                    (", %.2f with them withheld, as you read (%d units)" % (
                        (pn.get("judges_as_read") or {})[j]["same_best"], (pn.get("judges_as_read") or {})[j]["units"]))
                    if j in (pn.get("judges_as_read") or {}) else "",   # BENCH_GOLD_FAIR_2026_10_17
                    d["chance"], d["judge_caught"], d["wrong_marked"])
                    for j, d in (pn.get("judges") or {}).items())))
    if rows:
        h.append('<h3 class="bmh3">The last report (%s)%s</h3>' % (e(s.get("summary_at") or ""), (
            ' <span class="bmwarn">a pick has been made since: make it again</span>') if s.get("stale") else ""))
        h.append('<table class="srct bmres"><thead><tr><th>Scope</th><th>Reader</th><th>Units</th><th>Your best</th>'
                 '<th>Each judge against you</th></tr></thead><tbody>%s</tbody></table>' % rows)
    h.append("</div>")
    return "".join(h)


def _bm2_post(data: dict, step: str):
    """BENCH_GOLD_2026_10_16: BM2's report as a job of kind "bench2" (doc BM2)."""
    _BM2_CACHE.update(res=None)
    return jsonify({"job": launch("bench2", "BM2", py(script("bench_gold.py"), "--report"), mode="report"),
                    "kind": "bench2", "step": step})


@app.get("/api/bm2/next")
def api_bm2_next():
    """BENCH_GOLD_2026_10_16: the next unit this reader has not read (no names, no notes), with the progress."""
    import bench_gold as bg
    by = (request.args.get("by") or "").strip()
    if not bg.BY_OK.match(by):
        return jsonify({"error": "say who is reading (letters, up to 40)"}), 400
    try:
        return jsonify(bg.next_for(BM1_DIR, BM2_DIR, by))
    except Exception as ex:
        return jsonify({"error": "%s: %s" % (type(ex).__name__, str(ex)[:300])}), 500


@app.post("/api/bm2/pick")
def api_bm2_pick():
    """BENCH_GOLD_2026_10_16: a reader's pick, stored; then who made each and what each judge chose."""
    import bench_gold as bg
    d = request.get_json(silent=True) or {}
    rev, why = bg.record(BM1_DIR, BM2_DIR, BM3_DIR, d.get("by"), str(d.get("key") or ""), str(d.get("unit") or ""),
                         str(d.get("token") or ""), d.get("best"), d.get("majors") or [], d.get("note") or "")
    if why:
        return jsonify({"error": why}), 400
    _BM2_CACHE.update(res=None)
    return jsonify({"ok": True, "reveal": rev})


@app.get("/benchmarks/bm2/report")
def bm2_report():
    """BENCH_GOLD_2026_10_16: BM2's report (private: the dataset's text and the reader's notes), on this computer."""
    if not (BM2_DIR / "BM2_report.html").exists():
        return Response("BM2 has no report yet: press Make the report on the Benchmarks page.", status=404,
                        mimetype="text/plain")
    r = send_from_directory(str(BM2_DIR), "BM2_report.html")
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


_BM2_PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>BM2: your blind reading</title>
<style>/* BENCH_GOLD_2026_10_16 */
:root{--bg:#0f0d0a;--card:#1a1712;--card2:#221e17;--border:#3a3326;--gold:#c9952a;--cream:#eee4cf;--muted:#9a8f7a;--red:#e8a3a3;--green:#9fd8b5}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--cream);font:15px/1.55 Georgia,'Noto Serif',serif}
header{display:flex;gap:14px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border);flex-wrap:wrap}
header a{color:var(--gold);text-decoration:none;font-size:13px}
header h1{font-size:16px;margin:0;color:var(--gold);font-weight:600}
main{max-width:860px;margin:0 auto;padding:16px}
.who{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px;font-size:13px;color:var(--muted)}
input[type=text],textarea{background:var(--card2);color:var(--cream);border:1px solid var(--border);border-radius:6px;padding:6px 8px;font:inherit}
textarea{width:100%;min-height:56px;font-size:13px}
button{background:var(--card2);color:var(--cream);border:1px solid var(--gold);border-radius:6px;padding:7px 14px;font:inherit;font-size:13px;cursor:pointer}
button:disabled{opacity:.5;cursor:default}
.prog{font-size:12px;color:var(--muted);margin:4px 0 12px}
.sa{font-family:'Noto Serif Devanagari','Noto Sans Devanagari',serif;font-size:20px;line-height:1.7;margin:6px 0}
.ia{font-style:italic;color:var(--muted);font-size:14px;margin-bottom:8px}
details{margin:6px 0;font-size:13px;color:var(--muted)}
details .sa{font-size:16px;color:var(--muted)}
.tr{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:10px 12px;margin:10px 0}
.tr.picked{border-color:var(--gold)}
.tr h3{margin:0 0 6px;font-size:13px;color:var(--gold);font-weight:600;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.tr h3 label{font-weight:400;color:var(--cream);cursor:pointer}
.tr p{margin:0;white-space:pre-wrap}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0}
.msg{font-size:13px;color:var(--red);margin:8px 0}
.rev{background:var(--card2);border:1px solid var(--border);border-radius:8px;padding:10px 12px;margin:12px 0;font-size:14px}
.rev b{color:var(--gold)}
.small{font-size:12px;color:var(--muted)}
.warn{font-size:12px;color:var(--muted);border-left:3px solid var(--gold);padding-left:8px;margin:0 0 12px}
</style></head><body>
<header><a href="/benchmarks">&larr; Benchmarks</a><h1>BM2: your blind reading</h1></header>
<main>
<p class="warn">Private evaluation: the Mitrasamgraha test set's Sanskrit and published English, on this computer only.
Who made each translation is not said until you have picked; the scholarly arm's notes are kept back too. Keys: 1 to 4
pick the best, E says they are equal, Enter saves.</p>
<div class="who">Reading as <input type="text" id="by" maxlength="40" placeholder="your name" autocomplete="off">
<button onclick="bm2Load()">Start</button></div>
<div id="bm2"></div>
</main>
<script>
var _B2 = {u: null, saved: false};
function _el(t, cls, txt){ var x = document.createElement(t); if (cls) x.className = cls; if (txt != null) x.textContent = txt; return x; }
function _by(){ return (document.getElementById('by').value || '').trim(); }
(function(){ try { var b = localStorage.getItem('bm2by'); if (b){ document.getElementById('by').value = b; bm2Load(); } } catch(e){} })();
async function bm2Load(){
  var b = _by(), box = document.getElementById('bm2');
  if (!b){ box.textContent = 'Say who is reading first.'; return; }
  try { localStorage.setItem('bm2by', b); } catch(e){}
  box.textContent = 'Loading...';
  try{
    var r = await fetch('/api/bm2/next?by=' + encodeURIComponent(b));
    var d = await r.json();
    if (d.error){ box.textContent = d.error; return; }
    _render(d);
  }catch(e){ box.textContent = 'The dashboard did not answer: ' + e; }
}
function _sa(list, parent){
  list.forEach(function(v){ parent.appendChild(_el('div', 'sa', v.dev)); parent.appendChild(_el('div', 'ia', v.iast)); });
}
function _render(d){
  var box = document.getElementById('bm2'); box.textContent = '';
  box.appendChild(_el('div', 'prog', 'You have read ' + d.read + ' of ' + d.total + ' units.'));
  if (d.done){ box.appendChild(_el('p', null, 'You have read them all. Make the report on the Benchmarks page.')); return; }
  var u = d.unit; _B2.u = u; _B2.saved = false;
  box.appendChild(_el('h2', null, u.title + ', ' + u.unit + (u.n > 1 ? ' (one sentence over ' + u.n + ' verses)' : '')));
  if (u.before && u.before.length){ var b = _el('details'); b.appendChild(_el('summary', null, 'The verses before')); _sa(u.before, b); box.appendChild(b); }
  var v = _el('div'); _sa(u.verses, v); box.appendChild(v);
  if (u.after && u.after.length){ var a = _el('details'); a.appendChild(_el('summary', null, 'The verses after')); _sa(u.after, a); box.appendChild(a); }
  u.translations.forEach(function(t){
    var c = _el('div', 'tr'); c.id = 'tr' + t.n;
    var h = _el('h3', null, 'Translation ' + t.n);
    var l1 = _el('label'); var r1 = _el('input'); r1.type = 'radio'; r1.name = 'best'; r1.value = String(t.n);
    r1.onchange = _mark; l1.appendChild(r1); l1.appendChild(document.createTextNode(' the best'));
    var l2 = _el('label'); var c2 = _el('input'); c2.type = 'checkbox'; c2.name = 'wrong'; c2.value = String(t.n);
    l2.appendChild(c2); l2.appendChild(document.createTextNode(' wrong in meaning'));
    h.appendChild(l1); h.appendChild(l2); c.appendChild(h); c.appendChild(_el('p', null, t.text)); box.appendChild(c);
  });
  var row = _el('div', 'row');
  var le = _el('label'); var re = _el('input'); re.type = 'radio'; re.name = 'best'; re.value = 'equal'; re.onchange = _mark;
  le.appendChild(re); le.appendChild(document.createTextNode(' they are equally good')); row.appendChild(le); box.appendChild(row);
  var n = _el('textarea'); n.id = 'note'; n.maxLength = 1000; n.placeholder = 'a note (optional): what is wrong, what is right'; box.appendChild(n);
  var r2 = _el('div', 'row'); var s = _el('button', null, 'Save and show who made each'); s.id = 'save'; s.onclick = bm2Save; r2.appendChild(s); box.appendChild(r2);
  box.appendChild(_el('div', 'msg')).id = 'msg';
  window.scrollTo(0, 0);
}
function _mark(){
  var all = document.querySelectorAll('.tr'); for (var i = 0; i < all.length; i++) all[i].classList.remove('picked');
  var p = document.querySelector('input[name=best]:checked'); if (p && p.value !== 'equal'){ var c = document.getElementById('tr' + p.value); if (c) c.classList.add('picked'); }
}
async function bm2Save(){
  var p = document.querySelector('input[name=best]:checked'), m = document.getElementById('msg');
  if (!p){ m.textContent = 'Pick the best, or say they are equal.'; return; }
  var wr = Array.prototype.map.call(document.querySelectorAll('input[name=wrong]:checked'), function(x){ return +x.value; });
  var body = {by: _by(), key: _B2.u.key, unit: _B2.u.unit, token: _B2.u.token, best: p.value === 'equal' ? 'equal' : +p.value,
              majors: wr, note: document.getElementById('note').value};
  document.getElementById('save').disabled = true;
  try{
    var r = await fetch('/api/bm2/pick', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    var d = await r.json();
    if (d.error){ m.textContent = d.error; document.getElementById('save').disabled = false; return; }
    _B2.saved = true; _reveal(d.reveal);
  }catch(e){ m.textContent = 'The dashboard did not answer: ' + e; document.getElementById('save').disabled = false; }
}
function _reveal(v){
  Array.prototype.forEach.call(document.querySelectorAll('#bm2 input, #bm2 textarea'), function(x){ x.disabled = true; });
  var box = _el('div', 'rev');
  box.appendChild(_el('div', null, 'Saved. Who made each:'));
  v.who.forEach(function(w){ var d = _el('div'); d.appendChild(_el('b', null, w.n + ': ')); d.appendChild(document.createTextNode(w.name)); box.appendChild(d); });
  if (v.scholar_notes && v.scholar_notes.length){
    box.appendChild(_el('div', 'small', 'The notes of Translation ' + v.scholar_n + ' (the scholarly pipeline):'));
    v.scholar_notes.forEach(function(x){ box.appendChild(_el('div', 'small', (x.anchor ? x.anchor + ': ' : '') + x.note)); });
  }
  var js = Object.keys(v.judges || {});
  if (js.length){
    js.forEach(function(j){ var x = v.judges[j]; box.appendChild(_el('div', 'small', j + ' chose ' + (x.best === 'equal' ? 'none (equal)' : 'Translation ' + x.best_n) + (x.majors && x.majors.length ? '; a major error in ' + x.majors.join(', ') : ''))); });
  } else { box.appendChild(_el('div', 'small', 'The judges of BM3 have not read this unit yet.')); }
  var nb = _el('button', null, 'Next unit'); nb.onclick = bm2Load; var r = _el('div', 'row'); r.appendChild(nb); box.appendChild(r);
  document.getElementById('bm2').appendChild(box); nb.focus();
}
document.addEventListener('keydown', function(ev){
  if (!_B2.u || _B2.saved) { if (_B2.saved && ev.key === 'Enter' && ev.target.tagName !== 'TEXTAREA'){ ev.preventDefault(); bm2Load(); } return; }
  var t = ev.target.tagName; if (t === 'TEXTAREA' || t === 'INPUT' && ev.target.type === 'text') return;
  if (/^[1-9]$/.test(ev.key)){ var x = document.querySelector('input[name=best][value="' + ev.key + '"]'); if (x){ x.checked = true; _mark(); } }
  else if (ev.key === 'e' || ev.key === 'E'){ var q = document.querySelector('input[name=best][value=equal]'); if (q){ q.checked = true; _mark(); } }
  else if (ev.key === 'Enter'){ ev.preventDefault(); bm2Save(); }
});
</script></body></html>"""


@app.get("/benchmarks/bm2")
def bm2_page():
    """BENCH_GOLD_2026_10_16: the blind reading (its units come from /api/bm2/next)."""
    r = Response(_BM2_PAGE, mimetype="text/html")
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


def _bm3_check_state() -> dict:
    """BENCH_GOLD_2026_10_16: BM3's check (BENCH_DUEL_NOTES_2026_10_16): the pilot's units again, the scholarly arm's
    notes withheld. What each judge has read of it, and its last report. Read only; {} when it cannot be read."""
    try:
        import bench_duel as bd
        sample, items = bd.load(BM1_DIR)
        if not sample:
            return {}
        ix = bd.index_of(bd.readings(BM3_DIR))
        judges = list(bd.SD.JUDGES)
        done, todo, n = {j: 0 for j in judges}, {j: 0 for j in judges}, 0
        for ti, ui in bd.order_of(items)[:_BM3_STEP]:
            it = items[ti]
            m = it["units"][ui]
            t = bd.texts_of(it, m, True)
            if t is None:
                continue
            n += 1
            sh = json.dumps(bd.shas({a: {"text": v["text"], "notes": []} for a, v in t.items()}), sort_keys=True)
            for j in judges:
                if (it["f"]["key"], bd.bm.unit_name(m), j, sh) in ix:
                    done[j] += 1
                else:
                    todo[j] += 1
        res = {"units": n, "done": done, "todo": todo}
        p = BM3_DIR / "BM3_nonotes_summary.json"
        if p.exists():
            res["summary"] = json.loads(p.read_text(encoding="utf-8"))
            res["summary_at"] = time.strftime("%d %b, %H:%M", time.localtime(p.stat().st_mtime))
        return res
    except Exception as ex:
        return {"error": "%s: %s" % (type(ex).__name__, str(ex)[:200])}


def _bm3_check_html(s: dict) -> str:
    """BENCH_GOLD_2026_10_16: the check's lines in BM3's section, once the pilot is read. Never raises."""
    import html as _h
    e = _h.escape
    try:
        rd = s.get("read") or {}
        if not rd or min(rd.values()) < _BM3_STEP:
            return ""
        c = _bm3_check_state()
        if not c or c.get("error"):
            return ('<p class="bmsmall">The check (the notes withheld) could not be read: %s</p>' % e(c.get("error") or "")
                    if c else "")
        pr = s.get("prices") or {}
        cp = s.get("caps") or {}
        each = lambda j: float((pr.get(j) or {}).get("each") or 0.05)
        cl = sum(n * each(j) for j, n in c["todo"].items() if j.startswith("anthropic:"))
        gg = sum(n * each(j) for j, n in c["todo"].items() if not j.startswith("anthropic:"))
        mx = max(0.25, round((cl + gg) * 1.3 + 0.05, 2))
        h = ['<h3 class="bmh3">The check: the scholarly arm\'s notes withheld</h3><p class="bmsmall">Only the scholarly '
             'arm has notes, so its notes name it, and a judge may rank an annotated translation higher for them. The '
             'check reads the pilot\'s %d units again without them. Read: %s.</p>' % (
                 c["units"], e(", ".join("%s %d of %d" % (_BM3_SHORT.get(j, j), d, c["units"]) for j, d in c["done"].items())))]
        bar = ""
        if any(c["todo"].values()) and not (s.get("running") or []):
            if mx <= _BM1_MAX_USD and gg <= float(cp.get("cap_left") or 0):
                bar += ('<button class="tr-rest rp rpnext" data-box="bm3" data-step="duel" data-units="%d" data-nonotes="1" '
                        'data-usd="%.2f" data-ask="%s" onclick="bm1Step(this)">%s</button>' % (
                            _BM3_STEP, mx, e("Let the two judges read the pilot's %d units again with the scholarly arm's "
                                             "notes withheld (%d readings). It spends at most %s (Claude about %s, Google "
                                             "about %s) and stops before spending more. Go?" % (
                                                 c["units"], sum(c["todo"].values()), _bm1_usd(mx), _bm1_usd(cl),
                                                 _bm1_usd(gg)), quote=True),
                            e("Run the check: about %s, at most %s" % (_bm1_usd(cl + gg), _bm1_usd(mx)))))
            else:
                h.append('<p class="bmsmall">The check needs about %s (Google %s): the spend cap has %s left.</p>' % (
                    _bm1_usd(cl + gg), _bm1_usd(gg), _bm1_usd(cp.get("cap_left"))))
        if not (s.get("running") or []) and any(c["done"].values()):
            bar += ('<button class="tr-rest rp" data-box="bm3" data-step="duel_report" data-nonotes="1" data-usd="" '
                    'data-units="" data-ask="" onclick="bm1Step(this)">Make the check\'s report (free)</button>')
        if bar:
            h.append('<div class="repairbar" style="margin-top:6px">' + bar + '</div>')
        sm = (c.get("summary") or {}).get("scopes", {}).get("all") or {}
        with_ = ((s.get("summary") or {}).get("scopes") or {}).get("all") or {}
        rows = ""
        for j, jn in (sm.get("by_judge") or {}).items():
            w = ((with_.get("by_judge") or {}).get(j) or {}).get("pairs") or {}
            rows += '<tr><td>%s</td><td class="n">%d</td>%s</tr>' % (e(_BM3_SHORT.get(j, j)), jn.get("units", 0), "".join(
                '<td class="n">%s <span class="bmsmall">(with the notes %s)</span></td>' % (
                    _bm3_pair((jn.get("pairs") or {}).get(p) or {}), ("%.2f" % w[p]["share"]) if p in w else "-")
                for p in ("scholar>flash", "scholar>sonnet1", "sonnet1>flash")))
        if rows:
            h.append('<table class="srct bmres"><thead><tr><th>Judge (%s)</th><th>Units</th><th>scholar above flash</th>'
                     '<th>scholar above sonnet1</th><th>sonnet1 above flash</th></tr></thead><tbody>%s</tbody></table>' % (
                         e(c.get("summary_at") or ""), rows))
        return "".join(h)
    except Exception as ex:
        return '<p class="bmsmall">The check could not be shown: %s</p>' % e(str(ex)[:200])


# TRANSLATION_DESK_2026_10_17 -------------------------------------------------------------------------------------
# The translation desk (scripts/translation_desk.py holds its rules): /desk, every text by its stage (the scholarly
# edition, ready to translate, translated, done, the reading first), from the path chart, the register and the
# scholarly English; /desk/<doc>, a text's whole state and its steps, the scholarly English among them (plan it free,
# then run it, capped; report; triage); the guard on the working translation (_desk_guard) a text whose path says the
# reading comes first. Read only, but for the jobs its buttons start.
DESK_DB = str(ROOT / "data" / "context.db")   # the register beside it: data/source_verdicts.jsonl
_DESK_CACHE = {"at": 0.0, "res": None}


def _desk_titles() -> dict:
    try:
        return dict((json.loads((ROOT / "configs" / "doc_titles.json").read_text(encoding="utf-8")) or {}).get("titles")
                    or {})
    except (OSError, ValueError, AttributeError):
        return {}


def _desk_counts(con) -> dict:
    """{doc: {"mula", "en"}}: the verse passages of each text and those with working English."""
    tt = ("COALESCE(p.text_type, 'mula')" if "text_type" in {r_[1] for r_ in con.execute("PRAGMA table_info(passages)")}
          else "'mula'")
    out = {}
    for doc, n, en in con.execute("SELECT d.code, COUNT(*), SUM(CASE WHEN TRIM(COALESCE(p.translation, '')) <> '' THEN 1 "
                                  "ELSE 0 END) FROM passages p JOIN docs d ON d.id = p.doc_id WHERE %s = 'mula' "
                                  "GROUP BY d.code" % tt):
        out[doc] = {"mula": int(n or 0), "en": int(en or 0)}
    return out


def _desk_state(fresh: bool = False) -> dict:
    """{"chart_at", "age", "rows": [...], "caps", "running"}: every text with its stage. Cached 30 s; never raises."""
    now_ = time.time()
    if not fresh and _DESK_CACHE["res"] is not None and now_ - _DESK_CACHE["at"] < 30:
        return _DESK_CACHE["res"]
    import translation_desk as td
    res = {"rows": [], "chart_at": "", "age": None, "caps": {}, "error": None}
    try:
        chart = td.load_path(PATH_FILE)
        res["chart_at"], res["age"] = chart["at"], td.chart_age_days(chart["at"])
        reg = _source_verdicts(pathlib.Path(DESK_DB).parent)
        cover, counts = {}, {}
        dbp = pathlib.Path(DESK_DB)
        if dbp.exists():
            con = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                cover = _scholar_cover(con)
                counts = _desk_counts(con)
                try:
                    import claude_engine as _ce
                    _credit_env_fresh()   # DESK_FRESH_2026_11_11
                    c = _ce.credit(con)
                    res["caps"]["credit_left"] = max(0.0, float(c["left"]))
                    res["caps"]["credit_expires"] = c.get("expires")
                except Exception:
                    pass
                try:
                    b = con.execute("SELECT budget_usd, spent_usd, paused FROM budget_state WHERE id = 1").fetchone()
                    if b:
                        res["caps"]["cap_left"] = max(0.0, float(b[0] or 0) - float(b[1] or 0))
                        res["caps"]["paused"] = bool(b[2])
                except sqlite3.Error:
                    pass
            finally:
                con.close()
        titles = _desk_titles()
        docs = set(chart["texts"]) | set(cover) | set(counts)
        for doc in sorted(docs):
            if doc.endswith("-RETIRED"):
                continue
            prow = chart["texts"].get(doc)
            cv = cover.get(doc) or {}
            rg = reg.get(doc) or {}
            n = counts.get(doc) or {}
            st = td.stage_of(prow, cv, rg)
            res["rows"].append({
                "doc": doc, "title": titles.get(doc) or doc, "stage": st, "path": (prow or {}).get("path"),
                "why": (prow or {}).get("why") or "", "next_path": list((prow or {}).get("next") or []),
                "cost": float((prow or {}).get("cost") or 0.0), "held": rg.get("status"), "held_reason": rg.get("reason"),
                "mula": int(n.get("mula") or 0), "en": int(n.get("en") or 0),
                "scholar": {k: cv.get(k, 0) for k in ("verses", "passed", "flagged", "source_doubt", "accepted",
                                                      "rejected", "stale")},
                "engines": dict(cv.get("engines") or {}), "spent": float(cv.get("spent") or 0.0),
                "next": td.next_step(st, prow, cv, int(n.get("mula") or 0)),
                "at": td.row_at(prow, chart["at"]),   # DESK_FRESH_2026_11_11: the row's own chart time
                "guard": td.guard(prow, rg, td.row_at(prow, chart["at"]))})
    except Exception as ex:   # the dashboard is never stopped by the desk
        res["error"] = "%s: %s" % (type(ex).__name__, str(ex)[:300])
    _DESK_CACHE.update(at=now_, res=res)
    return res


def _desk_guard(doc: str):
    """TRANSLATION_DESK_2026_10_17: why a working translation of doc is held now (its path says the reading comes
    first), or None. Never raises: on any error nothing is held."""
    try:
        import translation_desk as td
        chart = td.load_path(PATH_FILE)
        return td.guard(chart["texts"].get(doc), _source_verdicts(pathlib.Path(DESK_DB).parent).get(doc),
                        td.row_at(chart["texts"].get(doc), chart["at"]))   # DESK_FRESH_2026_11_11
    except Exception:
        return None


def _desk_jobs(doc: str = None) -> list:
    """The desk's scholarly jobs running or waiting (kind "scholar", doc "scholar:<doc>")."""
    with JOBS_LOCK:
        return [{"id": j.id, "doc": j.doc, "mode": j.mode, "state": "running" if j.active else "queued",
                 "elapsed_s": round(time.time() - j.start, 1)} for j in JOBS.values()
                if j.kind == "scholar" and j.ok is None and (doc is None or j.doc == "scholar:" + doc)]


_DESK_CSS = """<style>/* TRANSLATION_DESK_2026_10_17 */
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#8a7d66;--red:#e8a3a3;--green:#9fd8b5;--amber:#e6c27a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--cream);font:14px/1.5 'Inter',system-ui,sans-serif}
header{background:var(--card);border-bottom:1px solid var(--border);padding:12px 16px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}header a:hover{color:var(--gold)}
header h1{font-size:17px;color:var(--gold);margin:0;font-weight:700}
main{max-width:1180px;margin:0 auto;padding:16px}
.intro{color:var(--muted);font-size:12.5px;margin:0 0 10px;max-width:980px}
.caps{font-size:12.5px;margin:6px 0 14px}
h2{font-size:14px;color:var(--gold);margin:22px 0 6px;font-weight:600}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:760px}
th{text-align:left;color:var(--muted);font-weight:600;font-size:11.5px;padding:6px 8px;border-bottom:1px solid var(--border);background:var(--card)}
td{padding:7px 8px;border-bottom:1px solid var(--border);vertical-align:top;font-size:12.5px}
a{color:var(--gold)}td a{color:var(--gold);text-decoration:none}
.chip{display:inline-block;padding:1px 7px;border-radius:3px;font-size:10.5px;margin:0 4px 2px 0}
.c-edition{background:rgba(201,149,42,.18);color:var(--gold)}.c-ready{background:rgba(120,200,160,.15);color:var(--green)}
.c-source{background:rgba(220,90,90,.15);color:var(--red)}.c-judged{background:rgba(120,160,200,.15);color:#a9c7e8}
.c-done{background:rgba(160,160,160,.15);color:#cfc6b4}.c-uncharted{background:rgba(160,160,160,.1);color:var(--muted)}
.small{font-size:11.5px;color:var(--muted)}
.btn{background:var(--card2);border:1px solid var(--border);color:var(--cream);border-radius:7px;padding:6px 11px;font:inherit;font-size:12px;font-weight:600;cursor:pointer}
.btn:hover{border-color:var(--gold);color:var(--gold)}.btn.go{border-color:var(--gold);color:var(--gold)}.btn:disabled{opacity:.5;cursor:default}
.box{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:12px 14px;margin:12px 0}
.box h3{margin:0 0 6px;font-size:13px;color:var(--gold)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
input[type=text],input[type=number]{background:var(--card2);color:var(--cream);border:1px solid var(--border);border-radius:6px;padding:5px 7px;font:inherit;font-size:12.5px;width:110px}
pre{white-space:pre-wrap;font-size:11px;line-height:1.4;background:var(--card2);border:1px solid var(--border);border-radius:6px;padding:8px;max-height:300px;overflow:auto;display:none}
.out{font-size:12.5px;margin:6px 0;color:var(--amber)}
.warn{color:var(--amber)}
</style>"""


def _desk_head(title: str) -> str:   # DESK_READ_2026_12_12: Read the texts (/read) beside the desk
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            'initial-scale=1"><title>%s</title>%s</head><body><header><a href="/">&larr; Dashboard</a><a href="/read">'
            'Read the texts</a><a href="/desk">'
            'The desk</a><a href="/library">Library</a><a href="/scholar">Scholarly English</a><a href="/path">The path</a>'
            '<a href="/sources">Sources &amp; repairs</a><a href="/benchmarks">Benchmarks</a><h1>%s</h1></header><main>'
            % (title, _DESK_CSS, title))


def _desk_caps_line(caps: dict) -> str:
    if not caps:
        return ""
    return ('<p class="caps">The Claude credit: <b>%s</b> left%s. The spend cap (Google): <b>%s</b> left%s.</p>' % (
        _bm1_usd(caps.get("credit_left")), (" (it expires %s)" % caps["credit_expires"]) if caps.get("credit_expires")
        else "", _bm1_usd(caps.get("cap_left")), ", paused" if caps.get("paused") else ""))


def _desk_chart_line(s: dict) -> str:
    import html as _h
    age = s.get("age")
    when = ("charted %s (%s)" % (_h.escape(str(s.get("chart_at") or "")[:16].replace("T", " ")),
                                 "today" if age is not None and age < 1 else "%d days ago" % int(age or 0))
            if s.get("chart_at") else "not charted yet")
    return ('<p class="caps">The path of every text: %s%s. <button class="btn" onclick="deskChart(this)">Chart the path '
            'again (free)</button> <span class="small" id="chartout"></span></p>' % (
                when, '; <span class="warn">old: chart it again</span>' if age is not None and age >= 3 else ""))


_DESK_JS = r"""<script>/* TRANSLATION_DESK_2026_10_17 */
var _DK_NL = String.fromCharCode(10);
async function deskChart(btn){
  btn.disabled = true; var o = document.getElementById('chartout'); o.textContent = 'charting...';
  try{
    var r = await fetch('/api/repair', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({step: 'path_all'})});
    var d = await r.json();
    if (!d.job){ o.textContent = 'Could not start: ' + (d.error || 'unknown'); btn.disabled = false; return; }
    _dkWatch(d.job, function(j){ o.textContent = j.ok ? 'charted: the page reads it again' : 'it did not finish (the History has why)'; if (j.ok) setTimeout(function(){ location.reload(); }, 1500); }, null);
  }catch(e){ o.textContent = 'Request failed: ' + e; btn.disabled = false; }
}
async function deskChartOne(doc, btn){   /* DESK_FRESH_2026_11_11: this text's path charted again, free */
  btn.disabled = true; var o = document.getElementById('chartone'); o.textContent = 'charting this text...';
  try{
    var r = await fetch('/api/repair', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({step: 'path_doc', doc: doc})});
    var d = await r.json();
    if (!d.job){ o.textContent = 'Could not start: ' + (d.error || 'unknown'); btn.disabled = false; return; }
    _dkWatch(d.job, function(j){
      var out = String(j.out || '') + _DK_NL + String(j.err || ''), v = _dkLine(out, 'VERDICT: ');
      o.textContent = j.ok ? ('charted: ' + (v || 'the page reads it again')) : ('it did not finish: ' + (v || 'the History has why'));
      if (j.ok) setTimeout(function(){ location.reload(); }, 2500); else btn.disabled = false;
    }, null);
  }catch(e){ o.textContent = 'Request failed: ' + e; btn.disabled = false; }
}
async function _dkWatch(id, done, pre){
  try{
    var j = await (await fetch('/api/job/' + encodeURIComponent(id))).json();
    if (j.error){ done({ok: false, out: '', err: j.error}); return; }
    if (pre){ var ls = String(j.out || '').split(_DK_NL).filter(function(l){ return l.trim(); }); pre.style.display = 'block'; pre.textContent = ls.slice(-22).join(_DK_NL); pre.scrollTop = pre.scrollHeight; }
    if (j.state === 'done'){ done(j); return; }
    setTimeout(function(){ _dkWatch(id, done, pre); }, 2500);
  }catch(e){ setTimeout(function(){ _dkWatch(id, done, pre); }, 5000); }
}
function _dkLine(out, tag){
  var v = ''; String(out || '').split(_DK_NL).forEach(function(l){ if (l.indexOf(tag) === 0) v = l.slice(tag.length); }); return v;
}
async function deskStep(doc, step, btn){
  var o = document.getElementById('dkout'), pre = document.getElementById('dklog');
  var pages = (document.getElementById('dkpages') || {}).value || '', limit = +((document.getElementById('dklimit') || {}).value || 40);
  var body = {doc: doc, step: step, pages: pages, limit: limit, from_ref: (document.getElementById('dkfrom') || {}).value || ''};   /* TIER_R_2026_10_17 */
  if (step === 'run'){
    var cap = +(btn.getAttribute('data-cap') || 0);
    if (!confirm('Run the scholarly English of ' + doc + (pages ? ', pages ' + pages : '') + ', ' + limit + ' verse(s): Claude Sonnet 5.5 drafts and criticises, Claude Opus 5.5 audits one sentence in ten, judge-v1 reads each. It spends at most $' + cap.toFixed(2) + ' (the Claude credit, the judge on the spend cap) and stops before spending more. Go?')) return;
    body.max_usd = cap;
  }
  var all = document.querySelectorAll('.dkbtn'); for (var i = 0; i < all.length; i++) all[i].disabled = true;
  o.textContent = 'starting...';
  try{
    var r = await fetch('/api/desk/scholar', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    var d = await r.json();
    if (!d.job){ o.textContent = 'Could not start: ' + (d.error || 'unknown'); for (var k = 0; k < all.length; k++) all[k].disabled = false; return; }
    o.textContent = (step === 'plan' ? 'planning (free)' : step === 'run' ? 'running' : step) + '...';
    _dkWatch(d.job, function(j){
      var out = String(j.out || '') + _DK_NL + String(j.err || '');
      var v = _dkLine(out, 'VERDICT: '), n = _dkLine(out, 'NEXT: '), rf = _dkLine(out, 'REFUSE: ');
      o.textContent = (rf ? 'Refused: ' + rf + '. ' : '') + (v || (j.ok ? 'done' : 'it did not finish: the History has its last lines'));
      for (var k2 = 0; k2 < all.length; k2++) all[k2].disabled = false;
      var rb = document.getElementById('dkrun');
      if (step === 'plan' && rb){
        var m = n.match(/--max-usd ([0-9.]+)/);
        if (m && n.indexOf('--yes') >= 0){
          var cap = +m[1];
          rb.setAttribute('data-cap', String(cap));
          rb.textContent = 'Run these verses: at most $' + cap.toFixed(2);
          rb.style.display = cap <= 12 ? 'inline-block' : 'none';
          if (cap > 12) o.textContent += '  Above the $12.00 one press may spend: plan fewer verses, or run by hand: ' + n;
        } else { rb.style.display = 'none'; }
      }
      if (step === 'run' && j.ok) setTimeout(function(){ location.reload(); }, 4000);
    }, pre);
  }catch(e){ o.textContent = 'Request failed: ' + e; for (var k3 = 0; k3 < all.length; k3++) all[k3].disabled = false; }
}
async function deskTranslate(doc, btn, engine, again){   /* TIER_R_2026_10_17: engine, again */
  var claude = !!engine && engine.indexOf('anthropic:') === 0;
  var ask = claude ? ('The working English of ' + doc + ' by Claude Sonnet 5.5 in one pass, ' + (again ? 'every verse again (the English before is kept in the history)' : 'the verses not yet translated') + '. It bills the Claude credit and stops when the credit does. Go?')
                   : ('The working English of ' + doc + ': one pass, gemini-2.5-flash, the verses not yet translated. Go?');
  if (!confirm(ask)) return;
  btn.disabled = true;
  var body = {doc: doc, lang: 'en', limit: 0};
  if (engine) body.engine = engine;
  if (again) body.retranslate = true;
  var r = await fetch('/api/translate', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  var d = await r.json();
  document.getElementById('dkout').textContent = d.job ? 'Started: the main dashboard\'s job log follows it.' : ('Could not start: ' + (d.error || 'unknown'));
}
async function deskEdition(doc, btn){   /* SCHOLAR_EDITION_2026_10_17 */
  var o = document.getElementById('dkedout'); btn.disabled = true; o.textContent = 'making the edition (free)...';
  try{
    var r = await fetch('/api/export', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({doc: doc, mode: 'scholar'})});
    var d = await r.json();
    if (!d.job){ o.textContent = 'Could not start: ' + (d.error || 'unknown'); btn.disabled = false; return; }
    _dkWatch(d.job, function(j){ btn.disabled = false; var w = _dkLine(String(j.out || ''), '[export] ');
      o.innerHTML = j.ok ? 'Made: ' + w.replace(/</g, '&lt;') + ' <a href="/desk/' + encodeURIComponent(doc) + '/edition" target="_blank">Open it</a>' : 'It did not finish: the History has why.'; }, null);
  }catch(e){ o.textContent = 'Request failed: ' + e; btn.disabled = false; }
}
(function(){ var r = document.getElementById('dkrunning'); if (r && r.getAttribute('data-job')){ _dkWatch(r.getAttribute('data-job'), function(){ location.reload(); }, document.getElementById('dklog')); } })();
</script>"""


def _desk_sc_cell(r: dict) -> str:
    s = r["scholar"]
    if not s.get("verses"):
        return '<span class="small">-</span>'
    return ('%d of %d <span class="small">(%d passed, %d flagged, %d doubts%s)</span>' % (
        s["verses"], max(r["mula"], s["verses"]), s.get("passed", 0), s.get("flagged", 0), s.get("source_doubt", 0),
        (", %d stale" % s["stale"]) if s.get("stale") else ""))


@app.get("/desk")
def desk_page():
    """TRANSLATION_DESK_2026_10_17: every text by its stage, with its one next step."""
    import html as _h
    import translation_desk as td
    e = _h.escape
    s = _desk_state(fresh=request.args.get("fresh") == "1")
    h = [_desk_head("The translation desk"),
         '<p class="intro">Every text by its stage, from the path of every text (/path), the register (withdrawn, set '
         'aside, in repair) and the scholarly English. The working English is the draft every text gets (one pass, '
         'gemini-2.5-flash); the scholarly English is the edition (Claude Sonnet 5.5 drafts and criticises, with notes; '
         'Opus audits one sentence in ten; judge-v1 reads each), begun from a text\'s own page here. What the benchmarks '
         'found and the standard way: docs/SOP_TRANSLATION_2026-10-17.md.</p>',
         _desk_caps_line(s.get("caps") or {}), _desk_chart_line(s)]
    if s.get("error"):
        h.append('<p class="warn">The desk could not read everything: %s</p>' % e(s["error"]))
    rows = s.get("rows") or []
    for key, label in td.STAGES:
        rs = [r for r in rows if r["stage"] == key]
        if not rs:
            continue
        rs.sort(key=lambda r: (-r["scholar"].get("verses", 0), -r["mula"]))
        body = "".join(
            '<tr><td><a href="/desk/%s">%s</a>%s</td><td>%s</td><td>%s</td><td>%s</td><td class="small">%s</td></tr>' % (
                e(r["doc"], quote=True), e(r["title"]),
                ('<br><span class="small">%s</span>' % e(r["doc"])) if r["title"] != r["doc"] else "",
                ('<span class="chip c-%s">%s</span>' % (key, e(td.PATH_LABEL.get(r["path"] or "", r["path"] or "uncharted"))))
                + (('<span class="chip c-source">%s</span>' % e(r["held"].replace("_", " "))) if r.get("held") in td.HOLDS
                   or (r.get("held") == "in_repair" and r.get("path") != "in_repair") else ""),
                ("%d of %d" % (r["en"], r["mula"])) if r["mula"] else "-", _desk_sc_cell(r), e(r["next"]))
            for r in rs)
        h.append('<h2>%s (%d)</h2><div class="scroll"><table><colgroup><col style="width:24%%"><col style="width:15%%">'
                 '<col style="width:13%%"><col style="width:20%%"><col style="width:28%%"></colgroup><thead><tr><th>Text</th>'
                 '<th>Path</th><th>Working English (verses)</th><th>Scholarly English</th><th>Next</th></tr></thead><tbody>%s'
                 '</tbody></table></div>' % (
                     e(label), len(rs), body))
    h.append("</main>" + _DESK_JS + "</body></html>")
    return Response("".join(h), mimetype="text/html")


@app.get("/desk/<doc>")
def desk_text(doc):
    """TRANSLATION_DESK_2026_10_17: one text's whole state and its steps."""
    import html as _h
    import translation_desk as td
    e = _h.escape
    d = _validate_doc(doc)
    s = _desk_state(fresh=True)
    r = next((x for x in s.get("rows") or [] if x["doc"] == d), None) if d else None
    if r is None:
        return Response(_desk_head("The translation desk") + '<p>No such text here: %s. <a href="/desk">The desk</a></p>'
                        '</main></body></html>' % e(str(doc)), status=404, mimetype="text/html")
    sc = r["scholar"]
    held = r.get("held")
    h = [_desk_head(e(r["title"])), _desk_caps_line(s.get("caps") or {})]
    h.append('<div class="box"><h3>Where it stands</h3><p><span class="chip c-%s">%s</span>%s %s</p><p class="small">The path%s: '
             '%s. %s</p><p>Next: %s</p></div>' % (
                 e(r["stage"]), e(dict(td.STAGES).get(r["stage"], r["stage"])),
                 ('<span class="chip c-source">%s: %s</span>' % (e(held.replace("_", " ")), e(r.get("held_reason") or "")))
                 if held in td.HOLDS or held == "in_repair" else "", e(r["doc"]),
                 (" (charted %s)" % e(str(r.get("at") or "")[:16].replace("T", " "))) if r.get("at") else "",   # DESK_FRESH_2026_11_11
                 e(td.PATH_LABEL.get(r["path"] or "", r["path"] or "not charted")), e(r["why"]), e(r["next"])))
    try:   # DESK_FRESH_2026_11_11: what changed the text since its path was charted, and its own chart again
        _chg = td.changed_since(r["doc"], r.get("at") or "", pathlib.Path(DESK_DB).parent)
    except Exception:
        _chg = []
    h.append('<p class="%s" id="dkfresh">%s <button class="btn dkbtn" onclick="deskChartOne(\'%s\', this)">Chart this text '
             'again (free)</button> <span class="small" id="chartone"></span></p>' % (
                 "warn" if _chg else "small",
                 e("Changed since its path was charted (%s): %s. The path above is of before: chart this text again "
                   "(free, a minute; the database is read, not changed), and the page reads it again." % (
                       str(r.get("at") or "")[:16].replace("T", " "), "; ".join("%s %s" % (w, t) for w, t in _chg)))
                 if _chg else e("Nothing has changed this text since its path was charted."), e(r["doc"], quote=True)))
    if r["path"] and r["next_path"]:
        h.append('<p class="small">The path\'s steps: %s. <a href="/repair/%s">The repair page</a> &middot; '
                 '<a href="/path">The path</a></p>' % (e(" | ".join(r["next_path"])), e(r["doc"], quote=True)))
    h.append('<div class="box"><h3>The working English (the draft, one pass)</h3><p>%s of %d verses. %s</p>%s</div>' % (
        r["en"], r["mula"], ('<span class="warn">Held: %s</span>' % e(r["guard"]["say"])) if r.get("guard") else "",
        ('<div class="row"><button class="btn dkbtn" onclick="deskTranslate(\'%s\', this)">Translate the rest '
         '(working English)</button> <span class="small">the path\'s estimate, English and Hindi: about $%.2f</span> '
         '<a href="/library">or from the Library</a></div>' % (e(r["doc"], quote=True), r["cost"])) if r["stage"] in ("ready", "edition") and r["en"] < r["mula"]
        and not r.get("guard") and r.get("held") not in td.HOLDS else ""))
    if not r.get("guard") and r.get("held") not in td.HOLDS and r["mula"]:   # TIER_R_2026_10_17
        _left = max(0, r["mula"] - r["en"])
        _cp = s.get("caps") or {}
        _cr = ("$%.2f left, until %s" % (_cp["credit_left"], str(_cp.get("credit_expires") or "?")[:10])
               if _cp.get("credit_left") is not None else "its state not read")
        _b = ""
        if _left:
            _b += ('<button class="btn dkbtn" onclick="deskTranslate(\'%s\', this, \'%s\', false)">The rest: %d verse(s), '
                   'about $%.2f</button> ' % (e(r["doc"], quote=True), td.TIER_R_ENGINE, _left, _left * td.TIER_R_PER_VERSE))
        if r["en"]:
            _b += ('<button class="btn dkbtn" onclick="deskTranslate(\'%s\', this, \'%s\', true)">Every verse again: %d, about '
                   '$%.2f (the English before is kept in the history)</button>' % (
                       e(r["doc"], quote=True), td.TIER_R_ENGINE, r["mula"], r["mula"] * td.TIER_R_PER_VERSE))
        h.append('<div class="box"><h3>The working English by Sonnet in one pass (Tier R)</h3><p class="small">BM1 (nearness '
                 'to published translations), BM3 (both judges) and BM2 (a person, blind) put Claude Sonnet 5.5 in one pass '
                 'above flash for the working English, at about its price ($%.4f a verse, BM1). It bills the Claude credit '
                 '(%s) and stops when the credit does. English only; one text at a time; MT_ENGINE stays flash.</p>'
                 '<div class="row">%s</div></div>' % (td.TIER_R_PER_VERSE, e(_cr), _b))
    run = _desk_jobs(r["doc"])
    sc_line = ("%d of %d verses: %d passed, %d flagged (a person reads them), %d source doubts; %d accepted, %d rejected "
               "by a person%s; spent %s; by %s" % (
                   sc.get("verses", 0), max(r["mula"], sc.get("verses", 0)), sc.get("passed", 0), sc.get("flagged", 0),
                   sc.get("source_doubt", 0), sc.get("accepted", 0), sc.get("rejected", 0),
                   ("; %d stale (the Sanskrit changed)" % sc["stale"]) if sc.get("stale") else "", _bm1_usd(r["spent"]),
                   ", ".join("%s %d" % kv for kv in r["engines"].items()) or "-")) if sc.get("verses") else "Not begun."
    blocked = None
    if held in td.HOLDS:
        blocked = "it is %s (the register): a better source first" % held.replace("_", " ")
    elif r["stage"] == "source":
        blocked = "its path says the reading comes first (%s): the English would be made from a reading to be replaced" % (
            td.PATH_LABEL.get(r["path"] or "", r["path"]))
    held_ok = held == "in_repair"
    ctl = ""
    _pk = td.pick_of(r["doc"], BENCH_DIR) if hasattr(td, "pick_of") else None   # SOURCE_PICK_2026_11_13
    if _pk:
        ctl += ('<p class="%s">The reading to make the edition from (the benchmark of %s): %s. %s.%s</p>' % (
            "small" if _pk["doc"] == r["doc"] else "warn", e(_pk.get("at", "")[:10]),
            "<b>this text</b>" if _pk["doc"] == r["doc"] else '<a href="/desk/%s">%s</a>' % (e(_pk["doc"], quote=True),
                                                                                             e(_pk["doc"])),
            e(_pk.get("why", "")), (" Then: <code>%s</code>" % e(_pk["then"])) if _pk.get("then") else ""))
    elif "__w_" not in r["doc"]:
        ctl += ('<p class="small">Which reading to make the edition from, this scan\'s or an e-text\'s: not measured yet. '
                'Free: <code>python scripts\\benchmark_sources.py --doc %s</code></p>' % e(r["doc"]))
    if r.get("guard") and r["stage"] == "edition":
        ctl += ('<p class="warn">Its path says the reading comes first (%s): the verses of the pages that change go '
                'stale, not wrong; the path\'s step first is the safer way.</p>' % e(r["guard"]["label"]))
    if run:
        ctl += ('<p class="warn" id="dkrunning" data-job="%s">Running: %s (%s, %d min). Its last lines are below.</p>' % (
            e(run[0]["id"], quote=True), e(run[0]["mode"] or ""), e(run[0]["state"]), int(run[0]["elapsed_s"] // 60)))
    elif blocked:
        ctl += '<p class="warn">Not offered: %s.</p>' % e(blocked)
    else:
        ctl += ('<div class="row">Pages <input type="text" id="dkpages" placeholder="all" title="a page, a range or a list: '
                '2, or 1-3,5"> Begin at <input type="text" id="dkfrom" placeholder="the first" title="TIER_R_2026_10_17: a '
                'verse reference, as 81.1 (an e-text\'s numbering)" style="width:80px"> Verses <input type="number" id="dklimit" value="%d" min="1" max="%d"> '
                '<button class="btn go dkbtn" onclick="deskStep(\'%s\', \'plan\', this)">Plan them (free)</button> '
                '<button class="btn go dkbtn" id="dkrun" style="display:none" data-cap="0" onclick="deskStep(\'%s\', \'run\', '
                'this)">Run</button></div>%s' % (
                    (td.STEP_VERSES if sc.get("verses") else getattr(td, "SCHOLAR_PRESS", td.STEP_VERSES)),   # DESK_SCHOLAR_NEXT_2026_11_13 (BANNER_HEAD_2026_11_13)
                    td.MAX_VERSES, e(r["doc"], quote=True), e(r["doc"], quote=True),
                    '<p class="small">In repair: run with --held-ok, as on 15 Oct (nothing is written to the site or to '
                    'its passages; a row goes stale, not wrong, if the reading changes).</p>' if held_ok else ""))
    ctl += ('<div class="row"><button class="btn dkbtn" onclick="deskStep(\'%s\', \'status\', this)">Status (free)</button>'
            '<button class="btn dkbtn" onclick="deskStep(\'%s\', \'report\', this)">Report (free)</button>'
            '<button class="btn dkbtn" onclick="deskStep(\'%s\', \'triage\', this)">Triage what is not passed (free)</button>'
            ' <a href="/scholar/%s">Verse by verse</a> &middot; <a href="/scholar/%s/prose">As prose</a> &middot; '
            '<a href="/reader/%s">The reader</a></div><div class="out" id="dkout"></div><pre id="dklog"></pre>' % (
                e(r["doc"], quote=True), e(r["doc"], quote=True), e(r["doc"], quote=True), e(r["doc"], quote=True),
                e(r["doc"], quote=True), e(r["doc"], quote=True)))
    h.append('<div class="box"><h3>The scholarly English (the edition)</h3><p>%s</p>%s<p class="small">The standard flags '
             '(15 Oct; BM1 and BM3 measured them): %s. A plan is the dry run: what it would send, what it leaves out, '
             'and its price; nothing is called. The run asks first and stops at its cap.</p></div>' % (
                 e(sc_line), ctl, e(" ".join(td.SCHOLAR_SOP))))
    if sc.get("verses"):   # SCHOLAR_EDITION_2026_10_17: the edition, in the exporter's own format
        h.append('<div class="box"><h3>The edition (HTML)</h3><p class="small">The Sanskrit, its IAST and the '
                 'scholarly English side by side, its notes and doubts at the end of each chapter, a dagger on what '
                 'is flagged and not yet read by a person; where there is no current scholarly English, the working '
                 'English, marked as a draft. Free: nothing is called. The file: exports\\%s_<pages>_scholar.html.</p>'
                 '<div class="row"><button class="btn go dkbtn" onclick="deskEdition(\'%s\', this)">Make the '
                 'edition (free)</button> <a href="/desk/%s/edition" target="_blank">Open the newest</a></div>'
                 '<div class="out" id="dkedout"></div></div>' % (e(r["doc"]), e(r["doc"], quote=True),
                                                                 e(r["doc"], quote=True)))
    h.append("</main>" + _DESK_JS + "</body></html>")
    return Response("".join(h), mimetype="text/html")


@app.get("/desk/<doc>/edition")
def desk_edition(doc):
    """SCHOLAR_EDITION_2026_10_17: the newest scholarly edition of a text (exports/<doc>_<pages>[_tri]_scholar.html, made
    by the desk's "Make the edition" or Export As: the scholarly edition), served as it is. Read only."""
    import export_html as _ex
    d = _validate_doc(doc)
    if not d:
        return Response("invalid doc", status=400, mimetype="text/plain")
    out = ROOT / "exports"
    stem = _ex._safe_filename(d)
    got = sorted((p for p in out.glob(stem + "_*_scholar.html") if p.is_file()), key=lambda p: p.stat().st_mtime) \
        if out.is_dir() else []
    got = [p for p in got if _rd_edition_re(d).match(p.name)]   # DESK_READ_2026_12_12: this text's own, not a witness's
    if not got:
        return Response("No scholarly edition of %s yet: make it on its desk page (free)." % d, status=404,
                        mimetype="text/plain")
    return send_from_directory(str(out), got[-1].name)


@app.post("/api/desk/scholar")
def api_desk_scholar():
    """TRANSLATION_DESK_2026_10_17: a step of the scholarly English (scholar_translate.py) as a job of kind "scholar",
    doc "scholar:<doc>" (so that the script's own check of the dashboard's jobs on the text does not see itself):
    plan (the dry run, free), run (--yes --max-usd, at most translation_desk.MAX_USD a press), report, triage, status."""
    import translation_desk as td
    data = request.get_json(silent=True) or {}
    doc = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    step = str(data.get("step") or "")
    reg = _source_verdicts(pathlib.Path(DESK_DB).parent).get(doc) or {}
    if step in ("plan", "run"):
        if reg.get("status") in td.HOLDS:
            return jsonify({"error": "%s is %s (the register): a better source first" % (doc, reg["status"])}), 409
        chart = td.load_path(PATH_FILE)
        prow = chart["texts"].get(doc)
        cover = {}
        try:
            con = sqlite3.connect(pathlib.Path(DESK_DB).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                cover = _scholar_cover(con).get(doc) or {}
            finally:
                con.close()
        except Exception:
            cover = {}
        if td.stage_of(prow, cover, reg) == "source":
            return jsonify({"error": "its path says the reading comes first (%s): %s" % (
                td.PATH_LABEL.get((prow or {}).get("path") or "", ""), td.guard(prow, reg, td.row_at(prow, chart["at"]))["say"]
                if td.guard(prow, reg, td.row_at(prow, chart["at"])) else "")}), 409   # DESK_FRESH_2026_11_11
    argv, why = td.scholar_argv(doc, step, data.get("pages") or "", data.get("limit") or td.STEP_VERSES,
                                data.get("max_usd") or 0, reg.get("status") == "in_repair",
                                from_ref=str(data.get("from_ref") or ""))   # TIER_R_2026_10_17
    if why:
        return jsonify({"error": why}), 400
    _DESK_CACHE.update(res=None)
    argv = ["--db", str(DESK_DB)] + argv   # the database the desk reads
    return jsonify({"job": launch("scholar", "scholar:" + doc, py(script("scholar_translate.py"), *argv), mode=step),
                    "kind": "scholar", "step": step})


def _status_decorate(rows: list, dbp) -> list:
    """BENCH_DESK_2026_10_16: each row of /api/status with what the register holds of its text ("held": withdrawn,
    set aside, in repair ...) and its scholarly English ("scholar": verses, passed, flagged ...). The rows as they were
    on any error; nothing is written."""
    try:
        reg = _source_verdicts(pathlib.Path(dbp).parent)
    except Exception:
        reg = {}
    sc = {}
    try:
        con = sqlite3.connect(pathlib.Path(dbp).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            sc = _scholar_cover(con)
        finally:
            con.close()
    except Exception:
        sc = {}
    try:   # TRANSLATION_DESK_2026_10_17: the path of each text, on its row
        import translation_desk as _td
        _chart = _td.load_path(PATH_FILE)
    except Exception:
        _td, _chart = None, {"at": "", "texts": {}}
    _et = _bt_etext_rows()   # DESK_BATCHES_2026_12_11: the e-text witness of each text, or the text a witness
    if not reg and not sc and not _chart["texts"] and not _et:
        return rows
    out = []
    for r in rows:
        x = dict(r)
        _p = _chart["texts"].get(r.get("doc"))
        if _p and _td is not None:   # TRANSLATION_DESK_2026_10_17
            x["path"] = {"path": _p.get("path"), "label": _td.PATH_LABEL.get(_p.get("path"), _p.get("path")),
                         "next": str((list(_p.get("next") or []) or [""])[0])[:300],
                         "at": _td.row_at(_p, _chart["at"])[:10],   # DESK_FRESH_2026_11_11
                         "held": bool(_td.guard(_p, reg.get(r.get("doc")), _td.row_at(_p, _chart["at"])))}
        g = reg.get(r.get("doc"))
        if g:
            x["held"] = {"status": g.get("status"), "at": str(g.get("at") or "")[:10], "reason": str(g.get("reason") or "")[:200]}
        c = sc.get(r.get("doc"))
        if c and c.get("verses"):
            x["scholar"] = {k: c.get(k, 0) for k in ("verses", "passed", "flagged", "source_doubt", "accepted", "rejected",
                                                      "stale", "set_aside")}
        if _et.get(r.get("doc")):   # DESK_BATCHES_2026_12_11
            x["etext"] = dict(_et[r.get("doc")])
        out.append(x)
    return out


def _usage_more(con, d: dict) -> dict:
    """BENCH_DESK_2026_10_16: /api/usage with the Claude credit (claude_engine.credit), the steps since it began by
    kind and bill (BM1's kinds bench_* apart), and BM1's line. What was there is left as it was."""
    try:
        import claude_engine as _ce
        _credit_env_fresh()   # DESK_FRESH_2026_11_11
        c = _ce.credit(con)
        d["credit"] = {"cap": c["cap"], "spent": round(c["spent"], 4), "left": round(max(0.0, c["left"]), 4),
                       "since": c["since"], "expires": c["expires"], "expired": c["expired"], "calls": c["calls"]}
    except Exception as ex:
        d["credit"] = {"error": str(ex)[:200]}
    try:
        since = (d.get("credit") or {}).get("since") or "2026-10-15"
        rows = con.execute("SELECT kind, CASE WHEN engine LIKE 'anthropic:%' THEN 'claude' ELSE 'google' END, COUNT(*), "
                           "COALESCE(SUM(cost_usd), 0) FROM usage_log WHERE ts >= ? GROUP BY 1, 2 ORDER BY 4 DESC",
                           (since,)).fetchall()
        d["kinds_since"] = {"since": since, "rows": [{"kind": k, "bill": b, "calls": n, "cost_usd": round(float(s_), 4)}
                                                     for k, b, n, s_ in rows]}
    except sqlite3.Error:
        pass
    try:
        d["bm1"] = _bm1_line(_bm1_state())
    except Exception:
        pass
    return d


@app.route("/api/bench", methods=["GET", "POST"])
def api_bench():
    """BENCH_DESK_2026_10_16. GET: BM1's state (?fresh=1 reads it again). POST {step: sample | arm | score | report |
    settle, arm, max_usd}: one step of scripts/bench_mitra.py as a job of kind "bench" (doc "BM1"); arm and score are
    paid, need max_usd, at most _BM1_MAX_USD a press, and run with --yes; score reads the published English too."""
    if request.method == "GET":
        return jsonify(_bm1_state(fresh=request.args.get("fresh") == "1"))
    data = request.get_json(silent=True) or {}
    step = str(data.get("step") or "")
    if step == "gold_report":   # BENCH_GOLD_2026_10_16: BM2's report
        return _bm2_post(data, step)
    if step in ("duel", "duel_report", "duel_settle"):   # BENCH_DUEL_2026_10_16: BM3's steps
        return _bm3_post(data, step)
    if step not in ("sample", "arm", "score", "report", "settle"):
        return jsonify({"error": "unknown step %r (one of sample, arm, score, report, settle)" % step}), 400
    argv, mode = [script("bench_mitra.py")], step
    if step in ("arm", "score"):
        try:
            usd = float(data.get("max_usd"))
        except (TypeError, ValueError):
            return jsonify({"error": "max_usd must be a number"}), 400
        arm = str(data.get("arm") or "")
        if step == "arm" and arm not in _BM1_ARMS:
            return jsonify({"error": "arm must be one of %s" % ", ".join(_BM1_ARMS)}), 400
        if not 0 < usd <= _BM1_MAX_USD:
            return jsonify({"error": "$%.2f is outside what one press may spend (up to $%.2f); run it by hand: python "
                                     "scripts\\bench_mitra.py %s --yes --max-usd %.2f"
                                     % (usd, _BM1_MAX_USD, ("--arm " + arm) if step == "arm" else "--score --judge-reference",
                                        usd)}), 400
        if step == "arm":
            argv += ["--arm", arm, "--yes", "--max-usd", "%.2f" % usd]
            mode = "arm " + arm
        else:
            argv += ["--score", "--judge-reference", "--yes", "--max-usd", "%.2f" % usd]
    else:
        argv.append("--" + step)
    _BM1_CACHE.update(res=None)
    return jsonify({"job": launch("bench", "BM1", py(*argv), mode=mode), "kind": "bench", "step": step})


@app.get("/benchmarks/bm1/report")
def bm1_report():
    """BENCH_DESK_2026_10_16: BM1's report (private: the dataset's text), from the bench folder, on this computer."""
    if not (BM1_DIR / "BM1_report.html").exists():
        return Response("BM1 has no report yet: press Make the report again on the Benchmarks page.", status=404,
                        mimetype="text/plain")
    r = send_from_directory(str(BM1_DIR), "BM1_report.html")
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Robots-Tag"] = "noindex"
    return r


def _bench(doc: str):
    """The last benchmark of a text (data/benchmarks/<doc>.json), or None."""
    try:
        r = json.loads((BENCH_DIR / ("%s.json" % doc)).read_text(encoding="utf-8"))
        return r if isinstance(r, dict) else None
    except (OSError, ValueError):
        return None


@app.get("/benchmarks")
def benchmarks_page():
    """Every text benchmarked: misread letters in Tesseract, in ours (the repair, else the database) and in
    archive.org's OCR; the critical e-text's F1; the English before the repair and how much of it was made
    from damaged text; the English now; and the opinion. Reads small files only."""
    import html as _html
    e = _html.escape
    rows = []
    try:
        for p in sorted(BENCH_DIR.glob("*.json")):
            if p.name.startswith("_"):
                continue
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(r, dict) and r.get("doc") and r.get("readings"):
                rows.append(r)
    except OSError:
        pass

    def red(r, label):
        return next((x for x in r.get("readings") or [] if x.get("label") == label), None)

    pct = lambda x: (("%.2f%%" % float(x.get("misread_letters_pct") or 0)) + (   # QUALITY_2026_10_11: and the noise
        " / %.1f%%" % float(x["noise_pct"]) if x.get("noise_pct") is not None else "")) if x else "-"
    trs, improved = "", 0
    for r in rows:
        te, ours = red(r, "tesseract"), (red(r, "consensus") or red(r, "database"))
        if te and ours and ours.get("label") == "consensus" and ours["misread_letters_pct"] < te["misread_letters_pct"]:
            improved += 1
        tr = r.get("translations") or {}
        b, n = tr.get("before") or {}, tr.get("now") or {}
        arch = [x for x in r.get("readings") or [] if x.get("kind") == "archive-ocr"]
        ref = ("%s: ours %s" % (r.get("reference"), "-" if not ours or ours.get("f1_ref") is None else "%.2f" % ours["f1_ref"])
               if r.get("reference") else "-")
        before = "-"
        if b.get("english"):
            before = "%s EN; %s%% of it from damaged text" % (b["english"], "?" if b.get("translated_misread_pct") is None
                                                               else "%.0f" % float(b["translated_misread_pct"]))
        trs += ('<tr><td><a href="/repair/%s">%s</a></td><td>%s</td><td>%s%s</td><td>%s</td><td>%s</td><td>%s</td>'
                '<td>%s</td></tr>' % (e(r["doc"], quote=True), e(r["doc"]), pct(te), pct(ours),
                                      ('<br><span class="muted">%s</span>' % e(ours["label"])) if ours else "",
                                      e("; ".join("%s %s" % (x["label"], pct(x)) for x in arch)) or "-", e(ref), e(before),
                                      e(("%s of %s EN, %s HI" % (n.get("english", 0), n.get("passages", 0), n.get("hindi", 0)))
                                        + (("; judged %.2f of 5 on %d, %d%% a wrong meaning" % (   # REINGEST_2026_10_12
                                            n["reviews"]["fidelity"], n["reviews"]["n"],
                                            round(100.0 * n["reviews"]["serious"] / n["reviews"]["n"])))
                                           if (n.get("reviews") or {}).get("serious") is not None else ""))
                                      if n else "-"))
        if r.get("lines"):
            trs += '<tr><td colspan="7" class="muted" style="line-height:1.55">%s</td></tr>' % "<br>".join(
                e(x) for x in r["lines"])
    body = ('<div class="srcpage"><p class="rpintro" style="margin:0">Each text\'s readings compared on the same pages: '
            'Tesseract, vision, the repair (ours), the text before its repair, archive.org\'s OCR and the critical '
            'e-texts, by the share of letters misread and, where a critical text is fetched, by how much of it each '
            'reading has. The translation: how much of the English made before the repair came from damaged text, '
            'and how much there is now. %d text(s) benchmarked; the repair cut the misreading in %d.</p>'
            '<div class="repairbar" id="rp-corpus" style="margin-top:10px"><button class="tr-rest rp" data-doc="corpus" '
            'onclick="repairStep(this.dataset.doc,&#39;benchmark_all&#39;,this)">Benchmark every text again (free, a minute '
            'or two)</button><div class="rpout"></div></div>'
            '<div class="srcwrap" style="margin-top:12px"><table class="srct"><thead><tr><th>Text</th><th>Tesseract '
            'misreads / noise</th><th>Ours misreads / noise</th><th>archive.org OCR</th><th>Critical e-text</th><th>English before the '
            'repair</th><th>Now</th></tr></thead><tbody>%s</tbody></table></div>%s</div>'
            % (len(rows), improved, trs, "" if rows else '<p class="srcnone">Nothing benchmarked yet. Press Benchmark '
                                                           'every text again.</p>'))
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Benchmarks</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
.srcnone{color:var(--muted);font-size:12px;margin:10px 0}
""" + _REPAIR_CSS + _SOURCES_CSS + """
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><a href="/sources">Sources &amp; repairs</a><a href="/path">The path</a><h1>Benchmarks</h1></header>
""" + _bm1_html() + _bm3_html() + _bm2_html() + body + """
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
""" + _REPAIR_JS + _BM1_JS + """
</script>
</body></html>""")


PATH_FILE = ROOT / "data" / "text_path.json"   # PATH_2026_10_12: written by scripts/text_path.py


@app.get("/path")
def path_page():
    """PATH_2026_10_12: the path of every text (scripts/text_path.py): use the repair, retire, ingest, repair the scan,
    find a source, translate, translate again, judge a sample, in repair, done; each with its reason in numbers, its
    next command and its cost. Reads one small file."""
    import html as _html
    e = _html.escape
    try:
        res = json.loads(PATH_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        res = None
    money = lambda x: ("$%.2f" % x) if x >= 0.995 else ("$%.3f" % x)
    chips, groups = "", ""
    if res:
        tot = res.get("totals") or {}
        for key, label, desc in res.get("paths") or []:
            rows = [t for t in res.get("texts") or [] if t.get("path") == key and not t.get("retired")]
            if not rows:
                continue
            tt = tot.get(key) or {}
            hi, lo = tt.get("cost_hi") or 0, tt.get("cost_lo")
            side = []   # MIRROR_CAP_2026_10_12: the median text's price beside the corpus's
            if tt.get("cost") and lo is not None and lo < 0.95 * tt["cost"]:
                side.append("from %s at the median text's price" % money(lo))
            if tt.get("cost") and hi > 1.05 * tt["cost"]:
                side.append("up to %s at the dearest text's price" % money(hi))
            cost = ((" &middot; about %s now" % money(tt["cost"])) if tt.get("cost") else "") + (
                (" (%s)" % "; ".join(side)) if side else "") + (
                (" &middot; then %s to translate" % money(tt["then"])) if tt.get("then") else "")
            chips += '<a class="pchip" href="#p-%s">%s <b>%d</b></a>' % (e(key, quote=True), e(label), len(rows))
            trs = ""
            for t in rows:
                lines = "".join('<div class="pnext">NEXT %s</div>' % e(n) for n in t.get("next") or [])
                lines += "".join('<div class="palso">ALSO %s</div>' % e(n) for n in t.get("also") or [])
                link = ('<a href="/repair/%s">%s</a>' % (e(t["doc"], quote=True), e(t["doc"]))) if not t.get("new") else e(t["doc"])
                trs += '<tr><td class="pdoc">%s</td><td>%s%s</td><td class="pcost">%s</td></tr>' % (
                    link, e(t.get("why") or ""), lines, (money(t["cost"]) if t.get("cost") else "") + (
                        ("<br><span class=\"muted\">then %s</span>" % money(t["then"])) if t.get("then") else ""))
            groups += ('<h2 id="p-%s" class="ph">%s <span>%d</span></h2><p class="pdesc">%s%s</p><div class="srcwrap">'
                       '<table class="srct"><tbody>%s</tbody></table></div>' % (e(key, quote=True), e(label), len(rows),
                                                                              e(desc), cost, trs))
        pr = res.get("prices") or {}
        head = ('Charted %s: vision %s a page at the corpus price, its last 300 calls (%d text(s) priced from their own '
                'calls; the median %s, the dearest %s a page), translation %s a passage, measured in usage_log.'
                % (e(str(res.get("at", "?")).replace("T", " ")), "$%.4f" % (pr.get("vision_page") or 0),
                   len(pr.get("measured") or []),
                   ("$%.4f" % pr["vision_median"]) if pr.get("vision_median") else "-",   # MIRROR_CAP_2026_10_12
                   "$%.4f" % (pr.get("vision_dear") or 0), "$%.5f" % (pr.get("passage") or 0)))
    else:
        head = "Not charted yet: press Chart the path again, or run python scripts\\text_path.py (free, read-only)."
    body = ('<div class="srcpage"><p class="rpintro" style="margin:0">Every text has one way forward: use the repair '
            'vision has made, retire a duplicate, ingest what is not in yet, repair the scan with vision, find a critical '
            'e-text or a better scan, translate a clean reading, translate again what the judge marks, judge a sample, '
            'or nothing. %s</p><div class="pchips">%s</div><div class="repairbar" id="rp-corpus" style="margin-top:10px">'
            '<button class="tr-rest rp" data-doc="corpus" onclick="repairStep(this.dataset.doc,&#39;path_all&#39;,this)">'
            'Chart the path again (free, read-only; a few minutes)</button><div class="rpout"></div></div>%s</div>'
            % (head, chips, groups))
    css = (".pchips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.pchip{border:1px solid var(--border);"
           "border-radius:7px;padding:4px 10px;font-size:12px;color:var(--cream);text-decoration:none}.pchip b{color:var(--gold)}"
           ".ph{font-size:15px;color:var(--gold);margin:22px 0 2px}.ph span{color:var(--muted);font-weight:400}"
           ".pdesc{color:var(--muted);font-size:12px;margin-bottom:6px}.pdoc{width:28%;word-break:break-all;font-weight:600}"
           ".pdoc a{color:var(--cream)}.pnext,.palso{font-family:ui-monospace,monospace;font-size:11px;margin-top:3px;"
           "word-break:break-all}.pnext{color:#9ec3ff}.palso{color:#d9a35b}.pcost{white-space:nowrap;text-align:right}"
           ".muted{color:var(--muted)}")
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>The path</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
.srcnone{color:var(--muted);font-size:12px;margin:10px 0}
""" + _REPAIR_CSS + _SOURCES_CSS + css + """
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><a href="/sources">Sources &amp; repairs</a><a href="/benchmarks">Benchmarks</a><a href="/redeem">What is redeemed</a><h1>The path</h1></header>
""" + body + """
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
""" + _REPAIR_JS + """
</script>
</body></html>""")


WITNESS_FIRST_FILE = ROOT / "data" / "witness_decisions.json"   # WITNESS_FIRST_2026_12_11: written by scripts/witness_first.py
_WF_LABEL = {"adopt": "adopt the witness", "scan": "the scan stays the base", "unsure": "unsure", "none": "nothing to compare"}
_WF_CSS = (".wfintro{color:var(--muted);font-size:12.5px;line-height:1.55;margin-bottom:10px}.wfintro b{color:var(--cream)}"
           ".wfchips{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.wfchips span{border:1px solid var(--border);"
           "border-radius:7px;padding:3px 9px;font-size:12px}.wfbar{position:relative;height:9px;width:150px;"
           "background:var(--card2);border:1px solid var(--border);border-radius:4px;overflow:hidden;display:flex;margin:2px 0 4px}"
           ".wfbar i{display:block;height:100%}.wfbar .c{background:#2f6b4a}.wfbar .tick{position:absolute;top:0;bottom:0;"
           "width:2px;background:var(--gold)}.s-same{background:#2f6b4a}.s-spelling{background:#6fae8a}.s-matters{background:#a34848}"
           ".s-unsure{background:#b08a2e}.wfnum{font-size:11px;color:var(--muted);white-space:nowrap}"
           ".wfv{display:inline-block;border-radius:5px;padding:1px 7px;font-size:11.5px;border:1px solid var(--border)}"
           ".wfv[data-key=adopt]{border-color:#2f6b4a;color:#9fd8b5}.wfv[data-key=scan]{border-color:#3d4f6b;color:#a9c2e6}"
           ".wfv[data-key=unsure]{border-color:#6b5420;color:#e6c27a}.wfv[data-key=none]{color:var(--muted)}"
           ".wfwhy{color:var(--muted);font-size:11.5px;margin-top:3px}.wfcmd{font-family:ui-monospace,monospace;font-size:10.5px;"
           "color:#9ec3ff;word-break:break-all;margin-top:3px}.wfok{color:#9fd8b5;font-weight:600}.wfwarn{color:#e6c27a;font-size:11px}"
           ".wfrule{margin-bottom:7px}.wfed{color:#d9a35b;font-size:11px;margin-top:3px}details.wfex{margin-top:5px;font-size:11.5px}details.wfex summary"
           "{cursor:pointer;color:var(--gold)}.wfex li{margin:3px 0 0 16px}.wfbtn{margin:0 4px 4px 0}")
_WF_JS = r"""/* WITNESS_FIRST_2026_12_11: confirm one line; the same code as witness_first.py --confirm, run as a desk job */
async function wfConfirm(doc, as, undo, btn){
  var what = undo ? 'Undo the confirmation of ' + doc : (as === 'scan' ? 'Confirm for ' + doc + ': the scan stays the base, '
             + 'the witness is its check' : 'Confirm for ' + doc + ': adopt the witness');
  if (!confirm(what + '? One line is added to data/witness_confirmed.jsonl; the guards and the translator read it.')) return;
  var orig = btn.textContent; btn.disabled = true; btn.textContent = 'confirming...';
  try{
    var r = await fetch('/api/witness-first/confirm', {method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({doc: doc, as: as || '', undo: !!undo})});
    var d = await r.json();
    if (!d.job){ _toast('Not confirmed: ' + (d.error || 'unknown')); btn.disabled = false; btn.textContent = orig; return; }
    for (var n = 0; n < 90; n++){
      await new Promise(function(ok){ setTimeout(ok, 1000); });
      var j = await (await fetch('/api/job/' + encodeURIComponent(d.job))).json();
      if (j.error || j.state === 'done'){
        var v = _rpVerdict((j.out || '') + String.fromCharCode(10) + (j.err || ''));
        _toast(v.verdict || (j.ok ? 'done' : 'it did not finish: the Dashboard History has its lines'));
        if (j.ok) setTimeout(function(){ location.reload(); }, 1500);
        else { btn.disabled = false; btn.textContent = orig; }
        return;
      }
    }
  }catch(e){ _toast('Request failed: ' + e); }
  btn.disabled = false; btn.textContent = orig;
}"""


@app.get("/witness-first")
def witness_first_page():
    """WITNESS_FIRST_2026_12_11: the e-text first (docs/GRETIL_FIRST_2026-12-11.md, Phase 1). For each scan and its
    e-text witness: how much of the scan the witness has, how the passages both have differ (same, spelling, matters,
    unsure), the verdict of the owner's rule and whether it is confirmed, with the commands. Reads one small file
    (scripts/witness_first.py writes it); Measure again runs that script as a desk job (free, read-only); Confirm runs
    its --confirm (/api/witness-first/confirm)."""
    import html as _html
    e = _html.escape
    try:
        res = json.loads(WITNESS_FIRST_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        res = None
    bad = res is not None and not (isinstance(res, dict) and isinstance(res.get("texts") or [], list)
                                   and all(isinstance(t, dict) for t in res.get("texts") or [])
                                   and isinstance(res.get("rule") or {}, dict))
    if bad:
        res = None
    pc = lambda x, d=0: "-" if x is None else ("%." + str(d) + "f%%") % (100.0 * float(x))
    rule = (res or {}).get("rule") or {}
    by = rule.get("coverage_by") if rule.get("coverage_by") in ("passages", "pages", "letters") else "passages"
    try:
        trs, tally = _wf_rows(res, rule, by, pc, e)
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        trs, tally, bad, res = "", {}, True, None
    if bad:
        head = ("The measurement file (data\\witness_decisions.json) cannot be read: measure again (Measure again, or "
                "python scripts\\witness_first.py).")
    elif res:
        head = ('As of <b>%s</b> (read from %s). The rule (yours, 11 Dec): adopt the witness when it has at least <b>%s</b> '
                'of the scan&#39;s %s and fewer than <b>%s</b> of the passages both have differ in a way that changes the '
                'translation, counting a difference only where vision and Tesseract read the scan alike against the '
                'witness; a pair they read differently, or read once, is unsure, and an unsure pair counts against '
                'adoption until it is read. <b>By words (proposed)</b>: the same coverage, and an estimated <b>%s or '
                'less</b> of the witness&#39;s words matter: those both readings read alike against the witness, plus '
                'the unsure words at the rate r at which a word the first reading flags proved the print&#39;s own '
                'reading where Tesseract read it too (a word is unsure where the readings disagree or there is one '
                'only, or where it differs by one small mark both OCRs may miss alike). <b>Spelling only</b> means only '
                'these folds: a consonant doubled after r or in a cluster, an unaspirated stop before its aspirate, b '
                'and v, n and its retroflex, the old na glyph both OCRs read as ra, a long or short i, u or r-vowel '
                'inside a word, and sandhi at a word&#39;s edge. Read a text&#39;s differences (--show 20) before you '
                'confirm it. Nothing is adopted until you confirm its line, as adopt or as scan, whichever rule you '
                'follow.'
                % (e(str(res.get("as_of") or "?").replace("T", " ")), e(str(res.get("db") or "")),
                   pc(rule.get("min_coverage")), e(by), pc(rule.get("max_matters") if (rule.get("matters_by") or
                                                                                    "passages") == "passages" else 0.05),
                   pc(rule.get("max_words", 0.03))))
    else:
        head = ("Not measured yet: press Measure again, or run python scripts\\witness_first.py (free, read-only; a "
                "minute or two).")
    return _wf_page(res, head, trs, tally, e)


def _wf_rows(res, rule, by, pc, e):
    """WITNESS_FIRST_2026_12_11: the table's rows and the tally of the verdicts."""
    trs, tally = "", {}
    for r in (res or {}).get("texts") or []:
        key = r.get("key") or "none"
        tally[key] = tally.get(key, 0) + 1
        if r.get("confirmed"):
            tally["confirmed"] = tally.get("confirmed", 0) + 1
        doc, cv, sh = str(r.get("doc") or ""), r.get("coverage") or {}, r.get("shares") or {}
        d = e(doc, quote=True)
        cov = cv.get(by)
        covh = ('<div class="wfbar" title="the rule asks %s"><i class="c" style="width:%.1f%%"></i><span class="tick" '
                'style="left:%.1f%%"></span></div><span class="wfnum">%s of %d %s &middot; %s of %d pages</span>'
                % (pc(rule.get("min_coverage")), 100.0 * float(cov or 0), 100.0 * float(rule.get("min_coverage") or 0.9),
                   pc(cov), int(cv.get("of_" + by) or cv.get("of_passages") or 0), e(by), pc(cv.get("pages")),
                   int(cv.get("of_pages") or 0))) if cv else '<span class="muted">-</span>'
        segs = "".join('<i class="s-%s" style="width:%.2f%%" title="%s %s"></i>' % (c, 100.0 * float(sh.get(c) or 0), c,
                                                                                 pc(sh.get(c), 1))
                       for c in ("same", "spelling", "matters", "unsure"))
        rw = r.get("rule_words") or {}
        diff = ('<div class="wfbar">%s</div><span class="wfnum">passages: same %s &middot; spelling %s &middot; <b>matter '
                '%s</b> &middot; unsure %s (of %d)</span><br><span class="wfnum">words: <b>matter %s</b> &middot; unsure %s '
                '&middot; <b>estimated %s</b> (r %s; of %d)</span>'
                % (segs, pc(sh.get("same")), pc(sh.get("spelling")), pc(sh.get("matters"), 1), pc(sh.get("unsure")),
                   int(r.get("paired") or 0), pc(rw.get("matters"), 1), pc(rw.get("unsure"), 1), pc(rw.get("est"), 1),
                   pc(rw.get("r"), 1), int(rw.get("words") or 0))
                ) if r.get("paired") else '<span class="muted">-</span>'
        rules = [("Your rule (whole passages)", r.get("rule_owner"), "passages"),
                 ("By words (proposed)", r.get("rule_words"), "words")]
        if not all(x[1] for x in rules):
            rules = [("Verdict", {"key": key, "verdict": r.get("verdict"), "why": r.get("why")}, "")]
        verdict = "".join('<div class="wfrule"><span class="wfnum">%s%s</span><br><span class="wfv" data-key="%s">%s</span>'
                          '<div class="wfwhy">%s</div></div>' % (
                              e(lbl), " &middot; decides" if by_ and by_ == (r.get("matters_by") or "passages") else "",
                              e(str(rr.get("key") or "none"), quote=True), e(str(rr.get("verdict") or "")),
                              e(str(rr.get("why") or ""))) for lbl, rr, by_ in rules)
        if r.get("edition_note"):
            verdict += '<div class="wfed">Edition: %s</div>' % e(str(r["edition_note"]))
        if r.get("vision_pages"):
            verdict += '<div class="wfwhy">Pages to read: %s</div>' % e(", ".join(
                "%s%s" % (p.get("page"), " (has vision)" if p.get("has_vision") else "") for p in r["vision_pages"]))
        if r.get("vision_command"):
            verdict += '<div class="wfcmd">%s</div><div class="wfwhy">about $%.2f of vision</div>' % (
                e(str(r["vision_command"])), float(r.get("vision_usd") or 0))
        exs = r.get("examples") or []
        if exs:
            lis = "".join('<li>%s, page %s, %s: %s</li>' % (
                e(str(x.get("ref"))), e(str(x.get("page"))), e(str(x.get("class"))), "; ".join(
                    "%s &rarr; %s%s" % (e(ev.get("witness") or "(nothing)"), e(ev.get("first") or "(nothing)"),
                                        (" / Tesseract " + e(ev["second"] or "(nothing)")) if "second" in ev else "")
                    for ev in (x.get("events") or [])[:3])) for x in exs[:12])
            verdict += ('<details class="wfex"><summary>What differs (%d shown: the witness &rarr; the scan)</summary>'
                        '<ul>%s</ul></details>' % (min(12, len(exs)), lis))
        ck = r.get("confirmed")
        conf = ('<span class="wfok">%s</span><br><span class="wfnum">%s</span>' % (
            e(_WF_LABEL.get(ck, ck)), e(str(r.get("confirmed_at") or "").replace("T", " ")[:16]))) if ck else \
            '<span class="muted">not yet</span>'
        if ck and r.get("confirmed_measured_key") and r.get("confirmed_measured_key") != key:
            conf += '<div class="wfwarn">measured since: %s</div>' % e(_WF_LABEL.get(key, key))
        if ck and ck != key:
            conf += '<div class="wfwarn">your call against the measure</div>'
        btns, cmds = "", []
        for k2, lbl in (("adopt", "Confirm adopt"), ("scan", "Confirm scan")):
            if ck != k2:
                btns += ('<button class="tr-rest wfbtn" data-doc="%s" onclick="wfConfirm(this.dataset.doc,&#39;%s&#39;,0,'
                         'this)">%s</button>' % (d, k2, lbl))
                cmds.append("python scripts\\witness_first.py --confirm %s --as %s" % (doc, k2))
        if ck:
            btns += ('<button class="tr-rest wfbtn" data-doc="%s" onclick="wfConfirm(this.dataset.doc,&#39;&#39;,1,this)">'
                     'Undo</button>' % d)
            cmds.append("python scripts\\witness_first.py --unconfirm %s" % doc)
        if r.get("confirm"):
            cmds.insert(0, str(r["confirm"]) + "   (what differs, free)")
        trs += ('<tr><td><a href="/repair/%s">%s</a><br><span class="muted">%s</span>%s</td><td>%s</td><td>%s</td>'
                '<td>%s</td><td>%s</td><td>%s%s</td></tr>'   # DESK_READ_2026_12_12: the scan and its witness, to read
                % (d, e(doc), e(str(r.get("witness") or "")),
                   _rd_pair_links(e, ("Read the scan", doc), ("Read the witness", str(r.get("witness") or ""))),
                   covh, diff, verdict, conf, btns,
                   "".join('<div class="wfcmd">%s</div>' % e(c) for c in cmds)))
    return trs, tally


def _wf_page(res, head, trs, tally, e):
    """WITNESS_FIRST_2026_12_11: the page around the table."""
    chips = "".join('<span>%s <b>%d</b></span>' % (e(lbl), tally[k]) for k, lbl in
                    (("adopt", "adopt"), ("scan", "the scan stays"), ("unsure", "unsure"), ("none", "nothing to compare"),
                     ("confirmed", "confirmed")) if tally.get(k))
    legend = ('<span class="wfnum"><i class="s-same" style="display:inline-block;width:9px;height:9px"></i> same '
              '<i class="s-spelling" style="display:inline-block;width:9px;height:9px"></i> spelling only '
              '<i class="s-matters" style="display:inline-block;width:9px;height:9px"></i> matters '
              '<i class="s-unsure" style="display:inline-block;width:9px;height:9px"></i> unsure</span>')
    body = ('<div class="srcpage"><p class="wfintro">Each e-text witness against its scan, for the translation: whether '
            'the witness says what the scan says. %s</p><div class="wfchips">%s</div>%s'
            '<div class="repairbar" id="rp-corpus" style="margin-top:10px"><button class="tr-rest rp" data-doc="corpus" '
            'onclick="repairStep(this.dataset.doc,&#39;witness_first&#39;,this)">Measure again (free, read-only; a minute '
            'or two)</button><span class="wfcmd" style="margin-left:8px">python scripts\\witness_first.py</span>'
            '<div class="rpout"></div></div><div class="srcwrap" style="margin-top:12px"><table class="srct"><thead><tr>'
            '<th>Text</th><th>The witness has</th><th>How the paired passages differ</th><th>Verdicts</th>'
            '<th>Confirmed</th><th></th></tr></thead><tbody>%s</tbody></table></div>%s</div>'
            % (head, chips, legend, trs, "" if trs else '<p class="srcnone">No witness measured yet.</p>'))
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>The e-text first</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
.srcnone{color:var(--muted);font-size:12px;margin:10px 0}
""" + _REPAIR_CSS + _SOURCES_CSS + _WF_CSS + """
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><a href="/sources">Sources &amp; repairs</a><a href="/path">The path</a><a href="/benchmarks">Benchmarks</a><a href="/batches" title="DESK_BATCHES_2026_12_11: the batches, the plan and the Claude credit">Batches and the credit</a><h1>The e-text first</h1></header>
""" + body + """
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
""" + _REPAIR_JS + _WF_JS + """
</script>
</body></html>""")


_WF_DOC = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]{0,199}")   # WITNESS_FIRST_2026_12_11: a code, whole, no leading -


def _wf_same_origin() -> bool:
    """WITNESS_FIRST_2026_12_11: a request from this desk's own page: addressed to this machine by its loopback name and
    the port it serves (not a name that resolves here: DNS rebinding), its Origin (when sent) this host, and the browser
    not calling it cross-site."""
    port = str(request.environ.get("SERVER_PORT") or "")
    names = ("127.0.0.1", "localhost", "[::1]")
    hosts = {n + ":" + port for n in names} | (set(names) if port in ("", "80") else set())
    if (request.host or "").lower() not in hosts:
        return False
    o = request.headers.get("Origin")
    if o:
        from urllib.parse import urlparse
        if urlparse(o).netloc != request.host:
            return False
    return request.headers.get("Sec-Fetch-Site") in (None, "", "same-origin", "none")


@app.post("/api/witness-first/confirm")
def api_witness_first_confirm():
    """WITNESS_FIRST_2026_12_11: confirm (or undo) one line of /witness-first: witness_first.py --confirm <doc>
    [--as adopt|scan] or --unconfirm <doc>, as a desk job (kind repair, mode witness_confirm). Local only; a JSON
    body (a form elsewhere cannot send one, and without CORS no other page can) from this desk's own page; refused
    while another witness-first job (a measure or a confirmation) is running or waiting. undo is true only as true, 1,
    "1", "true" or "yes"; with undo, as is ignored."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "local only"}), 403
    if not request.is_json or not _wf_same_origin():
        return jsonify({"error": "a JSON request from this desk's own page only"}), 403
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    doc = data.get("doc")
    if not isinstance(doc, str) or not _WF_DOC.fullmatch(doc):
        return jsonify({"error": "invalid or missing doc"}), 400
    as_, undo = data.get("as") or "", data.get("undo") in (True, 1, "1", "true", "yes")
    if not isinstance(as_, str):
        return jsonify({"error": "as must be adopt or scan"}), 400
    if as_ not in ("", "adopt", "scan"):
        return jsonify({"error": "as must be adopt or scan"}), 400
    with JOBS_LOCK:
        busy = [j.mode for j in JOBS.values() if j.ok is None and j.mode in ("witness_first", "witness_confirm")]
    if busy:
        return jsonify({"error": "another witness-first job is running (%s): try again when it ends" % busy[0]}), 409
    argv = [script("witness_first.py"), "--unconfirm" if undo else "--confirm", doc, "--from-dashboard"]
    if as_ and not undo:
        argv += ["--as", as_]
    return jsonify({"job": launch("repair", doc, py(*argv), mode="witness_confirm"), "kind": "repair",
                    "step": "witness_confirm"})


# DESK_BATCHES_2026_12_11 ------------------------------------------------------------------------------------------
# /batches: the English of the e-text witnesses by the Batch API (scripts/witness_batch.py), read only. The Claude
# credit (claude_engine.credit, as the desk's other pages read it), the ledger data/witness_batches.jsonl (open,
# pending, collected, abandoned, failed; the estimate beside the metered spend), the last plan (witness_batch.py
# --all-adopted, free: no model is called, though it may write its data/elsewhere/ caches; run as a desk job by "Plan
# again" and kept in data/witness_batch_plan.json with its time) and, for each witness, the next command as a line to
# copy. No button sends or collects anything: the paid steps stay on the command line. The dashboard's rows also carry
# each text's e-text chip (_bt_etext_rows).
BATCH_LEDGER_FILE = ROOT / "data" / "witness_batches.jsonl"     # written by witness_batch.py only
BATCH_PLAN_FILE = ROOT / "data" / "witness_batch_plan.json"     # the last "Plan again", written by this dashboard
WITNESS_CONFIRMED_FILE = ROOT / "data" / "witness_confirmed.jsonl"   # written by witness_first.py --confirm
_BT_RESERVE = 15.0        # witness_batch.RESERVE_USD: kept back from the credit (the tests compare them)
_BT_DAYS = 2              # witness_batch.BATCH_DAYS: no batch within this many days of the credit's end
_BT_STALE_H = 12          # a plan older than this is said to be old
_BT_SHORT = {"adopt": "adopt", "scan": "scan stays", "unsure": "unsure", "none": "nothing to compare"}
_BT_STATES = ("pending", "open", "failed", "collected", "abandoned")
_BT_ETEXT = {"key": None, "res": {}}
_BT_SEND = re.compile(r"^  (\S+)\s+send\s+(\d+)\s+\$\s*([0-9.]+) batch, at most \$([0-9.]+) \(sync \$([0-9.]+)[^)]*\)"
                      r"  English (\d+) of (\d+)(.*)$")
_BT_REF = re.compile(r"^  (\S+)\s+REFUSED  (.*)$")
_BT_ELSE = re.compile(r"^\d+ already in English in \S+ \(pages? [^)]*\): left out"   # TRANSLATED_ELSEWHERE_2026_12_11
                      r"(?: \(\d+ of them inside translated spans\))?$")
_BT_CMD = re.compile(r"python scripts\\[A-Za-z0-9_]+\.py(?: (?:--?[A-Za-z][A-Za-z0-9_-]*|[A-Za-z0-9_.\-]+))*")


def _bt_num(v) -> float:
    try:
        x = float(v)
        return x if x == x and abs(x) < 1e9 else 0.0
    except (TypeError, ValueError):
        return 0.0


def _bt_int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        return 0


def _bt_jsonl(path) -> tuple:
    """DESK_BATCHES_2026_12_11: (the dict lines of a JSONL file, the lines that are not); ([], 0) when it is missing or
    cannot be read."""
    out, bad = [], 0
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out, 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            r = None
        if isinstance(r, dict):
            out.append(r)
        else:
            bad += 1
    return out, bad


def _bt_witnesses() -> dict:
    """DESK_BATCHES_2026_12_11: {witness: {"scan", "site"}} of data/witnesses.jsonl, in its order (as
    witness_batch.witnesses reads it; a witness's name has __w_)."""
    out = {}
    for r in _bt_jsonl(WITNESSES_LOG)[0]:
        w, d = str(r.get("witness") or ""), str(r.get("doc") or "")
        if not (w and d and "__w_" in w):
            continue
        if w not in out:
            out[w] = {"scan": d, "site": str(r.get("site") or "")}
        elif not out[w]["site"] and r.get("site"):
            out[w]["site"] = str(r.get("site"))
    return out


def _bt_confirmed() -> dict:
    """DESK_BATCHES_2026_12_11: {scan: {"key", "witness", "at"}}, the latest line of each scan in
    data/witness_confirmed.jsonl (witness_first.py --confirm appends; a key other than adopt or scan is undone)."""
    out = {}
    for r in _bt_jsonl(WITNESS_CONFIRMED_FILE)[0]:
        if r.get("doc"):
            out[str(r["doc"])] = {"key": r.get("key") if r.get("key") in ("adopt", "scan") else "",
                                  "witness": str(r.get("witness") or ""), "at": str(r.get("at") or "")}
    return out


def _bt_conf_key(cf: dict, scan: str, wit: str) -> str:
    """The confirmed key of this witness, as witness_batch.confirmed_key reads it: its scan's latest line, when that
    line names this witness."""
    c = cf.get(scan) or {}
    return (c.get("key") or "") if c.get("witness") == wit else ""


def _bt_measured() -> tuple:
    """DESK_BATCHES_2026_12_11: ({witness: measured key}, as_of) of data/witness_decisions.json; ({}, "") when it is
    missing or not as witness_first.py writes it."""
    try:
        res = json.loads(WITNESS_FIRST_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, ""
    if not isinstance(res, dict) or not isinstance(res.get("texts"), list):
        return {}, ""
    out = {}
    for t in res["texts"]:
        if isinstance(t, dict) and t.get("witness"):
            out[str(t["witness"])] = str(t.get("key") or "")
    return out, str(res.get("as_of") or "")


def _bt_etext_rows() -> dict:
    """DESK_BATCHES_2026_12_11: {doc: its e-text chip} for the dashboard's rows (/api/status): a scan with a witness
    {"role": "scan", "witness", "site", "measured", "confirmed"}, a witness {"role": "witness", "scan", "site"}. Read
    again only when one of the three files changes; {} on any error (the rows are never stopped by it)."""
    try:
        key = []
        for p in (WITNESSES_LOG, WITNESS_FIRST_FILE, WITNESS_CONFIRMED_FILE):
            try:
                st = p.stat()
                key.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                key.append((str(p), None))
        key = tuple(key)
        if _BT_ETEXT["key"] == key:
            return _BT_ETEXT["res"]
        wl, (mk, _a), cf = _bt_witnesses(), _bt_measured(), _bt_confirmed()
        res = {}
        for w, i in wl.items():
            res[w] = {"role": "witness", "scan": i["scan"], "site": i["site"]}
        for w, i in wl.items():
            if i["scan"] not in res:   # the first witness of a scan (a witness is never a scan here)
                res[i["scan"]] = {"role": "scan", "witness": w, "site": i["site"], "measured": mk.get(w, ""),
                                  "confirmed": _bt_conf_key(cf, i["scan"], w)}
        _BT_ETEXT.update(key=key, res=res)
        return res
    except Exception:
        return {}


def _bt_ledger(recs: list) -> list:
    """DESK_BATCHES_2026_12_11: one row a submission, as witness_batch.py's open_batches and pending read the ledger:
    {"state": pending | open | failed | collected | abandoned, "doc", "batch_id", "set", "n", "est", "spent",
    "written", "at", "error"}, in the ledger's order. pending: a "submitting" line whose batch id was never recorded;
    open: sent and neither collected nor abandoned."""
    rows, by_set, by_batch = [], {}, {}

    def new(r, state):
        row = {"state": state, "doc": str(r.get("doc") or ""), "batch_id": str(r.get("batch_id") or ""),
               "set": str(r.get("set") or ""), "n": _bt_int(r.get("n")), "est": _bt_num(r.get("est_usd")),
               "spent": None, "written": None, "at": str(r.get("at") or r.get("submitted_at") or ""), "error": ""}
        rows.append(row)
        if row["set"]:
            by_set[row["set"]] = row
        if row["batch_id"]:
            by_batch[row["batch_id"]] = row
        return row

    for r in recs:
        ev, s, b = r.get("event"), str(r.get("set") or ""), str(r.get("batch_id") or "")
        if ev == "submitting":
            new(r, "pending")
        elif ev == "submitted":
            row = by_set.get(s) if s else None
            if row is None or row["state"] != "pending":
                row = new(r, "open")
            row.update(state="open", batch_id=b, at=str(r.get("submitted_at") or r.get("at") or row["at"]))
            if b:
                by_batch[b] = row
        elif ev == "failed":
            row = by_set.get(s) if s else None
            if row is None or row["state"] != "pending":
                row = new(r, "failed")
            row.update(state="failed", error=str(r.get("error") or "")[:300])
        elif ev == "collected":
            row = by_batch.get(b) if b else None
            if row is None:
                row = new(r, "collected")
            cn = r.get("counts") if isinstance(r.get("counts"), dict) else {}
            row.update(state="collected", spent=_bt_num(r.get("spent_usd")), written=_bt_int(cn.get("written")),
                       at=str(r.get("at") or row["at"]))
        elif ev == "abandoned":
            row = (by_batch.get(b) if b else None) or (by_set.get(s) if s else None)
            if row is None:
                row = new(r, "abandoned")
                row["est"] = _bt_num(r.get("frees_usd"))
            elif row["state"] in ("open", "pending"):
                row.update(state="abandoned")
    return rows


def _bt_credit() -> tuple:
    """DESK_BATCHES_2026_12_11: (claude_engine.credit of the desk's database opened read-only, or None; the error)."""
    dbp = pathlib.Path(DESK_DB)
    if not dbp.exists():
        return None, "the database is not here (%s)" % dbp
    try:
        import datetime as _dt
        import claude_engine as _ce
        _credit_env_fresh()   # DESK_FRESH_2026_11_11: the credit as .env has it now
        con = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            c = _ce.credit(con)
        finally:
            con.close()
        c["line"] = _ce.credit_line(c)
        c["today"] = (_ce.test_today() or _dt.date.today()).isoformat()
        return c, ""
    except Exception as ex:
        return None, str(ex)[:200]


def _bt_plan() -> dict:
    """DESK_BATCHES_2026_12_11: the last plan Plan again kept ({"as_of", "out", "rc"}); {} when there is none or it is
    not as this dashboard writes it."""
    try:
        p = json.loads(BATCH_PLAN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(p, dict) or not isinstance(p.get("out"), str) or not isinstance(p.get("as_of") or "", str):
        return {}
    return p


def _bt_keep_plan(job) -> None:
    """DESK_BATCHES_2026_12_11: Plan again's output kept for /batches (data/witness_batch_plan.json, with its time);
    written whole or not at all; never raises."""
    try:
        import datetime as _dt
        BATCH_PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = BATCH_PLAN_FILE.with_name(BATCH_PLAN_FILE.name + ".tmp")
        tmp.write_text(json.dumps({"as_of": _dt.datetime.now().isoformat(timespec="seconds"), "rc": job.rc,
                                   "out": (job.out or "")[-60000:], "mark": "DESK_BATCHES_2026_12_11"},
                                  ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, BATCH_PLAN_FILE)
    except Exception:
        pass


def _bt_plan_rows(out: str) -> tuple:
    """DESK_BATCHES_2026_12_11: ({witness: its plan line}, [the VERDICT, NEXT and ALSO lines]) of witness_batch.py's
    plan as it prints it: {"send", "batch", "worst", "sync", "have", "of", "why", "warn", "elsewhere"} or {"refused"},
    or {"unreadable": the line} when its figures do not read (that row only; the others as they are). "elsewhere":
    the lines "N already in English in DOC (pages a-b): left out", with "(k of them inside translated spans)" when
    there are (TRANSLATED_ELSEWHERE_2026_12_11); "warn": the WARNING lines under it (the map not found, a witness not
    confirmed by you and sent by the passage rule, --force-undecided)."""
    rows, tail, last = {}, [], None
    for line in (out or "").splitlines():
        m = _BT_SEND.match(line)
        if m:
            try:
                last = rows[m.group(1)] = {"send": int(m.group(2)), "batch": float(m.group(3)),
                                           "worst": float(m.group(4)), "sync": float(m.group(5)),
                                           "have": int(m.group(6)), "of": int(m.group(7)),
                                           "more": m.group(8).strip("; "), "why": "", "warn": "", "elsewhere": []}
            except ValueError:
                rows[m.group(1)], last = {"unreadable": line.strip()}, None
            continue
        m = _BT_REF.match(line)
        if m:
            rows[m.group(1)], last = {"refused": m.group(2).strip()}, None
            continue
        t = line.strip()
        if line.startswith(("VERDICT: ", "NEXT: ", "ALSO: ")):
            tail.append(t)
            last = None
        elif last is not None and t.startswith("WARNING") and line.startswith("  "):
            last["warn"] = (last["warn"] + " " + t).strip()
        elif last is not None and line.startswith(" " * 20) and t and _BT_ELSE.match(t):
            last["elsewhere"].append(t)
        elif last is not None and line.startswith(" " * 20) and t and not last["why"]:
            last["why"] = t
    return rows, tail


def _bt_backup_cmd() -> str:
    import datetime as _dt
    return ('python scripts\\db_backup.py "data\\context.db" "D:\\backups\\context_pre_witnessbatch_%s.db"'
            % _dt.date.today().strftime("%Y%m%d"))


def _bt_next(w: str, scan: str, pr, led: list, ck: str, mk: str) -> list:
    """DESK_BATCHES_2026_12_11: [(command, what it does)] for one witness, the first the one to run next."""
    st = {r["state"] for r in led}
    if "pending" in st:
        return [("python scripts\\witness_batch.py --status", "a submission's batch id was not recorded: settle it first "
                 "(it may have been made at Anthropic)")]
    if "open" in st:
        return [("python scripts\\witness_batch.py --status", "has its batch ended? (most end within an hour)"),
                (_bt_backup_cmd(), "a backup first"),
                ("python scripts\\witness_batch.py --collect --yes", "writes its English (free: it was paid when sent)")]
    if pr and "send" in pr:
        if not pr["send"]:
            return [("python scripts\\witness_batch.py --doc %s" % w, "nothing left to send: its plan again (free)")]
        import math as _math
        usd = max(1, int(_math.ceil(pr["worst"] * 1.1)))
        trial = pr["worst"] * min(50, pr["send"]) / pr["send"]
        fu = " --force-undecided" if "--force-undecided" in pr.get("warn", "") else ""
        return [("python scripts\\witness_batch.py --doc %s%s --submit --usd %d" % (w, fu, usd),
                 "what would be sent (free, nothing sent)"),
                ("python scripts\\witness_batch.py --doc %s --limit 50%s --submit --usd %d --yes"
                 % (w, fu, max(1, int(_math.ceil(trial * 1.1)))), "a trial of 50 passages (paid: at most $%.2f)" % trial),
                ("python scripts\\witness_batch.py --doc %s%s --submit --usd %d --yes" % (w, fu, usd),
                 "sends it all (paid: at most $%.2f)" % pr["worst"])]
    if pr and pr.get("unreadable"):
        return [("python scripts\\witness_batch.py --doc %s" % w, "its plan again (free): its line could not be read")]
    if pr and pr.get("refused"):
        cmds = [(c, "from its plan") for c in _BT_CMD.findall(pr["refused"])]
        one = "python scripts\\witness_batch.py --doc %s" % w
        if one not in [c for c, _w in cmds]:   # TRANSLATED_ELSEWHERE_2026_12_11: --doc plans its gap passages alone
            cmds.append((one, "its plan alone (free): --doc may send the passages with no English elsewhere on the desk, "
                              "without your adopt"))
        return cmds
    if ck == "adopt":
        return [("python scripts\\witness_batch.py --doc %s" % w, "its plan (free)")]
    if ck == "scan":
        return []
    return [("python scripts\\witness_first.py --doc %s --show 20" % scan, "what differs (free)"),
            ("python scripts\\witness_first.py --confirm %s --as adopt" % w, "adopt it, if it reads well (or on "
             "/witness-first)")]


def _bt_local_host() -> bool:
    """DESK_BATCHES_2026_12_11: this desk addressed by its loopback name and the port it serves (the Host rule of
    _wf_same_origin, for a page: a link from elsewhere may open it)."""
    port = str(request.environ.get("SERVER_PORT") or "")
    names = ("127.0.0.1", "localhost", "[::1]")
    hosts = {n + ":" + port for n in names} | (set(names) if port in ("", "80") else set())
    return request.remote_addr in ("127.0.0.1", "::1") and (request.host or "").lower() in hosts


_BT_CSS = (".bt{max-width:1180px;margin:0 auto;padding:20px 16px 60px}.bt h2{font-size:14px;color:var(--gold);"
           "margin:22px 0 8px;font-weight:700}.btbox{background:var(--card);border:1px solid var(--border);border-radius:8px;"
           "padding:12px 14px;font-size:12.5px;line-height:1.6}.btbox b{color:var(--cream)}.btwarn{color:#e6c27a}"
           ".btbad{color:#e8a3a3}.btgood{color:#9fd8b5}.btcopy{font-family:ui-monospace,Consolas,monospace;font-size:11px;"
           "color:#9ec3ff;background:#0f1420;border:1px solid #23304a;border-radius:5px;padding:3px 7px;margin:3px 0;"
           "display:block;user-select:all;-webkit-user-select:all;word-break:break-all;cursor:text}.btnote{color:var(--muted);"
           "font-size:11px}.btst{display:inline-block;border-radius:5px;padding:1px 7px;font-size:11px;border:1px solid "
           "var(--border)}.btst[data-s=open]{border-color:#3d4f6b;color:#a9c2e6}.btst[data-s=pending]{border-color:#7a3a3a;"
           "color:#e8a3a3}.btst[data-s=collected]{border-color:#2f6b4a;color:#9fd8b5}.btst[data-s=failed]{color:#e8a3a3}"
           ".btst[data-s=abandoned]{color:var(--muted)}pre.btout{white-space:pre-wrap;font-size:11px;color:var(--muted);"
           "max-height:420px;overflow:auto;background:var(--card);border:1px solid var(--border);border-radius:6px;padding:8px;"
           "margin-top:6px}")

_BT_JS = r"""/* DESK_BATCHES_2026_12_11: Plan again: witness_batch.py --all-adopted (free, no model called) as a desk job */
async function btPlan(btn){
  var out = document.getElementById('btplanout');
  var orig = btn.textContent; btn.disabled = true; btn.textContent = 'planning (free)...';
  try{
    var r = await fetch('/api/batches/plan', {method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({all_adopted: true})});
    var d = await r.json();
    if (!d.job){ out.textContent = 'Not started: ' + (d.error || 'unknown'); btn.disabled = false; btn.textContent = orig; return; }
    for (var n = 0; n < 600; n++){
      await new Promise(function(ok){ setTimeout(ok, 1000); });
      var j = await (await fetch('/api/job/' + encodeURIComponent(d.job))).json();
      out.textContent = ((j.out || '') + (j.err ? String.fromCharCode(10) + j.err : '')).slice(-4000);
      if (j.error || j.state === 'done'){
        if (j.ok) setTimeout(function(){ location.reload(); }, 1500);
        else { btn.disabled = false; btn.textContent = orig; }
        return;
      }
    }
  }catch(e){ out.textContent = 'Request failed: ' + e; }
  btn.disabled = false; btn.textContent = orig;
}"""


@app.get("/batches")
def batches_page():
    """DESK_BATCHES_2026_12_11: the English of the e-text witnesses by the Batch API, read only: the Claude credit, the
    ledger (data/witness_batches.jsonl), the last plan and each witness's next command, to copy. Local only, by the
    desk's own name and port. A file missing or malformed is said so, never raised."""
    import html as _html
    e = lambda s: _html.escape(str(s), quote=True)
    if not _bt_local_host():
        return Response("local only: open it at http://127.0.0.1:5057/batches", status=403, mimetype="text/plain")
    try:
        body = _bt_body(e)
    except Exception as ex:   # the page never fails whole: what could not be read is said
        body = '<div class="bt"><p class="btbad">This page could not be drawn: %s</p></div>' % e(
            "%s: %s" % (type(ex).__name__, str(ex)[:300]))
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Batches and the credit</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
""" + _SOURCES_CSS + _WF_CSS + _BT_CSS + """
</style></head><body>
<header><a href="/">Dashboard</a><a href="/library">Library</a><a href="/witness-first">The e-text first</a><a href="/sources">Sources &amp; repairs</a><a href="/path">The path</a><h1>Batches and the credit</h1></header>
""" + body + """
<script>
""" + _BT_JS + """
</script>
</body></html>""")


_BT_ROWS_END = ('<div class="srcwrap" style="margin-top:10px"><table class="srct"><thead><tr><th>Witness</th>'
                '<th>Confirmed (<a href="/witness-first">the e-text first</a>)</th><th>The last plan</th><th>Batches</th>'
                '<th>Next, to copy</th></tr></thead><tbody>%s</tbody></table></div>')
_BT_NO_WITNESS = '<tr><td colspan="5" class="muted">No e-text witness (data\\witnesses.jsonl lists none).</td></tr>'


def _bt_row(e, quote, usd, w: str, i: dict, pr, cf: dict, mk: dict, led: list) -> str:
    """DESK_BATCHES_2026_12_11: one witness's row: what you confirmed, what was measured, its line in the last plan
    (with what is left out as in English elsewhere, and its warnings), its batches and the next commands."""
    scan = i["scan"]
    ck, m = _bt_conf_key(cf, scan, w), mk.get(w, "")
    lr = [r for r in led if r["doc"] == w]
    if pr and "send" in pr:
        pl = ('<b>send %d</b> passages: about %s, at most %s (synchronous %s)<br><span class="wfnum">English %d of %d'
              '%s</span>%s%s%s' % (pr["send"], usd(pr["batch"]), usd(pr["worst"]), usd(pr["sync"]), pr["have"],
                                   pr["of"], ("; " + e(pr["more"])) if pr["more"] else "",
                                   ('<div class="wfwhy">%s</div>' % e(pr["why"])) if pr["why"] else "",
                                   "".join('<div class="wfwhy">%s</div>' % e(x) for x in pr.get("elsewhere") or []),
                                   ('<div class="btwarn">%s</div>' % e(pr["warn"])) if pr["warn"] else ""))
    elif pr and pr.get("unreadable"):
        pl = ('<span class="btbad">its line in the plan could not be read</span><div class="wfwhy">%s</div>'
              % e(pr["unreadable"]))
    elif pr:
        pl = '<span class="btbad">refused</span><div class="wfwhy">%s</div>' % e(pr["refused"])
    else:
        pl = '<span class="muted">not in the last plan</span>'
    ls = ", ".join("%s %s" % (r["state"], r["batch_id"] or r["set"]) for r in lr) or "-"
    nx = "".join('<span class="btcopy">%s</span><span class="btnote">%s</span>' % (e(cmd), e(why))
                 for cmd, why in _bt_next(w, scan, pr, lr, ck, m))
    return ('<tr><td><a href="/repair/%s">%s</a><br><span class="muted">the e-text of %s (%s)</span>%s</td>'
            '<td>%s<br><span class="wfnum">measured: %s</span></td><td>%s</td><td><span class="wfnum">%s</span></td>'
            '<td>%s</td></tr>' % (
                e(quote(w, safe="")), e(w), e(scan), e(i["site"] or "e-text"),
                _rd_pair_links(e, ("Read the witness", w), ("Read its scan", scan)),   # DESK_READ_2026_12_12
                ('<span class="wfok">%s</span>' % e(_BT_SHORT.get(ck, ck))) if ck else '<span class="muted">not '
                'confirmed</span>', e(_BT_SHORT.get(m, m) or "not measured"), pl, e(ls),
                nx or '<span class="muted">nothing: the scan stays the base</span>'))


def _bt_led_row(e, usd, r: dict) -> str:
    """DESK_BATCHES_2026_12_11: one submission's row of the ledger."""
    return ('<tr><td><span class="btst" data-s="%s">%s</span></td><td>%s</td><td><span class="wfnum">%s</span>'
            '<br><span class="btnote">set %s</span></td><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s%s</td>'
            '</tr>' % (e(r["state"]), e(r["state"]), e(r["doc"]), e(r["batch_id"] or "(no batch id)"),
                       e(r["set"] or "-"), r["n"], usd(r["est"]), usd(r["spent"]) if r["spent"] is not None else "-",
                       r["written"] if r["written"] is not None else "-", e(r["at"].replace("T", " ")[:16]),
                       ('<div class="btbad">%s</div>' % e(r["error"])) if r["error"] else ""))


def _bt_out_html(e, out: str) -> tuple:
    """DESK_BATCHES_2026_12_11: the last plan's whole text, escaped, its WARNING and REFUSE lines marked; (html, how
    many marked)."""
    lines, n = [], 0
    for ln in (out or "").splitlines():
        t = ln.lstrip()
        if t.startswith(("WARNING", "REFUSE")):
            n += 1
            lines.append('<span class="%s">%s</span>' % ("btbad" if t.startswith("REFUSE") else "btwarn", e(ln)))
        else:
            lines.append(e(ln))
    return "\n".join(lines), n


def _bt_body(e) -> str:
    """DESK_BATCHES_2026_12_11: the page's body."""
    import datetime as _dt
    from urllib.parse import quote
    usd = lambda x: "$%.2f" % _bt_num(x)
    h = ['<div class="bt"><p class="wfintro">The English of the e-text witnesses (a text code with <b>__w_</b>) by '
         'Claude Sonnet through the Message Batches API: half the price of a call, the answers within 24 hours, '
         'English only. This page reads and sends nothing. The paid steps (<b>--submit ... --yes</b>, '
         '<b>--collect --yes</b>) stay on the command line: each line below is a PowerShell command to copy, from the '
         'repository&#39;s folder. <b>--all-adopted</b> sends only the witnesses you confirmed "adopt" on '
         '<a href="/witness-first" style="color:var(--gold)">the e-text first</a> (or released). <b>--doc</b> '
         '&lt;witness&gt; plans one witness: with one translation per passage (TRANSLATED_ELSEWHERE_2026_12_11) it '
         'may send, without your "adopt", only its passages that have no English yet; those already in English '
         'elsewhere on the desk, or inside a span already translated, are left out, and its plan says how many and '
         'where.</p>']
    # the credit
    c, cerr = _bt_credit()
    recs, bad = _bt_jsonl(BATCH_LEDGER_FILE)
    led = _bt_ledger(recs)
    committed = sum(r["est"] for r in led if r["state"] in ("open", "pending"))
    h.append("<h2>The Claude credit</h2><div class=\"btbox\">")
    if c:
        room = _bt_num(c.get("left")) - committed - _BT_RESERVE
        try:
            exp = _dt.date.fromisoformat(str(c.get("expires"))[:10])
            days = (exp - _dt.date.fromisoformat(str(c.get("today") or _dt.date.today().isoformat()))).days
            last = (exp - _dt.timedelta(days=_BT_DAYS)).isoformat()
        except ValueError:
            days, last = None, "?"
        h.append("<div>%s</div>" % e(c.get("line") or ""))
        h.append("<div>Sent and not collected (estimated, at most): <b>%s</b>; kept back: <b>%s</b>; room for a new "
                 "batch: <b class=\"%s\">%s</b></div>" % (usd(committed), usd(_BT_RESERVE),
                                                        "btgood" if room > 0 else "btbad", usd(room)))
        if c.get("expired"):
            h.append('<div class="btbad">The credit has expired: nothing is sent.</div>')
        elif days is not None:
            h.append('<div class="%s">%d day(s) to its end (%s): a batch may take 24 hours, so none is sent within %d '
                     'days of it; the last submission by %s.</div>' % ("btwarn" if days <= 7 else "btnote", days,
                                                                       e(c.get("expires")), _BT_DAYS, e(last)))
    else:
        h.append('<div class="btbad">The credit cannot be read here: %s</div>' % e(cerr))
    h.append('<span class="btcopy">python scripts\\claude_engine.py --credit</span></div>')
    # the ledger
    h.append("<h2>The batches (data\\witness_batches.jsonl)</h2>")
    tally = {}
    for r in led:
        tally[r["state"]] = tally.get(r["state"], 0) + 1
    col = [r for r in led if r["state"] == "collected"]
    est_c, spent_c = sum(r["est"] for r in col), sum(_bt_num(r["spent"]) for r in col)
    wrote = sum(_bt_int(r["written"]) for r in col)
    if not BATCH_LEDGER_FILE.exists():
        h.append('<div class="btbox">No batch sent yet: the ledger is not there. The first, a trial of 50 passages, '
                 'is offered on a witness&#39;s line below once the plan lets it be sent.</div>')
    else:
        h.append('<div class="wfchips">%s</div>' % "".join('<span>%s <b>%d</b></span>' % (e(s), tally[s])
                                                          for s in _BT_STATES if tally.get(s)))
        h.append('<div class="btbox">Collected: estimated at most <b>%s</b>, metered <b>%s</b> (%d passages written)%s.'
                 ' Open and pending: at most <b>%s</b>.%s</div>' % (
                     usd(est_c), usd(spent_c), wrote,
                     ("; the meter at %.0f%% of the estimate" % (100.0 * spent_c / est_c)) if est_c > 0 else "",
                     usd(committed), (' <span class="btwarn">%d line(s) of the ledger could not be read and are left '
                                      'out.</span>' % bad) if bad else ""))
        trs = ""
        for r in reversed(led):
            try:
                trs += _bt_led_row(e, usd, r)
            except Exception as ex:   # that row only: the others as they are
                trs += '<tr><td colspan="8" class="btbad">A line of the ledger could not be shown: %s</td></tr>' % e(
                    "%s: %s" % (type(ex).__name__, str(ex)[:200]))
        h.append('<div class="srcwrap"><table class="srct"><thead><tr><th>State</th><th>Witness</th><th>Batch</th>'
                 '<th>Requests</th><th>Estimate (at most)</th><th>Metered</th><th>Written</th><th>When</th></tr></thead>'
                 '<tbody>%s</tbody></table></div>' % (trs or '<tr><td colspan="8" class="muted">The ledger has no '
                                                           'submission.</td></tr>'))
    # the plan, witness by witness
    plan = _bt_plan()
    prow, tail = _bt_plan_rows(plan.get("out") or "")
    h.append("<h2>The plan, witness by witness</h2><div class=\"btbox\">")
    if plan:
        age = None
        try:
            age = (_dt.datetime.now() - _dt.datetime.fromisoformat(str(plan.get("as_of"))[:19])).total_seconds() / 3600
        except ValueError:
            pass
        h.append("As of <b>%s</b>%s (witness_batch.py --all-adopted, free: no model is called).%s" % (
            e(str(plan.get("as_of") or "?").replace("T", " ")), (" (%.0f h ago)" % age) if age is not None else "",
            (' <span class="btwarn">Older than %d hours: plan again before you send.</span>' % _BT_STALE_H)
            if age is None or age > _BT_STALE_H else ""))
        if not prow and not tail:
            h.append(' <span class="btwarn">The last plan printed no line this page can read: see its output below.'
                     '</span>')
    else:
        h.append("Not planned here yet: press Plan again (free; it reads the database and prices each witness), or "
                 "run it below.")
    h.append('<div class="repairbar" style="margin-top:8px"><button class="tr-rest" onclick="btPlan(this)">Plan again '
             '(free)</button><span class="btcopy">python scripts\\witness_batch.py --all-adopted</span>'
             '<div class="btnote">Plan again calls no model and sends nothing; it writes the last plan '
             '(data\\witness_batch_plan.json) and witness_batch.py may write its caches in data\\elsewhere\\ '
             '(which passages are in English elsewhere; free).</div>'
             '<pre class="btout" id="btplanout"></pre></div></div>')
    wl = _bt_witnesses()
    mk, mas = _bt_measured()
    cf = _bt_confirmed()
    trs = ""
    for w, i in wl.items():
        try:
            trs += _bt_row(e, quote, usd, w, i, prow.get(w), cf, mk, led)
        except Exception as ex:   # that row only: the others as they are
            trs += '<tr><td>%s</td><td colspan="4" class="btbad">This row could not be read: %s</td></tr>' % (
                e(w), e("%s: %s" % (type(ex).__name__, str(ex)[:200])))
    h.append(_BT_ROWS_END % (trs or _BT_NO_WITNESS))
    if mas:
        h.append('<p class="btnote" style="margin-top:6px">Measured on %s (data\\witness_decisions.json).</p>'
                 % e(mas.replace("T", " ")))
    if tail:
        h.append('<div class="btbox" style="margin-top:10px">%s</div>' % "".join(
            "<div>%s</div>" % e(t) for t in tail))
    if plan.get("out"):
        body, nw = _bt_out_html(e, plan["out"])
        h.append('<details class="wfex"%s><summary>The last plan&#39;s whole text%s</summary><pre class="btout">%s</pre>'
                 '</details>' % (" open" if nw else "", (" (%d line(s) with WARNING or REFUSE, marked)" % nw) if nw
                                 else "", body))
    h.append("<h2>The commands, in order</h2><div class=\"btbox\">"
             '<span class="btcopy">python scripts\\witness_batch.py --all-adopted</span><span class="btnote">the plan '
             '(free)</span><span class="btcopy">python scripts\\witness_batch.py --status</span><span class="btnote">the '
             'batches open or pending, and the credit (asks Anthropic, free)</span><span class="btcopy">%s</span>'
             '<span class="btnote">a backup before a collect</span><span class="btcopy">python scripts\\witness_batch.py '
             '--collect</span><span class="btnote">what the ended batches hold (nothing written)</span>'
             '<span class="btcopy">python scripts\\witness_batch.py --collect --yes</span><span class="btnote">their '
             'English written</span></div></div>' % e(_bt_backup_cmd()))
    return "".join(h)


@app.post("/api/batches/plan")
def api_batches_plan():
    """DESK_BATCHES_2026_12_11: Plan again: witness_batch.py --all-adopted (free: no model, nothing sent) as a
    desk job (kind repair, mode batch_plan); its output kept for /batches (_bt_keep_plan). The rules of
    /api/witness-first/confirm: local only, a JSON request from this desk's own page; refused while a plan runs."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "local only"}), 403
    if not request.is_json or not _wf_same_origin():
        return jsonify({"error": "a JSON request from this desk's own page only"}), 403
    with JOBS_LOCK:
        busy = [j.id for j in JOBS.values() if j.ok is None and j.mode == "batch_plan"]
    if busy:
        return jsonify({"error": "a plan is running already: wait for it to end", "running": busy[0]}), 409
    return jsonify({"job": launch("repair", "corpus", py(script("witness_batch.py"), "--all-adopted"),
                                  then=_bt_keep_plan, mode="batch_plan"), "kind": "repair", "step": "batch_plan"})


REDEEM_FILE = ROOT / "data" / "redeem.json"   # REDEEM_2026_10_14: written by scripts/redeem.py
_REDEEM_CACHE = {"key": None, "res": None}
_REDEEM_CLS = {"redeemed": "r-ok", "mostly": "r-mid", "redo": "r-lo", "source": "r-lo", "replaced": "r-mid",
               "withdrawn": "r-off"}


def _redeem() -> dict:
    """REDEEM_2026_10_14: the last count of what of the translation is kept (data/redeem.json), read again only when
    the file changes; {} when there is none."""
    try:
        st = REDEEM_FILE.stat()
        key = (st.st_mtime, st.st_size)
    except OSError:
        return {}
    if _REDEEM_CACHE["key"] != key:
        try:
            _REDEEM_CACHE["res"] = json.loads(REDEEM_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _REDEEM_CACHE["res"] = None
        _REDEEM_CACHE["key"] = key
    return _REDEEM_CACHE["res"] or {}


def _redeem_note(code: str, res: dict) -> str:
    """The Library card's line: how much of this text's English is kept, and what the rest needs."""
    import html as _html
    for t in (res or {}).get("texts") or []:
        if t.get("doc") == code:
            c = t.get("classes") or {}
            tip = ("judged sound %s, vision %s, no debris seen %s, debris %s, judged wrong %s; translation spent %s, of "
                   "it %s on English that cannot be kept as it is (redeem.py, %s)"
                   % (c.get("judged_sound", 0), c.get("vision", 0), c.get("no_debris", 0), c.get("debris", 0),
                      c.get("judged_wrong", 0), "$%.3f" % (t.get("spent") or 0), "$%.3f" % (t.get("at_risk") or 0),
                      str(res.get("at") or "?")[:16].replace("T", " ")))
            return ('<a class="rdm %s" href="/redeem#r-%s" title="%s">%s</a>'
                    % (_REDEEM_CLS.get(t.get("verdict"), "r-mid"), _html.escape(t.get("verdict") or "", quote=True),
                       _html.escape(tip, quote=True), _html.escape(t.get("line") or "")))
    return ""


_REDEEM_CSS = (".rdm{display:block;margin-top:6px;font-family:'Inter',sans-serif;font-size:10.5px;line-height:1.45;"
               "border-left:2px solid;padding:2px 0 2px 7px;text-decoration:none}.rdm:hover{text-decoration:underline}"
               ".rdm.r-ok{color:#7cc497;border-color:#2f6b45}.rdm.r-mid{color:#d9b36a;border-color:#6b5420}"
               ".rdm.r-lo{color:#e09a9a;border-color:#7a2f2f}.rdm.r-off{color:#8a8070;border-color:#3a352b}")


# SCHOLAR_2026_10_14 / HOLD_2026_10_14 -------------------------------------------------------------------------
_PATH_CACHE = {"key": None, "by": {}}
_HOLD_PATHS = {"repair": "repair its scan first", "source": "a better source first", "retire": "it is to be retired"}


def _path_texts() -> Dict[str, dict]:
    """HOLD_2026_10_14: the last chart of the path (data/text_path.json) as {doc: its row}, read again only when the
    file changes; {} when there is none."""
    try:
        st = PATH_FILE.stat()
        key = (str(PATH_FILE), st.st_mtime, st.st_size)
    except OSError:
        return {}
    if _PATH_CACHE["key"] != key:
        try:
            res = json.loads(PATH_FILE.read_text(encoding="utf-8"))
            _PATH_CACHE["by"] = {str(t.get("doc")): t for t in (res.get("texts") or []) if isinstance(t, dict)}
        except (OSError, ValueError, AttributeError):
            _PATH_CACHE["by"] = {}
        _PATH_CACHE["key"] = key
    return _PATH_CACHE["by"]


def _hold_reason(code: str, rec=None, rdm=None) -> str:
    """HOLD_2026_10_14: why the Library does not offer Finish EN and Add Hindi on this text now ('' when it does).
    The register first (withdrawn, set aside); then the path (repair the scan, a better source, retire); for a text
    the path has not charted, the count (redeem.py: to translate again after the repair, a source first). Translating
    now would pay for English made from the same misreading."""
    st = (rec or {}).get("status")
    if st == "withdrawn":
        return "withdrawn from the site: a better source first"
    if st == "set_aside":
        return "set aside: a better scan first"
    p = _path_texts().get(code)
    if p is not None:
        step = p.get("path")
        return ("%s (the path: %s)" % (_HOLD_PATHS[step], p.get("why") or step)) if step in _HOLD_PATHS else ""
    for t in (rdm or {}).get("texts") or []:
        if t.get("doc") == code:
            if t.get("verdict") == "redo":
                return "repair its scan first (less than half of its English can be kept)"
            if t.get("verdict") == "source":
                return "a better source first (its scan is not here)"
            return ""
    return ""


def _hold_note(code: str, reason: str, rec=None) -> str:
    """HOLD_2026_10_14: the card's line for a hold ('' for a text whose register state the card already explains)."""
    import html as _html
    if not reason or (rec or {}).get("status") in ("withdrawn", "set_aside"):
        return ""
    return ('<div class="cardnote state" title="HOLD_2026_10_14: data/text_path.json, data/redeem.json">Finish EN and Add '
            'Hindi are not offered now: %s. <a href="/path" style="color:inherit">The path</a> has the next step; chart '
            'it again there after a repair.</div>' % _html.escape(reason))


# LIBRARY_SCHOLAR_2026_10_16 -----------------------------------------------------------------------------------
# The scholarly English (scripts/scholar_translate.py, the table scholar_translations) on the Library's cards and in
# the reader, beside the working English (passages.translation, which the site shows). Read-only: the working English,
# the site and the scholarly rows are not changed.
_SCHOLAR_COVER = {"key": None, "at": 0.0, "res": {}}
_SCHOLAR_TTL = 120.0   # seconds: counted again at most this often, unless a row or a passage is added
_SCHOLAR_CSS = (".badge.sc{background:#2a1f3a;color:#c3a6e8}"
                ".schl{display:block;margin-top:6px;font-family:'Inter',sans-serif;font-size:10.5px;line-height:1.45;"
                "color:#c3a6e8;border-left:2px solid #5a4380;padding:2px 0 2px 7px}.schl a{color:inherit}"
                ".schl b{color:var(--cream)}")


def _scholar_st():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import scholar_translate as _st
    return _st


def _scholar_cover(con) -> Dict[str, dict]:
    """LIBRARY_SCHOLAR_2026_10_16: {doc: its scholarly English}: "verses" (each verse's latest row, as /scholar/<doc>
    shows it, whose Sanskrit is unchanged), "passed", "flagged", "source_doubt", "accepted" and "rejected" (by a person),
    "stale" (the Sanskrit changed since), "engines" ({engine: verses}), "spent" ($ of all its rows), "last" (the last
    row's time). Counted again when a row or a passage is added, or after _SCHOLAR_TTL; {} when there is no such table
    or on any error (the Library is never stopped by it)."""
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='scholar_translations'").fetchone():
            return {}
        key = tuple(con.execute("SELECT (SELECT MAX(id) FROM scholar_translations), (SELECT COUNT(*) FROM "
                                "scholar_translations), (SELECT MAX(id) FROM passages)").fetchone())
        now_ = time.time()
        if _SCHOLAR_COVER["key"] == key and now_ - _SCHOLAR_COVER["at"] < _SCHOLAR_TTL:
            return _SCHOLAR_COVER["res"]
        _st = _scholar_st()
        res: Dict[str, dict] = {}
        _tt = ("COALESCE(p.text_type, 'mula')" if "text_type" in {r_[1] for r_ in con.execute("PRAGMA table_info(passages)")}
               else "'mula'")   # CLASSIFY_HINDI_2026_10_16
        for doc, st, h, rv, eng, ptext, ptype in con.execute(
                "SELECT s.doc_code, s.status, s.src_hash, s.review_verdict, s.engine, p.text, %s FROM scholar_translations s "
                "LEFT JOIN passages p ON p.id = s.passage_id WHERE s.id IN (SELECT MAX(id) FROM scholar_translations "
                "GROUP BY passage_id)" % _tt):
            c = res.setdefault(doc, {"verses": 0, "passed": 0, "flagged": 0, "source_doubt": 0, "accepted": 0,
                                     "rejected": 0, "stale": 0, "set_aside": 0, "engines": {}, "spent": 0.0,
                                     "last": ""})
            if ptext is None or _st.src_hash(ptext) != h:
                c["stale"] += 1
                continue
            if ptype in ("noise", "frontmatter"):   # CLASSIFY_HINDI_2026_10_16: not verse (an edition's own Hindi ...)
                c["set_aside"] += 1
                continue
            c["verses"] += 1
            if st in ("passed", "flagged", "source_doubt"):
                c[st] += 1
            if rv == "accept":
                c["accepted"] += 1
            elif rv == "reject":
                c["rejected"] += 1
            c["engines"][eng or "?"] = c["engines"].get(eng or "?", 0) + 1
        for doc, spent, last in con.execute("SELECT doc_code, COALESCE(SUM(cost_usd), 0), MAX(created_at) FROM "
                                            "scholar_translations GROUP BY doc_code"):
            if doc in res:
                res[doc]["spent"] = float(spent or 0.0)
                res[doc]["last"] = str(last or "")
        _SCHOLAR_COVER.update(key=key, at=now_, res=res)
        return res
    except Exception:
        return {}


def _scholar_badge(code: str, sc: dict) -> str:
    """LIBRARY_SCHOLAR_2026_10_16: the card's "SC n" ('' when none)."""
    c = (sc or {}).get(code)
    if not c or not c.get("verses"):
        return ""
    return ('<span class="badge sc" title="Verses in scholarly English (scholar_translate.py), beside the working '
            'English (EN). The mirror sends them to the site with the text, not while the text is held in repair or '
            'withdrawn (UI_CLARITY_2026_10_22).">SC {:,}</span>'.format(c["verses"]))


def _scholar_line(code: str, sc: dict) -> str:
    """LIBRARY_SCHOLAR_2026_10_16: the card's line for its scholarly English, with the links to read it ('' when none)."""
    import html as _html
    from urllib.parse import quote
    c = (sc or {}).get(code)
    if not c or not (c.get("verses") or c.get("stale") or c.get("set_aside")):   # CLASSIFY_HINDI_2026_10_16
        return ""
    n_ = lambda v: "{:,}".format(int(v or 0))
    top = sorted(c["engines"].items(), key=lambda kv: (-kv[1], kv[0]))
    eng = (top[0][0].split(":", 1)[-1] + ((" and %d other%s" % (len(top) - 1, "s" if len(top) > 2 else ""))
                                          if len(top) > 1 else "")) if top else "?"
    parts = ["%s passed" % n_(c["passed"]), "%s flagged" % n_(c["flagged"])]
    if c["source_doubt"]:
        parts.append("%s source doubts" % n_(c["source_doubt"]))
    if c["accepted"] or c["rejected"]:
        parts.append("%s accepted and %s rejected by a person" % (n_(c["accepted"]), n_(c["rejected"])))
    if c["stale"]:
        parts.append("%s stale (the Sanskrit changed)" % n_(c["stale"]))
    if c.get("set_aside"):   # CLASSIFY_HINDI_2026_10_16
        parts.append("%s set aside (not Sanskrit verse: front matter, noise, the edition's own Hindi)"
                     % n_(c["set_aside"]))
    q = quote(code, safe="")
    tip = ("The scholarly English, verse by verse (scholar_translate.py): drafted with its context and glossary, read by "
           "a critic, revised, judged. It is kept beside the working English (EN) and goes to the site with the text "
           "(SCHOLAR_MIRROR_2026_10_18), not while the text is held in repair or withdrawn (UI_CLARITY_2026_10_22). "
           "$%.2f spent on all its rows; the last on %s." % (c["spent"], c["last"][:16].replace("T", " ")))
    return ('<div class="schl" title="%s">Scholarly English: <b>%s</b> verses by %s; %s. <a href="/scholar/%s">Verse by '
            'verse</a> &middot; <a href="/scholar/%s/prose">as prose</a></div>'
            % (_html.escape(tip, quote=True), n_(c["verses"]), _html.escape(eng), _html.escape(", ".join(parts)), q, q))


def _scholar_sum(sc: dict) -> str:
    """LIBRARY_SCHOLAR_2026_10_16: the Library header's count of the verses in scholarly English ('' when none)."""
    n = sum(int(c.get("verses") or 0) for c in (sc or {}).values())
    if not n:
        return ""
    return (" &middot; <a href='/scholar' style='color:#c3a6e8;text-decoration:none' title='LIBRARY_SCHOLAR_2026_10_16: "
            "the scholarly English, text by text'>{:,} verses in scholarly English</a>".format(n))


def _scholar_rows(con, doc: str, type_clause: str = "", type_params=(), limit: int = 50, offset: int = 0) -> tuple:
    """LIBRARY_SCHOLAR_2026_10_16: ({(page_no, idx): its scholarly English}, the text's verses in scholarly English) for
    the passages one reader page lists (the filter, order, limit and offset of /api/passages): each passage's latest
    row, as /scholar/<doc> shows it, when its Sanskrit is unchanged, and the link to it there (that page shows 200 rows
    a page). ({}, 0) when there is none, or on any error."""
    try:
        n = int(((_scholar_cover(con).get(doc) or {}).get("verses")) or 0)
        if not n:
            return {}, 0
        listed = con.execute("SELECT p.id, p.page_no, p.idx, p.text FROM passages p JOIN docs d ON d.id=p.doc_id WHERE "
                             "d.code=?%s ORDER BY p.page_no, p.idx LIMIT ? OFFSET ?" % type_clause,
                             (doc, *type_params, limit, offset)).fetchall()
        if not listed:
            return {}, n
        from urllib.parse import quote
        _st = _scholar_st()
        order = [r[0] for r in con.execute(
            "SELECT s.passage_id FROM scholar_translations s LEFT JOIN passages p ON p.id = s.passage_id WHERE "
            "s.doc_code = ? AND s.id IN (SELECT MAX(id) FROM scholar_translations WHERE doc_code = ? GROUP BY "
            "passage_id) ORDER BY COALESCE(p.page_no, s.page_no), COALESCE(p.idx, s.idx), s.id", (doc, doc))]
        rank = {pid: k for k, pid in enumerate(order)}
        ids = [r[0] for r in listed]
        got = {}
        for pid, tr, st, h, eng, gref, ref, rv in con.execute(
                "SELECT passage_id, translation, status, src_hash, engine, group_ref, verse_ref, review_verdict FROM "
                "scholar_translations WHERE id IN (SELECT MAX(id) FROM scholar_translations WHERE passage_id IN (%s) "
                "GROUP BY passage_id)" % ",".join("?" * len(ids)), ids):
            got[pid] = (tr, st, h, eng, gref, ref, rv)
        out, q = {}, quote(doc, safe="")
        kinds = {}   # CLASSIFY_HINDI_2026_10_16: no scholarly English shown on a passage that is not verse
        if "text_type" in {r_[1] for r_ in con.execute("PRAGMA table_info(passages)")}:
            kinds = dict(con.execute("SELECT id, COALESCE(text_type, 'mula') FROM passages WHERE id IN (%s)"
                                     % ",".join("?" * len(ids)), ids).fetchall())
        for pid, page, idx, text in listed:
            if kinds.get(pid) in ("noise", "frontmatter"):
                continue
            g = got.get(pid)
            if not g or not (g[0] or "").strip() or _st.src_hash(text) != g[2]:
                continue
            tr, st, _h, eng, gref, ref, rv = g
            anchor = str(gref).split("-", 1)[0] if gref else str(ref or "")
            out[(page, idx)] = {"translation": tr, "status": st or "", "engine": eng or "", "review": rv or "",
                                "sentence": gref or "", "ref": ref or "",
                                "href": "/scholar/%s?offset=%d#v-%s" % (q, (rank.get(pid, 0) // 200) * 200,
                                                                       quote(anchor, safe=".-_"))}
        return out, n
    except Exception:
        return {}, 0


def _with_scholar(d: dict, sch: dict) -> dict:
    """LIBRARY_SCHOLAR_2026_10_16: a reader passage with its scholarly English, when it has one."""
    s = (sch or {}).get((d.get("page_no"), d.get("idx")))
    if s:
        d["scholar"] = s
    return d


@app.get("/scholar")
def scholar_index_page():
    """SCHOLAR_2026_10_14: the scholarly English (scripts/scholar_translate.py), text by text. Reads the database
    read-only."""
    return _scholar_page(None)


@app.get("/scholar/<doc>")
def scholar_doc_page(doc):
    """SCHOLAR_2026_10_14: one text's scholarly English beside its Sanskrit and its working English, verse by verse."""
    doc = _validate_doc(doc)
    if not doc:
        return "invalid doc", 400
    return _scholar_page(doc)


@app.get("/scholar/<doc>/prose")
def scholar_prose_page(doc):
    """SCHOLAR_V2_2026_10_14: one text's scholarly English read as prose, chapter by chapter, its notes at each
    chapter's end. Reads the database read-only."""
    doc = _validate_doc(doc)
    if not doc:
        return "invalid doc", 400
    return _scholar_page(doc, prose=True)


def _scholar_page(doc, prose=False):
    import html as _html
    db_path = request.args.get("db", "data/context.db")
    try:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import scholar_translate as _st
        con = sqlite3.connect(pathlib.Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            if doc and prose:   # SCHOLAR_V2_2026_10_14
                return _st.render_prose(con, doc, nav=True)
            if doc:
                try:
                    off = max(0, int(request.args.get("offset", 0) or 0))
                except ValueError:
                    off = 0
                return _st.render_doc(con, doc, offset=off, limit=200, nav=True)
            return _st.render_index(con, nav=True)
        finally:
            con.close()
    except Exception as e:
        return "<pre>Scholarly English: %s</pre>" % _html.escape("%s: %s" % (type(e).__name__, e)), 500


@app.get("/redeem")
def redeem_page():
    """REDEEM_2026_10_14: what of the translation already paid for is kept, and what is not, text by text
    (scripts/redeem.py). Reads one small file."""
    import html as _html
    e = _html.escape
    res = _redeem()
    money = lambda x: ("$%.2f" % x) if x >= 0.995 else ("$%.3f" % x)
    groups, chips = "", ""
    if res:
        t = res.get("totals") or {}
        for key, label, desc in res.get("verdicts") or []:
            rows = [x for x in res.get("texts") or [] if x.get("verdict") == key]
            if not rows:
                continue
            chips += '<a class="pchip %s" href="#r-%s">%s <b>%d</b></a>' % (_REDEEM_CLS.get(key, ""), e(key, quote=True),
                                                                          e(label), len(rows))
            trs = ""
            for x in rows:
                c = x.get("classes") or {}
                n_ = lambda v: "{:,}".format(int(v or 0))
                trs += ('<tr><td class="pdoc"><a href="/repair/%s">%s</a><div class="rdm %s" style="margin-top:3px">%s</div>'
                        '</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
                        '<td class="num">%d of %d</td><td class="num">%s</td><td class="num">%s</td></tr>'
                        % (e(x["doc"], quote=True), e(x["doc"]), _REDEEM_CLS.get(key, ""), e(x.get("line") or ""),
                           n_(x.get("english")), n_(x.get("keep")), n_(c.get("debris")), c.get("judged_wrong", 0),
                           x.get("judged", 0), money(x.get("spent") or 0), money(x.get("at_risk") or 0)))
            groups += ('<h2 id="r-%s" class="ph">%s <span>%d</span></h2><p class="pdesc">%s</p><div class="srcwrap">'
                       '<table class="srct"><thead><tr><th>Text</th><th>English</th><th>Kept</th><th>Debris</th>'
                       '<th>Judged wrong</th><th>Spent</th><th>At risk</th></tr></thead><tbody>%s</tbody></table></div>'
                       % (e(key, quote=True), e(label), len(rows), e(desc), trs))
        n_ = lambda v: "{:,}".format(int(v or 0))
        rep = t.get("spent_replaced") or 0.0
        head = ('Counted %s: <b>%s</b> English; <b>%s</b> kept (%.0f%%); %s made from misread Sanskrit; %s judged wrong. '
                'The translation cost %s (repriced at today\'s prices), %s of it on English that cannot be kept as it '
                'is%s; translating those again costs about %s. What lasts is the clean reading.'
                % (e(str(res.get("at", "?")).replace("T", " ")), n_(t.get("english")), n_(t.get("keep")),
                   (100.0 * t.get("keep", 0) / t["english"]) if t.get("english") else 0.0, n_(t.get("debris")),
                   n_(t.get("judged_wrong")), money(t.get("spent") or 0), money((t.get("at_risk") or 0) - rep),
                   (", %s on English a better reading replaced" % money(rep)) if rep else "",
                   money(t.get("redo_cost") or 0)))
    else:
        head = "Not counted yet: press Count again, or run python scripts\\redeem.py (free, read-only)."
    body = ('<div class="srcpage"><p class="rpintro" style="margin:0">What of the translation already paid for can be '
            'kept, and what cannot. %s</p><div class="pchips">%s</div><div class="repairbar" id="rp-corpus" '
            'style="margin-top:10px"><button class="tr-rest rp" data-doc="corpus" '
            'onclick="repairStep(this.dataset.doc,&#39;redeem_all&#39;,this)">Count again (free, a minute)</button>'
            '<div class="rpout"></div></div>%s</div>' % (head, chips, groups))
    css = (".pchips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.pchip{border:1px solid var(--border);"
           "border-radius:7px;padding:4px 10px;font-size:12px;color:var(--cream);text-decoration:none}.pchip b{color:var(--gold)}"
           ".pchip.r-ok{border-color:#2f6b45}.pchip.r-lo{border-color:#7a2f2f}.pchip.r-mid{border-color:#6b5420}"
           ".ph{font-size:15px;color:var(--gold);margin:22px 0 2px}.ph span{color:var(--muted);font-weight:400}"
           ".pdesc{color:var(--muted);font-size:12px;margin-bottom:6px}.pdoc{width:46%;word-break:break-word;font-weight:600}"
           ".pdoc a{color:var(--cream)}.num{white-space:nowrap;text-align:right}th{text-align:left;color:var(--muted);"
           "font-weight:600;font-size:11px}" + _REDEEM_CSS)
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>What is redeemed</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
""" + _REPAIR_CSS + _SOURCES_CSS + css + """
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><a href="/path">The path</a><a href="/sources">Sources &amp; repairs</a><h1>What is redeemed</h1></header>
""" + body + """
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
""" + _REPAIR_JS + """
</script>
</body></html>""")


@app.get("/api/repair/sources")
def api_repair_sources():
    """The Source desk's last search for a text (data/source_desk/<doc>.json), for the repair page."""
    doc = _validate_doc(request.args.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    p = SOURCE_DESK_DIR / ("%s.json" % doc)
    try:
        out = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        out = {"doc": doc, "missing": True, "candidates": []}
    if isinstance(out, dict):   # ETEXT_WITNESS_2026_10_11
        out.update(_witness_info(doc))
        out["benchmark"] = _bench(doc)   # BENCHMARK_2026_10_11
    return jsonify(out)


_REPAIR_PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Repair path &mdash; __CODE__</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
main{max-width:960px;margin:0 auto;padding:22px 16px 60px}
.ttl{font-family:'EB Garamond',Georgia,serif;font-size:22px;word-break:break-word}
.code{color:var(--muted);font-size:12px;margin:2px 0 12px;word-break:break-all}
.facts{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.facts span{background:var(--card2);border:1px solid var(--border);border-radius:6px;padding:3px 8px;font-size:12px}
ol.steps{margin:0 0 14px 20px;color:var(--muted);font-size:12.5px;line-height:1.65}
ol.steps b{color:var(--cream);font-weight:600}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:6px 10px;font-family:'Inter',sans-serif;font-size:12px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
.cardnote{margin-top:8px;font-size:12px;line-height:1.45;color:#d9b36a;border-left:2px solid #6b5420;padding:2px 0 2px 8px}
__REPAIR_CSS__
.repairbar{margin-top:14px}
.rpout{font-size:13px;margin-top:8px}
.rpjudge{font-size:12.5px;margin-top:10px;padding:8px 10px}
pre.rplog{margin-top:12px;background:var(--card);border:1px solid var(--border);border-radius:8px;padding:10px;font-size:11px;line-height:1.45;white-space:pre-wrap;word-break:break-word;max-height:420px;overflow:auto;color:var(--muted)}
pre.rplog:empty{display:none}
.srcdesk{margin-top:26px;border-top:1px solid var(--border);padding-top:16px}
.srcdesk h2{font-size:14px;color:var(--gold);letter-spacing:1px;text-transform:uppercase;margin-bottom:6px}
.srcintro,.srcnone{color:var(--muted);font-size:12px;line-height:1.5;margin:6px 0}
.srcbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0}
.srcai{font-size:11.5px;color:var(--muted)}
.srclinks{font-size:12px;color:var(--muted);margin:8px 0}
.srclinks a,.srccard a{color:var(--gold);text-decoration:none}
.srccard{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:9px 11px;margin:8px 0;font-size:12px}
.srccard.cur{opacity:.6}
.srchead{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;font-size:13px}
.srcscore{background:var(--card2);border:1px solid var(--border);border-radius:5px;padding:0 6px;font-size:11px;color:var(--cream)}
.srctag{font-size:10.5px;color:#d98a8a}
.srcmeta{color:var(--muted);margin-top:3px;word-break:break-word}
.srcwhy{color:var(--cream);opacity:.8;margin-top:3px;font-size:11.5px}
.srcacts{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.srcview iframe{width:100%;height:560px;border:1px solid var(--border);border-radius:8px;background:#fff;margin-top:8px}
.srcviewbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;font-size:12px;margin-top:12px}
.srcviewbar a{color:var(--gold)}
.srcurl{flex:1 1 320px;min-width:0;background:var(--card);border:1px solid var(--border);color:var(--cream);border-radius:7px;padding:6px 9px;font-size:12px}
.srcsub{font-size:11px;color:var(--gold);letter-spacing:.5px;text-transform:uppercase;margin:14px 0 4px}
.srccard.wit{border-color:#3d5a3a}
.srcoffer{margin:4px 0;font-size:12px}
.srcoffer summary{cursor:pointer;color:var(--cream)}
.benchwrap{overflow-x:auto;border:1px solid var(--border);border-radius:8px;margin-top:4px}
table.bench{border-collapse:collapse;width:100%;font-size:11.5px;min-width:640px}
table.bench th,table.bench td{border-bottom:1px solid var(--border);padding:5px 8px;text-align:right;white-space:nowrap}
table.bench th:first-child,table.bench td:first-child{text-align:left}
table.bench th{color:var(--muted);font-weight:600;background:var(--card)}
.benchline{font-size:12.5px;line-height:1.5;margin:7px 0;color:var(--cream)}
.lv{display:inline-block;border-radius:5px;padding:0 6px;font-size:10.5px;border:1px solid var(--border)}
.lv[data-level=material]{border-color:#7a3a3a;color:#e8a3a3}
.lv[data-level=moderate]{border-color:#6b5420;color:#e6c27a}
.lv[data-level=cosmetic]{border-color:#2f6b4a;color:#9fd8b5}
.srcpre{white-space:pre-wrap;word-break:break-word;background:var(--card2);border:1px solid var(--border);border-radius:6px;padding:8px;margin-top:4px;font-family:'EB Garamond',Georgia,serif;font-size:15px;line-height:1.5}
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><h1>Repair path</h1></header>
<main>
<div class="ttl">__TITLE__</div><div class="code">__CODE__</div>
<div class="facts"><span>__TOTAL__ passages</span><span>English __EN__</span><span>Hindi __HI__</span></div>
<ol class="steps">
<li><b>Assess</b>: free. It reads the database and the page files, judges the debris (what it is, and whether it touches the text), and says what the scan needs.</li>
<li><b>Repair the scan</b>: vision OCR on its pages, with a cap on the spend. The database is not touched.</li>
<li><b>Use the repaired text</b>: a backup first; then its passages are replaced by the repaired text, under the translate lock. The site keeps its last version until you publish the new one.</li>
<li><b>Re-ingest the changed pages</b> (REINGEST_2026_10_12): when the text has translations or pictures, only the pages that differ from the repaired text change; a passage whose text is unchanged keeps its translations. The plan is free.</li>
<li><b>Translate as is</b>, when the debris is cosmetic; <b>set aside</b> and <b>find a better source</b>, when the scan cannot be repaired.</li>
</ol>
__NOTES__
<div class="rpjudge" id="rpjudge-__CODE__"></div>
__BAR__
<pre class="rplog" id="rplog-__CODE__"></pre>
<section class="srcdesk" id="src-__CODE__">
<h2>Source desk</h2>
<p class="srcintro">A better edition: archive.org (previewed here), the local wisdomlib archive, and the e-text sites (GRETIL, sanskritdocuments.org), where a Unicode text needs no OCR at all. A fetched PDF goes to sources\__CODE__\, not to the inbox: import it as a second witness once you have looked at it.</p>
<div class="srcbar"><button class="tr-rest rp" data-doc="__CODE__" onclick="repairStep(this.dataset.doc,'find',this)">Find a better source</button>
<label class="srcai"><input type="checkbox" id="srcai-__CODE__"/> let the AI judge the editions (about $0.002)</label>
<button class="tr-rest rp" data-doc="__CODE__" onclick="repairStep(this.dataset.doc,'benchmark',this)">Benchmark the readings (free)</button></div>
<div class="srcbar"><input class="srcurl" id="srcurl-__CODE__" placeholder="Paste an e-text link (a .htm or .txt file on GRETIL, sanskritdocuments.org or archive.org)"/>
<button class="tr-rest rp" data-doc="__CODE__" onclick="var u=document.getElementById('srcurl-'+this.dataset.doc).value.trim(); if(u) repairStep(this.dataset.doc,'witness',this,{url:u});">Fetch it and read it as a witness</button></div>
<div class="srclist" id="srclist-__CODE__"></div>
<div class="srcview" id="srcview-__CODE__"></div>
</section>
</main>
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
__REPAIR_JS__
repairStep('__CODE__', 'assess', null);
_rpSources('__CODE__');
</script>
</body></html>"""


# JUDGE_DESK_2026_10_11 -----------------------------------------------------------------------
# The debris judged, shown where it is needed: on the Library's cards (from the last assessment, cached
# by repair_text.py in data/source_judged/<doc>.json) and on /sources, every text whose scan stops its
# translation in one place, with what it is, what is next, and the best edition the Source desk found.
_JUDGE_LEVELS = ("cosmetic", "moderate", "material")


def _judged(folder=None) -> Dict[str, dict]:
    """doc -> the last assessment repair_text.py cached (data/source_judged/<doc>.json, beside the
    database). Small files, read on each Library request; a missing folder is none."""
    d = pathlib.Path(folder if folder is not None else (ROOT / "data")) / "source_judged"
    out: Dict[str, dict] = {}
    try:
        for p in d.glob("*.json"):
            try:
                r = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(r, dict) and r.get("doc"):
                out[str(r["doc"])] = r
    except OSError:
        return {}
    return out


def _judged_note(jd, kinds=(), st=None) -> str:
    """One line under a card: the debris judged, when the card says the scan stopped a run, the text has
    a state, or the debris is not cosmetic."""
    import html as _html
    if not jd or jd.get("level") not in _JUDGE_LEVELS or not jd.get("debris_pct"):
        return ""
    if not (set(kinds) & {"held", "quality", "nothing", "repaired"} or st or jd.get("level") != "cosmetic"):
        return ""
    bits = ["misread letters in %.0f%% of verses" % float(jd.get("misread_pct") or 0)]
    if jd.get("agree_pages"):
        bits.append("vision agreement %.2f" % float(jd.get("agree_median") or 0))
    if jd.get("furniture_pct"):
        bits.append("page furniture %.0f%%" % float(jd.get("furniture_pct") or 0))
    return ('<div class="cardnote judged" data-level="%s" title="%s">Debris judged %s (%s): %s.</div>'
            % (jd["level"], _html.escape(str(jd.get("judged") or "")), jd["level"].upper(),
               _html.escape(str(jd.get("at") or "?")[:10]), _html.escape("; ".join(bits))))


_SOURCES_CSS = r"""
.srcpage{max-width:1180px;margin:0 auto;padding:20px 16px 60px}
.srcsum{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 16px}
.srcsum span{background:var(--card2);border:1px solid var(--border);border-radius:6px;padding:4px 9px;font-size:12px}
.srcsum span[data-level=material]{border-color:#7a3a3a;color:#e8a3a3}
.srcsum span[data-level=moderate]{border-color:#6b5420;color:#e6c27a}
.srcsum span[data-level=cosmetic]{border-color:#2f6b4a;color:#9fd8b5}
.srcwrap{overflow-x:auto;border:1px solid var(--border);border-radius:8px}
table.srct{width:100%;border-collapse:collapse;font-size:12px;min-width:860px}
table.srct th{text-align:left;color:var(--muted);font-weight:600;padding:8px 10px;border-bottom:1px solid var(--border);background:var(--card)}
table.srct td{padding:9px 10px;border-bottom:1px solid var(--border);vertical-align:top;line-height:1.45}
table.srct td a{color:var(--gold);text-decoration:none}
.lv{display:inline-block;border-radius:5px;padding:1px 7px;font-size:11px;border:1px solid var(--border)}
.lv[data-level=material]{border-color:#7a3a3a;color:#e8a3a3}
.lv[data-level=moderate]{border-color:#6b5420;color:#e6c27a}
.lv[data-level=cosmetic]{border-color:#2f6b4a;color:#9fd8b5}
.muted{color:var(--muted)}"""
_JUDGED_CSS = r"""
.cardnote.judged[data-level=material]{color:#e8a3a3;border-left-color:#7a3a3a}
.cardnote.judged[data-level=moderate]{color:#e6c27a;border-left-color:#6b5420}
.cardnote.judged[data-level=cosmetic]{color:#9fd8b5;border-left-color:#2f6b4a}"""


@app.get("/sources")
def sources_page():
    """Every text whose scan stops its translation, in one place: the debris judged (cached by
    repair_text.py), its state, what is next, and the best edition the Source desk found. Reads small
    files only (never the database); "Judge the texts again" runs repair_text.py --judge-all."""
    import html as _html
    db_path = request.args.get("db", "data/context.db")
    folder = pathlib.Path(db_path).parent
    jd = _judged(folder)
    reg = _source_verdicts(folder)
    rows = []
    for code in sorted(set(jd) | set(reg)):
        j, r = jd.get(code) or {}, reg.get(code) or {}
        keep = (r or j.get("held") or j.get("guard") or j.get("quality_stuck")
                or (j.get("level") in ("moderate", "material") and j.get("debris_pct")))
        if keep:
            rows.append((code, j, r))
    order = {"material": 0, "moderate": 1, "cosmetic": 2}
    rows.sort(key=lambda x: (0 if x[1].get("held") else 1, order.get(x[1].get("level"), 3), x[0]))
    counts = {}
    for _c, j, _r in rows:
        lv = j.get("level") if j.get("debris_pct") else None
        counts[lv] = counts.get(lv, 0) + 1
    last = max([str(j.get("at") or "") for j in jd.values()] or [""])
    e = _html.escape
    trs = ""
    for code, j, r in rows:
        c = e(code, quote=True)
        st = r.get("status") or j.get("state") or ""
        lv = j.get("level") if j.get("debris_pct") else ""
        judged = ""
        if lv:
            judged = ('<span class="lv" data-level="%s">%s</span><br><span class="muted">misread %.0f%% of verses%s</span>'
                      % (lv, lv, float(j.get("misread_pct") or 0),
                         ("; vision %.2f" % float(j.get("agree_median"))) if j.get("agree_pages") else ""))
        elif j:
            judged = '<span class="muted">no debris</span>'
        best = ""
        try:
            sd = json.loads((SOURCE_DESK_DIR / ("%s.json" % code)).read_text(encoding="utf-8"))
            b = next((x for x in sd.get("candidates") or [] if not x.get("current_scan")), None)
            if b:
                best = ('<a href="%s" target="_blank" rel="noopener">%s</a><br><span class="muted">score %.0f; %s</span>'
                        % (e(b.get("details_url") or "#"), e((b.get("title") or b.get("identifier") or "")[:80]),
                           float(b.get("score") or 0), e("; ".join((b.get("why") or [])[:2]))))
            else:
                best = '<span class="muted">searched: nothing better on archive.org</span>'
        except (OSError, ValueError):
            best = '<span class="muted">not searched</span>'
        nxt = str(j.get("next") or "")
        nxt_label = ""
        for key, label in (("--use-repaired", "use the repaired text"), ("--as-is", "translate as is"),
                           ("--accept", "accept as complete"), ("--set-aside", "set aside"), ("--restore", "restore"),
                           ("--release", "publish"), ("--find-source", "find a better source"), ("--repair", "repair the scan"),
                           ("Finish EN", "translate it")):
            if key in nxt:
                nxt_label = label
                break
        trs += ('<tr><td><a href="/repair/%s">%s</a><br><span class="muted">EN %s/%s &middot; HI %s</span></td>'
                '<td>%s</td><td>%s</td><td>%s%s</td><td>%s</td>'
                '<td><div class="repairbar" id="rp-%s"><button class="tr-rest rp" data-doc="%s" '
                'onclick="repairStep(this.dataset.doc,&#39;find&#39;,this)">Find a better source</button>'
                '<div class="rpout"></div></div></td></tr>'
                % (c, e(code), j.get("english", "?"), j.get("passages", "?"), j.get("hindi", "?"),
                   e(st.replace("_", " ")) or ('<span class="muted">held by the guard</span>' if j.get("held") else ""),
                   judged, ("<b>%s</b><br>" % e(nxt_label)) if nxt_label else "", e(str(j.get("verdict") or "")[:220]),
                   best, c, c))
    summary = "".join('<span data-level="%s">%d %s</span>' % (k or "none", v, k or "without debris")
                      for k, v in sorted(counts.items(), key=lambda x: order.get(x[0], 3)))
    body = ('<div class="srcpage"><p class="rpintro" style="margin:0">Every text whose scan stops its translation: what '
            'its debris is and whether it touches the text, its state, what is next, and the best edition the Source desk '
            'found. Judged last: %s. Open a text for its repair path, the debris in full and the Source desk.</p>'
            '<div class="srcsum">%s</div>'
            '<div class="repairbar" id="rp-corpus"><button class="tr-rest rp" data-doc="corpus" onclick="repairStep('
            'this.dataset.doc,&#39;judge_all&#39;,this)">Judge the texts again (free, about a minute)</button>'
            '<div class="rpout"></div></div>'
            '<div class="srcwrap" style="margin-top:12px"><table class="srct"><thead><tr><th>Text</th><th>State</th>'
            '<th>Debris, judged</th><th>Next</th><th>Best edition found</th><th></th></tr></thead><tbody>%s</tbody>'
            '</table></div>%s</div>'
            % (e(last[:16].replace("T", " ")) or "never: press Judge the texts again", summary, trs,
               "" if rows else '<p class="srcnone">Nothing judged yet. Press Judge the texts again.</p>'))
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Sources &amp; repairs</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
.srcnone{color:var(--muted);font-size:12px;margin:10px 0}
""" + _REPAIR_CSS + _SOURCES_CSS + _JUDGED_CSS + """
</style></head><body>
<header><a href="/library">&larr; Library</a><a href="/">Dashboard</a><a href="/benchmarks">Benchmarks</a><a href="/path">The path</a><a href="/witness-first">The e-text first</a><h1>Sources &amp; repairs</h1></header>
""" + body + """
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-size:13px;display:none;z-index:50;max-width:90vw"></div>
<script>
function _toast(m){var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){t.style.display='none';},6000);}
""" + _REPAIR_JS + """
</script>
</body></html>""")


@app.get("/repair/<doc>")
def repair_page(doc):
    """One text's repair path: what it holds, the steps, the debris judged, each run's output, and the
    Source desk. Opens with an assessment (free). Reads the database read-only."""
    import html as _html
    doc = _validate_doc(doc)
    if not doc:
        return "invalid doc", 400
    db_path = request.args.get("db", "data/context.db")
    title, total, en, hi = doc, 0, 0, 0
    try:
        con = sqlite3.connect(pathlib.Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            dcols = {r[1] for r in con.execute("PRAGMA table_info(docs)")}
            row = con.execute("SELECT id%s FROM docs WHERE code=?" % (", title" if "title" in dcols else ""),
                              (doc,)).fetchone()
            if row:
                if len(row) > 1 and row[1]:
                    title = row[1]
                total, en = con.execute(
                    "SELECT COUNT(*), SUM(CASE WHEN TRIM(COALESCE(translation,''))<>'' THEN 1 ELSE 0 END) "
                    "FROM passages WHERE doc_id=?", (row[0],)).fetchone()
                try:
                    hi = con.execute(
                        "SELECT COUNT(*) FROM translations_l10n l JOIN passages p ON p.id=l.passage_id "
                        "WHERE p.doc_id=? AND l.lang='hi' AND TRIM(COALESCE(l.translation,''))<>''",
                        (row[0],)).fetchone()[0]
                except sqlite3.Error:
                    hi = 0
        finally:
            con.close()
    except Exception:
        pass
    rec = _source_verdicts(pathlib.Path(db_path).parent).get(doc)
    try:
        shown = _library_notes().get(doc, [])
    except Exception:
        shown = []
    st = (rec or {}).get("status")
    jd = _judged(pathlib.Path(db_path).parent).get(doc)   # JUDGE_DESK_2026_10_11
    if st == "set_aside":
        notes = _repair_html(doc, "", shown, rec, jd)
        bar = ""
    else:
        notes = _repair_html(doc, "", shown, rec, jd)
        bar = "" if 'class="repairbar"' in notes else _repair_bar(doc, "standard")
    page = (_REPAIR_PAGE.replace("__REPAIR_CSS__", _REPAIR_CSS + _JUDGED_CSS)
            .replace("__NOTES__", notes).replace("__BAR__", bar)
            .replace("__TITLE__", _html.escape(str(title))).replace("__TOTAL__", "{:,}".format(int(total or 0)))
            .replace("__EN__", "{:,}".format(int(en or 0))).replace("__HI__", "{:,}".format(int(hi or 0)))
            .replace("__CODE__", _html.escape(doc)))
    return page.replace("__REPAIR_JS__", _REPAIR_JS)


@app.post("/api/classify")
def api_classify():
    """Run the language/util classification stage for one doc on demand."""
    data = request.get_json(force=True) or {}
    doc  = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    db = data.get("db") or "data/context.db"
    argv = [script("classify_doc.py"), "--doc", doc, "--db", db]
    if data.get("apply", True):
        argv.append("--apply")
    return jsonify({"job": launch("classify", doc, py(*argv))})

@app.post("/api/embeddings")
def api_embeddings():
    """Rebuild the semantic index from the UI. (PHASE_G_2026_09_06)

    This did not exist: the corpus could be QUERIED through /api/ask but its
    index could only be refreshed from a terminal, so the 'sanskritic brain'
    silently went stale after every ingest.
    """
    data = request.get_json(force=True) or {}
    db   = data.get("db") or "data/context.db"
    doc  = data.get("doc")
    argv = [script("build_embeddings.py"), "--db", db]
    if doc:
        doc = _validate_doc(doc)
        if not doc:
            return jsonify({"error": "invalid doc"}), 400
        argv += ["--doc", doc]
    if data.get("refresh"):
        argv.append("--refresh")
    return jsonify({"job": launch("embeddings", doc or "(corpus)", py(*argv))})


@app.post("/api/entities")
def api_entities():
    """Extract named entities into the cross-linkage tables, from the UI."""
    data = request.get_json(force=True) or {}
    db   = data.get("db") or "data/context.db"
    doc  = data.get("doc")
    argv = [script("extract_entities.py"), "--db", db]
    if doc:
        doc = _validate_doc(doc)
        if not doc:
            return jsonify({"error": "invalid doc"}), 400
        argv += ["--doc", doc]
    if data.get("retry_empty"):
        argv.append("--retry-empty")
    return jsonify({"job": launch("entities", doc or "(corpus)", py(*argv))})


@app.post("/api/translate")
def api_translate():
    data    = request.get_json(force=True) or {}
    doc     = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    if not data.get("force"):   # TRANSLATION_DESK_2026_10_17: a text whose path says the reading comes first
        _g = _desk_guard(doc)
        if _g:
            return jsonify(dict(_g, error=_g["say"], needs_force=True)), 409
    db      = data.get("db")      or "data/context.db"
    engine  = data.get("engine")  or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    # A blank/0 limit means "translate the whole doc" (finish it in one press), which
    # is what users expect from Start/Full. A positive number still caps the run.
    try:
        _lim = int(data.get("limit"))
    except (TypeError, ValueError):
        _lim = 0
    limit   = str(_lim if _lim > 0 else 1000000)
    sleep   = str(data.get("sleep")   or 0.8)
    context = str(data.get("context") or 5)   # 5-verse sliding context window
    min_quality = str(data.get("min_quality") or 0.35)  # Phase Q default (was 0.25)
    lang    = (data.get("lang") or "en").strip()   # Phase HI ('both' => EN then HI)
    # TRANSLATION_FILTERS2_2026_09_27: optional page window, so a retry of the
    # verses a run already went past does not also start the untranslated rest.
    _win = []
    for _k, _flag in (("since_page", "--since-page"), ("until_page", "--until-page")):
        try:
            _v = int(data.get(_k) or 0)
        except (TypeError, ValueError):
            _v = 0
        if _v > 0:
            _win += [_flag, str(_v)]

    # One-job EN+HI: run the English pass then the Hindi pass back to back via the
    # translate_both.py orchestrator. Each pass is the UNCHANGED translate_passages.py
    # (Hindi is translated directly from Sanskrit, English used only as an optional
    # reference). Shares the translate semaphore, so it serializes with other jobs.
    if lang == "both":
        cmd = py(script("translate_both.py"),
                 "--db", db, "--doc", doc, "--engine", engine,
                 "--sleep", sleep, "--limit", limit, "--context", context,
                 "--min-quality", min_quality)
        if data.get("hi_pure"):
            cmd += ["--hi-pure"]
        return jsonify({"job": launch("translate_both", doc, cmd), "lang": "both"})

    cmd = py(script("translate_passages.py"),
             "--db", db, "--doc", doc, "--engine", engine,
             "--sleep", sleep, "--limit", limit, "--context", context,
             "--min-quality", min_quality) + _win
    if data.get("retranslate"):   # TIER_R_2026_10_17: every verse again; the English before goes to translation_history
        cmd.append("--retranslate")
    kind = "translate"
    if lang != "en":
        cmd += ["--lang", lang]
        kind = f"translate_{lang}"   # distinct dedup identity; shares translate sem
    return jsonify({"job": launch(kind, doc, cmd), "lang": lang})


@app.post("/api/translate-one")
def api_translate_one():
    """Translate a SINGLE verse on demand (the reader's per-verse button). Fills
    doc/page_no/idx in the requested language and saves it to the corpus. Shares
    the translate semaphore, so it serializes safely with any running job."""
    data = request.get_json(force=True) or {}
    doc  = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    try:
        page_no = int(data.get("page_no"))
        idx     = int(data.get("idx"))
    except (TypeError, ValueError):
        return jsonify({"error": "page_no and idx must be integers"}), 400
    db     = data.get("db") or "data/context.db"
    engine = data.get("engine") or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    lang   = (data.get("lang") or "en").strip()
    argv = py(script("translate_passages.py"),
              "--db", db, "--doc", doc, "--engine", engine,
              "--only-page", str(page_no), "--only-idx", str(idx), "--limit", "1")
    if lang != "en":
        argv += ["--lang", lang]
    # Unique label per (verse, lang) so the dup-guard never collapses two verses.
    jid = launch("translate_one", f"{doc}:{page_no}.{idx}:{lang}", argv)
    return jsonify({"job": jid, "doc": doc, "page_no": page_no, "idx": idx, "lang": lang})


@app.post("/api/export")
def api_export():
    data  = request.get_json(force=True) or {}
    doc   = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    db    = data.get("db")  or "data/context.db"
    out   = data.get("out") or "exports"
    # Phase HI export modes:
    #   mode 'en'  (default) → English only (unchanged)
    #   mode 'hi'            → Hindi only
    #   mode 'tri'           → Sanskrit + English + Hindi, side by side
    mode  = (data.get("mode") or ("hi" if data.get("hindi_only")
             else "tri" if data.get("hindi") else "en")).strip()
    cmd = py(script("export_html.py"), "--db", db, "--doc", doc, "--out", out)
    if mode == "hi":
        cmd += ["--hindi-only", "--title", data.get("title") or f"{doc} — Hindi Translation"]
    elif mode == "scholar":   # SCHOLAR_EDITION_2026_10_17: the scholarly English, its notes, the Sanskrit beside it
        cmd += ["--scholar", "--sanskrit", "--side-by-side",
                "--title", data.get("title") or f"{doc} - the scholarly English"]
    elif mode == "tri":
        cmd += ["--sanskrit", "--hindi", "--side-by-side",
                "--title", data.get("title") or f"{doc} — Sanskrit / English / Hindi"]
    else:
        cmd += ["--no-sanskrit", "--title", data.get("title") or f"{doc} — English Translation"]
    return jsonify({"job": launch("export", doc, cmd, mode=mode), "mode": mode})


# ─────────────────────────────────────────────────────────────────────────
# BOOKSMITH_WIRING_2026_09_12
# Library selection -> Booksmith project -> PDF.
#
# Booksmith lives in its own tree with its own .venv (Python 3.13, native
# bits), so it cannot be imported into this process. Every step runs as a
# subprocess inside scripts/booksmith_build.py, launched through the same
# job runner as every other long task here, so it inherits the duplicate
# guard, the semaphore, /api/job/<id> and the history.
#
# 'booksmith' is not in the translate family, so launch() gives it the
# general semaphore - PDF builds do not write to context.db and must not
# serialise behind translation.
# ─────────────────────────────────────────────────────────────────────────
BOOKSMITH_ROOT = pathlib.Path(os.getenv(
    "BOOKSMITH_ROOT",
    r"D:\Nartiang_Booksmith_v0.1.0_2026-08-29\nartiang-booksmith"))
BOOKSMITH_UI = os.getenv("BOOKSMITH_UI", "http://127.0.0.1:8765")
BOOKSMITH_MODES = ("tri", "en", "hi")
# LIBRARY_MODES_2026_09_13 - display order on a Library card, and what each
# edition is called there. tri comes first because every project created
# before 2026-09-13 is trilingual, so a text that has only ever had one
# build looks exactly as it did.
BOOKSMITH_MODES_ORDER = ("tri", "hi", "en")
BOOKSMITH_MODE_LABEL = {"tri": "Trilingual", "hi": "Hindi", "en": "English"}


# LIBRARY_MODES_2026_09_13
def _bs_mode_slug(doc: str, mode: str = "tri") -> str:
    """Must agree with slug_for(doc, mode) in booksmith_build.py, which since
    BOOKSMITH_MODES_2026_09_13 gives every language composition its own
    project - one project = one witness. tri keeps the bare slug so the
    projects created by hand on 2026-09-08 continue to resolve; en and hi are
    suffixed. The steps below are in the same order as there, and truncation
    happens before the suffix, so the two agree on over-long doc codes too.
    --verify checks that agreement against the real function."""
    s = (doc or "").strip().lower().replace("_", "-")
    s = re.sub(r"[^a-z0-9_-]+", "-", s).strip("-")
    s = re.sub(r"-{2,}", "-", s)
    suffix = "" if mode == "tri" else ("-" + mode)
    return s[: 64 - len(suffix)] + suffix


def _bs_slug(doc: str) -> str:
    """The trilingual project id - the name every existing caller uses."""
    return _bs_mode_slug(doc, "tri")


# LIBRARY_MODES_2026_09_13
def _bs_pdf_path(doc: str, mode=None):
    """The PDF for a doc, preferring the full audit build over the sampled
    layout proof. With mode given, looks only in that edition's project;
    without, scans tri, hi, en in that order, so a text that has only ever
    had a trilingual build answers exactly as it did before today.
    Returns (path, kind) or (None, None) - arity deliberately unchanged."""
    modes = (mode,) if mode else BOOKSMITH_MODES_ORDER
    for m in modes:
        project = BOOKSMITH_ROOT / "projects" / _bs_mode_slug(doc, m)
        for name, kind in (("book.pdf", "book"), ("layout-proof.pdf", "proof")):
            p = project / "build" / name
            if p.exists():
                return p, kind
    return None, None


def _bs_sidecar(doc: str, mode: str = "tri"):
    """The last build's own account of itself, or None. Mode-aware since
    LIBRARY_MODES_2026_09_13; the bare name is the trilingual one.

    SIDECAR_TRUTH_2026_09_13 - the bare name was mode-blind until today, so a
    single-language run could land under it and still sits there:
    exports/booksmith/2015_405693_Shatpath-Brahmanam.json holds the Hindi
    build that crashed at 15:04:55, while the trilingual edition built
    cleanly at 17:37. Without this guard the TRILINGUAL card reports that
    failure, and quotes an encoding error that had nothing to do with it.

    Every sidecar records its own mode. Believe the file over its filename.
    A sidecar with no "mode" key predates the field and is accepted, because
    no edition other than trilingual existed when it was written."""
    name = ("%s.json" % doc) if mode == "tri" else ("%s__%s.json" % (doc, mode))
    p = ROOT / "exports" / "booksmith" / name
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    recorded = data.get("mode")
    if recorded is not None and recorded != mode:
        return None          # someone else's build, under this one's name
    return data


def _bs_variants(doc: str) -> list:
    """Every edition of this text that exists on disk. A project counts once
    it has a book.yaml; a download is offered once it also has a PDF. This is
    what lets one Library card carry a trilingual and a Hindi edition side by
    side instead of the second one being invisible."""
    out = []
    for m in BOOKSMITH_MODES_ORDER:
        slug = _bs_mode_slug(doc, m)
        project = BOOKSMITH_ROOT / "projects" / slug
        if not (project / "book.yaml").exists():
            continue
        v = {"mode": m, "slug": slug, "label": BOOKSMITH_MODE_LABEL[m],
             "ui": f"{BOOKSMITH_UI}/projects/{slug}"}
        # TRANSLATION_FILTERS2_2026_09_27: say what the PDF is. booksmith_build
        # makes every project it creates an AUDIT proof ("not a textual
        # release"); only policy.output_mode 'reading' passes the reading gate.
        try:
            _om = re.search(r"^\s*output_mode:\s*([a-z_]+)",
                            (project / "book.yaml").read_text(encoding="utf-8", errors="replace"),
                            re.M)
            v["output_mode"] = _om.group(1) if _om else "reading"
        except OSError:
            v["output_mode"] = None
        pdf, kind = _bs_pdf_path(doc, m)
        if pdf:
            st = pdf.stat()
            v["pdf"] = {"kind": kind, "bytes": st.st_size,
                        "mtime": time.strftime("%Y-%m-%d %H:%M",
                                               time.localtime(st.st_mtime))}
        side = _bs_sidecar(doc, m)
        if side is not None:
            v["last"] = side
        out.append(v)
    return out


# LIBRARY_MODES_2026_09_13
def _bs_state_one(doc: str) -> dict:
    """One Library card's Booksmith state. variants[] is the new truth - one
    entry per edition that exists on disk. The flat project/ui/pdf/last keys
    are kept, pointing at the trilingual edition, so nothing that reads this
    endpoint has to change at the same moment."""
    slug = _bs_slug(doc)
    project = BOOKSMITH_ROOT / "projects" / slug
    state = {"doc": doc, "slug": slug, "variants": _bs_variants(doc),
             "project": project.exists() and (project / "book.yaml").exists(),
             "ui": f"{BOOKSMITH_UI}/projects/{slug}"}
    side = _bs_sidecar(doc, "tri")
    if side is not None:
        state["last"] = side
    pdf, kind = _bs_pdf_path(doc)
    if pdf:
        st = pdf.stat()
        state["pdf"] = {"kind": kind, "bytes": st.st_size,
                        "mtime": time.strftime("%Y-%m-%d %H:%M",
                                               time.localtime(st.st_mtime))}
    for j in list(JOBS.values()):
        if j.kind == "booksmith" and j.doc == doc and j.ok is None:
            state["job"] = j.id
            break
    return state


@app.get("/api/booksmith/state")
def api_booksmith_state():
    raw = (request.args.get("docs") or "").strip()
    docs = [d for d in (x.strip() for x in raw.split(",")) if d]
    if not docs:
        return jsonify({"error": "docs is required"}), 400
    if len(docs) > 200:
        return jsonify({"error": "too many docs"}), 400
    return jsonify({"root": str(BOOKSMITH_ROOT),
                    "installed": (BOOKSMITH_ROOT / ".venv" / "Scripts" / "booksmith.exe").exists(),
                    "states": [_bs_state_one(d) for d in docs]})


@app.post("/api/booksmith/build")
def api_booksmith_build():
    data = request.get_json(force=True) or {}
    docs = data.get("docs") or []
    if not isinstance(docs, list) or not docs:
        return jsonify({"error": "docs must be a non-empty list"}), 400
    if len(docs) > 40:
        return jsonify({"error": "select 40 texts or fewer per run"}), 400
    mode = (data.get("mode") or "tri").strip()
    if mode not in BOOKSMITH_MODES:
        return jsonify({"error": f"mode must be one of {BOOKSMITH_MODES}"}), 400
    product = (data.get("product") or "audit").strip()
    if product not in ("audit", "proof"):
        return jsonify({"error": "product must be audit or proof"}), 400
    exe = BOOKSMITH_ROOT / ".venv" / "Scripts" / "booksmith.exe"
    if not exe.exists():
        return jsonify({"error": f"Booksmith is not installed at {BOOKSMITH_ROOT}. "
                                 f"Run Launch_Booksmith.bat there once."}), 409

    db = data.get("db") or "data/context.db"
    started, rejected = [], []
    for raw in docs:
        doc = _validate_doc(raw)
        if not doc:
            rejected.append({"doc": str(raw)[:80], "why": "invalid doc code"})
            continue
        cmd = py(script("booksmith_build.py"), "--db", db, "--doc", doc,
                 "--mode", mode, "--product", product,
                 "--booksmith-root", str(BOOKSMITH_ROOT))
        started.append({"doc": doc, "job": launch("booksmith", doc, cmd)})
    return jsonify({"started": started, "rejected": rejected,
                    "mode": mode, "product": product})


@app.get("/api/booksmith/pdf/<doc>")
def api_booksmith_pdf(doc):
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    # LIBRARY_MODES_2026_09_13 - ?mode=tri|en|hi picks the edition. Without
    # it the old behaviour stands: the first edition that has a PDF, tri
    # first. An unknown mode is a 400 rather than a quiet fall back to
    # trilingual - handing someone the wrong language is worse than an error.
    mode = (request.args.get("mode") or "").strip()
    if mode and mode not in BOOKSMITH_MODES:
        return jsonify({"error": f"mode must be one of {BOOKSMITH_MODES}"}), 400
    pdf, kind = _bs_pdf_path(doc, mode or None)
    if not pdf:
        return jsonify({"error": "no PDF built yet for this text"
                                 + (f" in mode {mode}" if mode else "")}), 404
    # Read and return rather than send_file, so no new Flask import is needed
    # and the download is named after the text instead of book.pdf every time.
    # LIBRARY_MODES_2026_09_13 - the language belongs in the filename, or a
    # folder of downloads becomes three files that cannot be told apart.
    name = re.sub(r"[^A-Za-z0-9._-]+", "_",
                  f"{doc}_{mode or 'tri'}_{kind}") + ".pdf"
    resp = Response(pdf.read_bytes(), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp


@app.post("/api/queue/run")
def api_queue_run():
    """Run the full pipeline (OCR→Ingest→Translate→Export) for one doc serially."""
    data   = request.get_json(force=True) or {}
    doc    = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    db      = data.get("db")      or "data/context.db"
    inbox   = data.get("inbox")   or "inbox"
    raw     = data.get("raw")     or "data/raw"
    exports = data.get("exports") or "exports"
    engine  = data.get("engine")  or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    dpi     = str(data.get("dpi") or 400)
    sleep   = str(data.get("sleep") or 0.6)
    skip_ocr       = bool(data.get("skip_ocr"))
    skip_ingest    = bool(data.get("skip_ingest"))
    skip_translate = bool(data.get("skip_translate"))
    skip_export    = bool(data.get("skip_export"))
    if not data.get("force"):   # BUTTONS_2026_10_17: Full ingests again and translates: the same questions first
        _g = None if skip_translate else _desk_guard(doc)
        _w = None if skip_ingest else _ingest_warning(doc, db)
        if _g or _w:
            _say = " ".join(x["say"] for x in (_g, _w) if x)
            return jsonify({"error": _say, "say": _say, "needs_force": True, "mark": "BUTTONS_2026_10_17",
                            "label": (_g or {}).get("label") or "it has English"}), 409

    base = [script("pipeline_queue.py"),
            "--doc",     doc,
            "--inbox",   inbox,
            "--raw",     raw,
            "--db",      db,
            "--exports", exports,
            "--engine",  engine,
            "--dpi",     dpi,
            "--sleep",   sleep]

    # Stage 2 (ingest → translate → export): holds the TRANSLATE lock, so it
    # serializes safely with every other translation (single SQLite writer).
    def _launch_rest(_prev=None):
        rest = py(*base, "--skip-ocr")
        if skip_ingest:    rest.append("--skip-ingest")
        if skip_translate: rest.append("--skip-translate")
        if skip_export:    rest.append("--skip-export")
        return launch("pipeline", doc, rest)

    # If OCR is skipped (or the doc is already OCR'd), there is no OCR stage to run
    # in parallel — go straight to the translate-locked remainder.
    if skip_ocr:
        return jsonify({"job": _launch_rest(),
                        "message": "Ingest/Translate/Export queued (translate lock)."})

    # Stage 1 (OCR only): runs under the OCR semaphore, so it executes IN PARALLEL
    # with any ongoing translation instead of blocking it. When OCR finishes
    # successfully, `then` auto-launches Stage 2. This is the fix for
    # "OCR and translation can't run at the same time" (2026-08-26).
    ocr_cmd = py(*base, "--skip-ingest", "--skip-translate", "--skip-export")
    jid = launch("ocr", doc, ocr_cmd, then=_launch_rest)
    return jsonify({"job": jid,
                    "message": "OCR started in parallel with translation; "
                               "Ingest + Translate will run automatically when OCR completes."})


@app.post("/api/pipeline/translate-doc")
def api_translate_doc():
    """Translate a single already-ingested doc. Skips OCR — DB passages only.
    
    POST body: {"doc": "nirukta", "engine": "gemini:gemini-2.5-pro", "context": 5}
    """
    data    = request.get_json(force=True) or {}
    doc     = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    if not data.get("force"):   # TRANSLATION_DESK_2026_10_17: a text whose path says the reading comes first
        _g = _desk_guard(doc)
        if _g:
            return jsonify(dict(_g, error=_g["say"], needs_force=True)), 409
    engine      = data.get("engine")      or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    context     = str(data.get("context", 5))
    sleep_s     = str(data.get("sleep", 0.8))
    min_quality = str(data.get("min_quality") or 0.35)  # Phase Q default (was 0.25)
    db          = data.get("db") or "data/context.db"
    lang        = (data.get("lang") or "en").strip()   # Phase HI
    # 'both' is NOT a language — it means "English then Hindi". It must route to
    # translate_both.py (two real passes), never be passed as --lang both, which
    # would file English into translations_l10n under the bogus code 'both' and
    # leave passages.translation empty (the AphorismsOfSandilya bug, 2026-08-28).
    if lang == "both":
        cmd = py(script("translate_both.py"),
                 "--db", db, "--doc", doc, "--engine", engine,
                 "--sleep", sleep_s, "--context", context, "--min-quality", min_quality)
        if data.get("hi_pure"):
            cmd += ["--hi-pure"]
        return jsonify({"job": launch("translate_both", doc, cmd),
                        "doc": doc, "engine": engine, "lang": "both"})
    cmd = py(script("translate_passages.py"),
             "--doc",         doc,
             "--db",          db,
             "--engine",      engine,
             "--context",     context,
             "--sleep",       sleep_s,
             "--min-quality", min_quality)
    kind = "translate"
    if lang != "en":
        cmd += ["--lang", lang]
        kind = f"translate_{lang}"
    jid = launch(kind, doc, cmd)
    return jsonify({"job": jid, "doc": doc, "engine": engine, "lang": lang})


@app.post("/api/pipeline/advance")
def api_pipeline_advance():
    """Run advance_pipeline.py — translate ALL OCR'd docs in priority order.
    
    Runs Re-ingest (safe) -> Translate -> Export for all 22 docs.
    Does NOT trigger new OCR. Already-translated passages are skipped.
    """
    # BUTTONS_2026_10_17: retired. advance_pipeline.py (8 Sep) re-ingested 22 texts named then from data/raw
    # (Tesseract), some since repaired, renamed or retired, and translated them with flash whatever their path.
    return jsonify({"error": "Translate All OCR'd is retired (17 Oct): it re-ingested 22 texts named on 8 Sep from "
                             "Tesseract's pages and translated them whatever their path. The desk (/desk) has each "
                             "text's next step; Translate ALL leaves the texts whose path says the reading comes "
                             "first.", "retired": True, "desk": "/desk", "mark": "BUTTONS_2026_10_17"}), 410


# ──────────────────────────────────────────────────────────────────────────────
# QA panel API (Phase Q UI — 2026-08-16)
# Surfaces the CLI QA runbook (qa_scan / retranslate / refill) into the
# dashboard. /api/qa/summary and /api/qa/passages are READ-ONLY. The two writer
# actions (scan, heal) go through launch() so they serialize on the single
# translate semaphore and stream into the job log like every other job.
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/api/qa/summary")
def api_qa_summary():
    """Per-doc QA histogram for a language, computed from stored translation_qa.

    lang='en' (default) aggregates passages.translation_qa; any other code
    aggregates translations_l10n rows of that language. Read-only — never writes.
    """
    db_path = request.args.get("db", "data/context.db")
    lang    = (request.args.get("lang") or "en").strip()
    is_l10n = lang != "en"
    try:
        con   = sqlite3.connect(db_path)
        tset  = _tables(con)
        pcols = _cols(con, "passages")
        # Only count real verse rows when the schema records text_type.
        noise = ""
        if "text_type" in pcols:
            noise = "AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')"

        if is_l10n and "translations_l10n" not in tset:
            con.close()
            return jsonify({"lang": lang, "docs": [], "totals": {},
                            "note": "translations_l10n table not present — "
                                    "no target-language track yet."})

        if is_l10n:
            tcol, qcol = "l.translation", "l.translation_qa"
            join   = "LEFT JOIN translations_l10n l ON l.passage_id=p.id AND l.lang=?"
            params = [lang]
        else:
            tcol, qcol = "p.translation", "p.translation_qa"
            join, params = "", []

        sql = f"""
            SELECT d.code AS doc,
              COUNT(*) AS total,
              SUM(CASE WHEN TRIM(COALESCE({tcol},'')) <> '' THEN 1 ELSE 0 END) AS translated,
              SUM(CASE WHEN TRIM(COALESCE({tcol},'')) <> '' AND {qcol} IS NULL THEN 1 ELSE 0 END) AS unscored,
              AVG(CASE WHEN {qcol} IS NOT NULL THEN {qcol} END) AS mean_qa,
              SUM(CASE WHEN {qcol} IS NOT NULL AND {qcol} <  0.2 THEN 1 ELSE 0 END) AS b0,
              SUM(CASE WHEN {qcol} >= 0.2 AND {qcol} < 0.4 THEN 1 ELSE 0 END) AS b1,
              SUM(CASE WHEN {qcol} >= 0.4 AND {qcol} < 0.6 THEN 1 ELSE 0 END) AS b2,
              SUM(CASE WHEN {qcol} >= 0.6 AND {qcol} < 0.8 THEN 1 ELSE 0 END) AS b3,
              SUM(CASE WHEN {qcol} >= 0.8 THEN 1 ELSE 0 END) AS b4
            FROM passages p JOIN docs d ON d.id=p.doc_id
            {join}
            WHERE 1=1 {noise}
            GROUP BY d.code
            ORDER BY d.code
        """
        rows = con.execute(sql, params).fetchall()
        con.close()

        docs = []
        tot  = {"total": 0, "translated": 0, "pending": 0, "low": 0, "unscored": 0}
        for r in rows:
            doc, total, translated, unscored, mean_qa, b0, b1, b2, b3, b4 = r
            total      = int(total or 0)
            translated = int(translated or 0)
            unscored   = int(unscored or 0)
            buckets    = [int(b0 or 0), int(b1 or 0), int(b2 or 0), int(b3 or 0), int(b4 or 0)]
            scored     = sum(buckets)
            pending    = max(0, total - translated)
            docs.append({
                "doc": doc, "total": total, "translated": translated,
                "pending": pending, "scored": scored, "unscored": unscored,
                "low": buckets[0],
                "mean_qa": round(mean_qa, 3) if mean_qa is not None else None,
                "buckets": buckets,
            })
            tot["total"]      += total
            tot["translated"] += translated
            tot["pending"]    += pending
            tot["low"]        += buckets[0]
            tot["unscored"]   += unscored
        return jsonify({"lang": lang, "docs": docs, "totals": tot})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.get("/api/qa/passages/<doc>")
def api_qa_passages(doc):
    """List the weakest rows for a doc/lang (for inspection in the QA panel)."""
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    db_path = request.args.get("db", "data/context.db")
    lang    = (request.args.get("lang") or "en").strip()
    below   = float(request.args.get("below", 0.6))
    limit   = min(int(request.args.get("limit", 40)), 200)
    is_l10n = lang != "en"
    try:
        con   = sqlite3.connect(db_path)
        pcols = _cols(con, "passages")
        vref  = "p.verse_ref" if "verse_ref" in pcols else "NULL"
        # Same real-verse filter the summary uses, so the inspector never lists a
        # noise/frontmatter row the histogram already excluded.
        noise = ("AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')"
                 if "text_type" in pcols else "")
        if is_l10n:
            sql = f"""SELECT p.page_no, p.idx, {vref}, l.translation_qa,
                             substr(p.text,1,140), substr(l.translation,1,180)
                      FROM translations_l10n l
                      JOIN passages p ON p.id=l.passage_id
                      JOIN docs d ON d.id=p.doc_id
                      WHERE d.code=? AND l.lang=? AND l.translation_qa IS NOT NULL
                            AND l.translation_qa < ? {noise}
                      ORDER BY l.translation_qa ASC, p.page_no, p.idx LIMIT ?"""
            params = (doc, lang, below, limit)
        else:
            sql = f"""SELECT p.page_no, p.idx, {vref}, p.translation_qa,
                             substr(p.text,1,140), substr(p.translation,1,180)
                      FROM passages p JOIN docs d ON d.id=p.doc_id
                      WHERE d.code=? AND p.translation_qa IS NOT NULL
                            AND p.translation_qa < ? {noise}
                      ORDER BY p.translation_qa ASC, p.page_no, p.idx LIMIT ?"""
            params = (doc, below, limit)
        rows = con.execute(sql, params).fetchall()
        con.close()
        return jsonify({
            "doc": doc, "lang": lang, "below": below,
            "rows": [{"page_no": r[0], "idx": r[1], "verse_ref": r[2], "qa": r[3],
                      "text": r[4] or "", "translation": r[5] or ""} for r in rows],
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/qa/scan")
def api_qa_scan():
    """Run qa_scan.py --write to (re)score stored translations. Idempotent.

    Body: {doc?: str, lang?: 'en'|'hi', db?: str}. Omit doc to scan the whole
    corpus. Shares the translate semaphore (it writes translation_qa)."""
    data = request.get_json(force=True) or {}
    db   = data.get("db") or "data/context.db"
    lang = (data.get("lang") or "en").strip()
    doc  = data.get("doc")
    argv = py(script("qa_scan.py"), "--db", db, "--lang", lang, "--write")
    label_doc = "all_docs"
    if doc:
        doc = _validate_doc(doc)
        if not doc:
            return jsonify({"error": "invalid doc"}), 400
        argv += ["--doc", doc]
        label_doc = doc
    jid = launch("qa_scan", label_doc, argv)
    return jsonify({"job": jid, "doc": label_doc, "lang": lang})


@app.post("/api/qa/heal")
def api_qa_heal():
    """One-click heal for a doc: qa_scan -> retranslate(below-qa) -> refill.

    Body: {doc: str, lang?: 'en'|'hi', below_qa?: float, engine?: str,
           limit?: int, skip_scan?: bool}. Non-destructive (archives every
           superseded translation to translation_history). Shares the translate
           semaphore, so it never writes concurrently with a translate job."""
    data = request.get_json(force=True) or {}
    doc  = _validate_doc(data.get("doc"))
    if not doc:
        return jsonify({"error": "invalid or missing doc"}), 400
    db     = data.get("db") or "data/context.db"
    lang   = (data.get("lang") or "en").strip()
    below  = str(data.get("below_qa") or 0.2)
    engine = data.get("engine") or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    argv = py(script("heal_lowqa.py"), "--db", db, "--doc", doc,
              "--below-qa", below, "--lang", lang, "--engine", engine)
    if data.get("limit"):
        argv += ["--limit", str(int(data["limit"]))]
    if data.get("skip_scan"):
        argv += ["--skip-scan"]
    jid = launch("qa_heal", doc, argv)
    return jsonify({"job": jid, "doc": doc, "lang": lang, "below_qa": below, "engine": engine})


@app.get("/api/passages/<doc>")
def api_passages(doc):
    """Live JSON feed of passages for the reader page. Returns all verse metadata."""
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    db_path = request.args.get("db", "data/context.db")
    page    = int(request.args.get("page", 1))
    limit   = min(int(request.args.get("limit", 50)), 200)
    offset  = (page - 1) * limit
    text_type_filter = request.args.get("text_type", "")  # e.g. "mula" to see only root text
    try:
        con = sqlite3.connect(db_path)
        # Dynamically detect which columns exist (handles old DBs)
        cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        tset = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        extra_selects = ", ".join([
            f"p.{c}" for c in
            ["verse_ref", "chapter", "text_type", "chandas", "iast", "quality_score",
             "translation_score", "translation_qa", "ocr_engine", "ocr_variants"]
            if c in cols
        ])
        if extra_selects:
            extra_selects = ", " + extra_selects

        # Language-aware translation source: 'en' reads passages.translation; any
        # other code reads translations_l10n for that language (Phase HI). This is
        # what makes the /reader page multilingual.
        lang = (request.args.get("lang") or "en").strip()
        if lang != "en" and "translations_l10n" in tset:
            join_l10n  = "LEFT JOIN translations_l10n l ON l.passage_id=p.id AND l.lang=?"
            trans_col  = "l.translation"
            l10n_param = [lang]
        else:
            lang = "en"
            join_l10n, trans_col, l10n_param = "", "p.translation", []

        # Which languages actually have content for this doc (drives the switcher).
        available_langs = ["en"]
        if "translations_l10n" in tset:
            for (lg,) in con.execute(
                "SELECT DISTINCT l.lang FROM translations_l10n l "
                "JOIN passages p ON p.id=l.passage_id JOIN docs d ON d.id=p.doc_id "
                "WHERE d.code=? AND TRIM(COALESCE(l.translation,''))<>'' ORDER BY l.lang",
                (doc,)
            ):
                if lg and lg not in available_langs:
                    available_langs.append(lg)

        type_clause = ""
        type_params = []
        if text_type_filter:
            type_clause = " AND COALESCE(p.text_type,'mula')=?"
            type_params = [text_type_filter]

        # Progress counts exclude non-verse rows (English front matter, noise) so the
        # header "194/664 translated" reflects real Sanskrit verses. The passage LIST
        # below still SHOWS those rows, labelled "Source is English" — mark, don't hide.
        stats_clause, stats_params = type_clause, list(type_params)
        if not text_type_filter and "text_type" in cols:
            stats_clause = " AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')"
            stats_params = []
        total = con.execute(
            f"SELECT COUNT(*) FROM passages p JOIN docs d ON d.id=p.doc_id WHERE d.code=?{stats_clause}",
            (doc, *stats_params)
        ).fetchone()[0]
        translated = con.execute(
            f"SELECT COUNT(*) FROM passages p JOIN docs d ON d.id=p.doc_id {join_l10n} "
            f"WHERE d.code=? AND TRIM(COALESCE({trans_col},''))<>''{stats_clause}",
            (*l10n_param, doc, *stats_params)
        ).fetchone()[0]
        # Count by text_type
        type_counts = {}
        if "text_type" in cols:
            for row in con.execute(
                "SELECT COALESCE(text_type,'mula'), COUNT(*) FROM passages p "
                "JOIN docs d ON d.id=p.doc_id WHERE d.code=? GROUP BY text_type", (doc,)
            ):
                type_counts[row[0]] = row[1]

        rows = con.execute(
            f"SELECT p.page_no, p.idx, p.text, {trans_col}{extra_selects} "
            f"FROM passages p JOIN docs d ON d.id=p.doc_id {join_l10n} "
            f"WHERE d.code=?{type_clause} ORDER BY p.page_no, p.idx LIMIT ? OFFSET ?",
            (*l10n_param, doc, *type_params, limit, offset)
        ).fetchall()
        sch, sch_n = (_scholar_rows(con, doc, type_clause, type_params, limit, offset) if lang == "en"
                      else ({}, 0))   # LIBRARY_SCHOLAR_2026_10_16: the scholarly English of these verses
        con.close()

        def row_to_dict(r):
            d = {"page_no": r[0], "idx": r[1], "text": r[2] or "", "translation": r[3] or ""}
            # LATENT BUG FIXED 2026-08-30: this used enumerate() over the FULL
            # column list while the SELECT above only emits columns that exist.
            # On any older DB missing one of them, every field after the gap was
            # read from the wrong offset - verse_ref showing a chandas, and so
            # on. Iterate over the PRESENT columns, in the same order the SELECT
            # built them, so the two can never drift apart.
            present = [c for c in ["verse_ref","chapter","text_type","chandas","iast",
                                   "quality_score","translation_score","translation_qa",
                                   "ocr_engine","ocr_variants"] if c in cols]
            for i, c in enumerate(present):
                if 4 + i < len(r):
                    d[c] = r[4 + i]
            return d

        return jsonify({
            "doc": doc,
            "total": total,
            "translated": translated,
            "lang": lang,
            "available_langs": available_langs,
            "type_counts": type_counts,
            "page": page,
            "limit": limit,
            "scholar_count": sch_n,   # LIBRARY_SCHOLAR_2026_10_16
            "passages": [_with_scholar(row_to_dict(r), sch) for r in rows]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500



@app.get("/api/queue/<doc>")
def api_queue_passages(doc):
    """Return pending untranslated passages with quality scores for a doc."""
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    db_path = request.args.get("db", "data/context.db")
    limit = int(request.args.get("limit", 200))
    try:
        con = sqlite3.connect(db_path)
        cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        extra_sel = []
        if "quality_score" in cols: extra_sel.append("p.quality_score")
        if "verse_ref"     in cols: extra_sel.append("p.verse_ref")
        if "text_type"     in cols: extra_sel.append("p.text_type")
        extra_sql = (", " + ", ".join(extra_sel)) if extra_sel else ""
        rows = con.execute(
            f"""SELECT p.rowid, p.page_no, p.idx, p.text{extra_sql}
                FROM passages p JOIN docs d ON d.id=p.doc_id
                WHERE d.code=?
                  AND COALESCE(TRIM(p.translation),'')=''
                  AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')
                ORDER BY p.page_no, p.idx LIMIT ?""",
            (doc, limit)
        ).fetchall()
        con.close()
        extra_names = []
        if "quality_score" in cols: extra_names.append("quality_score")
        if "verse_ref"     in cols: extra_names.append("verse_ref")
        if "text_type"     in cols: extra_names.append("text_type")
        def row_to_dict(r):
            d = {"rowid": r[0], "page_no": r[1], "idx": r[2], "text": (r[3] or "")[:200]}
            for i, c in enumerate(extra_names):
                if 4 + i < len(r):
                    d[c] = r[4 + i]
            return d
        return jsonify({"doc": doc, "pending": [row_to_dict(r) for r in rows], "count": len(rows)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/queue/<doc>/skip")
def api_queue_skip(doc):
    """Add rowids to skip_rowids in translation_config.json."""
    doc = _validate_doc(doc)
    if not doc:
        return jsonify({"error": "invalid doc"}), 400
    data = request.get_json(force=True) or {}
    rowids_raw = data.get("rowids", [])
    rowids = [int(r) for r in rowids_raw if str(r).isdigit() or (isinstance(r, int))]
    if not rowids:
        return jsonify({"error": "no valid rowids"}), 400
    config_path = ROOT / "data" / "translation_config.json"
    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        existing = set(cfg.get("skip_rowids", []))
        existing.update(rowids)
        cfg["skip_rowids"] = sorted(existing)
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return jsonify({"skipped": len(rowids), "total_skipped": len(existing)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def _md_to_html(md: str) -> str:
    """Minimal, dependency-free Markdown -> HTML for the methodology page (handles the
    subset used in QUALITY_METHODOLOGY.md: #/##/### headings, fenced + inline code,
    **bold**, *italic*, - lists, --- rules, [text](url) links, paragraphs)."""
    import html as _html   # _html is imported locally in library(), not module-wide
    lines = md.split("\n")
    out, i, in_ul = [], 0, False
    def esc(s): return _html.escape(s, quote=False)
    def inline(s):
        s = esc(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
        return s
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            buf = []; i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(esc(lines[i])); i += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>"); i += 1; continue
        if in_ul and not ln.lstrip().startswith("- "):
            out.append("</ul>"); in_ul = False
        if ln.startswith("### "):   out.append("<h3>" + inline(ln[4:]) + "</h3>")
        elif ln.startswith("## "):  out.append("<h2>" + inline(ln[3:]) + "</h2>")
        elif ln.startswith("# "):   out.append("<h1>" + inline(ln[2:]) + "</h1>")
        elif ln.strip() == "---":   out.append("<hr/>")
        elif ln.lstrip().startswith("- "):
            if not in_ul: out.append("<ul>"); in_ul = True
            out.append("<li>" + inline(ln.lstrip()[2:]) + "</li>")
        elif ln.strip():            out.append("<p>" + inline(ln) + "</p>")
        i += 1
    if in_ul: out.append("</ul>")
    return "\n".join(out)


@app.get("/methodology")
def methodology():
    """Transparent, human-readable quality methodology (renders QUALITY_METHODOLOGY.md)."""
    try:
        md = (ROOT / "QUALITY_METHODOLOGY.md").read_text(encoding="utf-8")
    except Exception:
        md = "# Quality methodology\n\n(QUALITY_METHODOLOGY.md is not present on this install.)"
    inner = _md_to_html(md)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Srangam &mdash; How we measure quality</title>
<style>
:root{{--bg:#0b0a08;--card:#161410;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58;--green:#5aaa7a}}
*{{box-sizing:border-box}} body{{background:var(--bg);color:var(--cream);font-family:'EB Garamond',Georgia,serif;line-height:1.65;margin:0}}
header{{background:var(--card);border-bottom:1px solid var(--border);padding:14px 24px;position:sticky;top:0}}
header a{{color:var(--muted);text-decoration:none;font-family:Inter,sans-serif;font-size:12px}} header a:hover{{color:var(--gold)}}
main{{max-width:820px;margin:0 auto;padding:28px 22px 70px}}
h1{{color:var(--gold);font-family:Inter,sans-serif;font-size:25px;margin:0 0 8px}}
h2{{color:var(--gold);font-family:Inter,sans-serif;font-size:18px;margin:26px 0 8px;border-bottom:1px solid var(--border);padding-bottom:4px}}
h3{{color:var(--cream);font-family:Inter,sans-serif;font-size:14px;margin:16px 0 4px}}
pre{{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:12px 14px;overflow-x:auto}}
code{{font-family:'JetBrains Mono',monospace;font-size:13px;background:var(--card);padding:1px 5px;border-radius:4px;color:var(--gold)}}
pre code{{background:none;padding:0;color:var(--green)}}
ul{{padding-left:22px}} li{{margin:3px 0}} hr{{border:none;border-top:1px solid var(--border);margin:22px 0}}
em{{color:var(--muted)}} strong{{color:var(--cream)}} a{{color:var(--gold)}}
</style></head><body>
<header><a href="/library">&#8592; Library</a> &nbsp;&middot;&nbsp; <a href="/">Dashboard</a></header>
<main>{inner}</main></body></html>"""


# DESK_HEAL_2026_10_10 -------------------------------------------------------------------------
_HELD_RE = re.compile(r"TRANSLATE_DEBRIS_GUARD|allow-debris|ocr_consensus\.py --doc")
_DONE_RE = re.compile(r"Done\. (\d+)/(\d+) translated \| (\d+) quality-skipped")
_PIPE_TR_RE = re.compile(r"Translate\s+: (OK|FAIL)")    # pipeline_queue.py's summary line


def _library_notes() -> Dict[str, list]:
    """What the last translation run of each text and language said when it could not do the work:
    held by the OCR-debris guard (exit 3: Tesseract debris in the source while its page PDFs are in
    the inbox), nothing left to translate, or nearly all of what is left below the OCR quality bar.
    The Library shows it under the text's buttons, so that a press that cannot help says so first.
    From data/jobs.jsonl, newest first; never the database."""
    notes: Dict[str, list] = {}
    seen = set()
    try:
        recs = _load_job_history(limit=3000)
    except Exception:
        return notes
    held: Dict[tuple, dict] = {}
    for r in recs:
        kind = r.get("kind") or ""
        if kind == "repair_use":   # REPAIR_HEAL_2026_10_11: a repaired text that went in replaces the notes before it
            doc = r.get("doc") or ""
            langs = tuple(x for x in ("en", "hi") if (doc, x) not in seen)
            if r.get("ok") and langs:
                seen.update((doc, x) for x in langs)
                try:
                    at = time.strftime("%d %b %H:%M", time.localtime(float(r.get("end") or r.get("start") or 0)))
                except (TypeError, ValueError):
                    at = "?"
                notes.setdefault(doc, []).append({
                    "lang": "both" if len(langs) == 2 else langs[0], "kind": "repaired",
                    "detail": str(r.get("verdict") or r.get("out_tail") or "")[-600:],
                    "text": ("Repaired (%s): the vision-OCR text went in. Translate it now: English, then Hindi; "
                             "passages whose text did not change come from the cache at no cost." % at)})
            continue
        if kind not in ("translate", "translate_hi", "translate_both", "pipeline"):
            continue
        tail = "%s\n%s" % (r.get("out_tail") or "", r.get("err_preview") or "")
        if kind == "pipeline" and not (_PIPE_TR_RE.search(tail) or _HELD_RE.search(tail)):
            continue                        # a pipeline run that did not translate says nothing here
        doc = r.get("doc") or ""
        langs = ("en", "hi") if kind == "translate_both" else (("hi",) if kind == "translate_hi" else ("en",))
        langs = tuple(x for x in langs if (doc, x) not in seen)
        if not langs:
            continue
        seen.update((doc, x) for x in langs)
        lines = [ln.strip() for ln in tail.strip().splitlines() if ln.strip()]
        detail = " ".join(lines[-3:])[:600]
        try:
            at = time.strftime("%d %b %H:%M", time.localtime(float(r.get("end") or r.get("start") or 0)))
        except (TypeError, ValueError):
            at = "?"
        if r.get("ok") is False and (r.get("rc") == 3 or _HELD_RE.search(tail)):
            for x in langs:
                held[(doc, x)] = {"at": at, "detail": detail}
            continue
        for x in langs:
            name = "Hindi" if x == "hi" else "English"
            text = None
            if kind in ("translate_both", "pipeline"):
                pass                        # several runs in one tail: only a hold is read from it
            elif r.get("ok") and "[NOTHING]" in tail:
                text = ("%s: nothing left that can be translated (%s). What is left is illegible OCR: re-OCR it "
                        "rather than translate." % (name, at))
            elif r.get("ok"):
                m = _DONE_RE.search(tail)
                if m:
                    done, total, skipped = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    if total and skipped >= 0.8 * total:
                        text = ("%s: the last run (%s) translated %d of %d; %d are below the OCR quality bar and "
                                "were not sent. Re-OCR those pages first." % (name, at, done, total, skipped))
            if text:
                notes.setdefault(doc, []).append({"lang": x, "text": text, "detail": detail,   # REPAIR_PATH_2026_10_10: kind
                                                  "kind": "quality" if "quality bar" in text else "nothing"})
    for doc in sorted({d for d, _ in held}):
        langs = [x for x in ("en", "hi") if (doc, x) in held]
        h = held[(doc, langs[0])]
        what = "English and Hindi" if len(langs) == 2 else ("Hindi" if langs[0] == "hi" else "English")
        text = ("%s held (%s): the OCR of this text carries Tesseract debris (Latin letters inside the "
                "Devanagari) and its page PDFs are in the inbox, so the source is repaired first. Plan the "
                "repair, no spend: python scripts\\ocr_consensus.py --doc %s --threshold 101 "
                "--include-unassessed. To translate anyway, start the dashboard with SA_ALLOW_DEBRIS=1."
                % (what, h["at"], doc))
        notes.setdefault(doc, []).insert(0, {"lang": "both" if len(langs) == 2 else langs[0], "text": text,
                                             "detail": h["detail"], "kind": "held"})   # REPAIR_PATH_2026_10_10
    return notes


@app.get("/library")
def library():
    """Reader front door: every translated text, grouped by category, with
    EN/HI availability and a Read link into the multilingual reader."""
    import html as _html
    from collections import OrderedDict
    db_path = request.args.get("db", "data/context.db")
    try:
        con = sqlite3.connect(db_path)
        tset = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        # docs has no 'title' column in this schema (id, code, category, src_path,
        # glossary, created_at) — referencing it crashed /library. Detect it so the
        # page works whether or not a future migration adds a title (2026-08-23).
        dcols = {r[1] for r in con.execute("PRAGMA table_info(docs)")}
        title_expr = "COALESCE(d.title, d.code)" if "title" in dcols else "d.code"
        # Exclude non-verse rows (English front matter, noise) from the coverage
        # denominator, so "EN 183/664" counts real Sanskrit verses only. The QA panel
        # already excludes them; this makes the Library agree (2026-08-28). Filter lives
        # in the LEFT JOIN's ON clause so docs with zero verses are still returned.
        _pcols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        _pfilter = (" AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')"
                    if "text_type" in _pcols else "")
        # DESK_READ_2026_12_12: the desk's own database: the totals from data/desk_counts.json (no scan); another: as before
        _rd_lib = _rd_lib_counts(db_path, con, title_expr)
        rows = _rd_lib["rows"] if _rd_lib is not None else con.execute(
            f"SELECT d.code, {title_expr}, COALESCE(d.category,'other'), "
            "COUNT(p.id), "
            "SUM(CASE WHEN TRIM(COALESCE(p.translation,''))<>'' THEN 1 ELSE 0 END) "
            f"FROM docs d LEFT JOIN passages p ON p.doc_id=d.id{_pfilter} "
            "WHERE d.code NOT LIKE '%-RETIRED' "        # hide retired docs (reversible)
            "GROUP BY d.id ORDER BY COALESCE(d.category,'other'), d.code"
        ).fetchall()
        hi = {} if _rd_lib is None else _rd_lib["hi"]   # DESK_READ_2026_12_12
        if "translations_l10n" in tset and _rd_lib is None:
            for code, n in con.execute(
                "SELECT d.code, COUNT(*) FROM translations_l10n l "
                "JOIN passages p ON p.id=l.passage_id JOIN docs d ON d.id=p.doc_id "
                "WHERE l.lang='hi' AND TRIM(COALESCE(l.translation,''))<>'' GROUP BY d.code"):
                hi[code] = n
        # Mean STRUCTURAL translation QA per doc (translation_qa) — surfaced as a badge
        # with a link to the methodology, so quality is transparent, not hidden.
        qa = {}
        try:
            for code, avgqa in (_rd_lib["qa"].items() if _rd_lib is not None else con.execute(   # DESK_READ_2026_12_12
                "SELECT d.code, AVG(p.translation_qa) FROM passages p "
                "JOIN docs d ON d.id=p.doc_id WHERE p.translation_qa IS NOT NULL GROUP BY d.code")):
                if avgqa is not None:
                    qa[code] = round(float(avgqa), 2)
        except Exception:
            qa = {}
        sc = _scholar_cover(con)   # LIBRARY_SCHOLAR_2026_10_16: the scholarly English, per text
        con.close()
    except Exception as e:
        return f"<pre>Library error: {_html.escape(str(e))}</pre>", 500
    notes = _library_notes()   # DESK_HEAL_2026_10_10
    rdm = _redeem()   # REDEEM_2026_10_14: what of each text's English is kept
    aside = _source_verdicts(pathlib.Path(db_path).parent)   # REPAIR_PATH_2026_10_10: the texts set aside
    judged = _judged(pathlib.Path(db_path).parent)   # JUDGE_DESK_2026_10_11: the last assessments

    cats = OrderedDict()
    total_docs = total_en = total_hi = 0
    for code, title, cat, total, en in rows:
        en = int(en or 0)
        if en == 0 and not (sc.get(code) or {}).get("verses"):   # LIBRARY_SCHOLAR_2026_10_16: or in scholarly English
            continue  # only list readable texts
        total_docs += 1; total_en += en
        h = int(hi.get(code, 0) or 0); total_hi += h
        cats.setdefault(cat, []).append((code, title, int(total or 0), en, h, qa.get(code)))

    body = ""
    _rd_wait = _rd_lib is not None and not _rd_lib["snap"].get("ok")   # DESK_READ_2026_12_12: not counted yet
    if _rd_wait:
        body = '<div class="empty">The texts are listed here once they are counted (above).</div>'
    elif not cats:
        body = ('<div class="empty">No translated texts yet. '
                'Translate a document, then it appears here.</div>')
    for cat, docs in cats.items():
        body += f'<h2 class="cat">{_html.escape(cat)}</h2><div class="grid">'
        for code, title, total, en, h, qadoc in docs:
            pct = round(100 * en / total) if total else 0
            hi_badge = f'<span class="badge hi">&#2361;&#2367; {h}</span>' if h else ''
            qa_badge = ''
            if qadoc is not None:
                qcls = 'q-hi' if qadoc >= 0.8 else ('q-mid' if qadoc >= 0.6 else 'q-lo')
                qa_badge = (f'<span class="badge {qcls}" title="Mean structural translation QA '
                            f'(translation_qa {qadoc:.2f}). Click “Quality methodology” to see how this is computed.">'
                            f'QA {int(round(qadoc*100))}</span>')
            # "Proceed with pending translation" affordance: offer to finish the
            # English, and to add Hindi wherever English exists but Hindi does not.
            acts = ''
            _hold = _hold_reason(code, aside.get(code), rdm) if (pct < 100 or h < en) else ''   # HOLD_2026_10_14
            if pct < 100 and not _hold:
                acts += (f'<button class="tr-rest" title="Translate the remaining English verses"'
                         f' onclick="translateRest(\'{code}\',\'en\',this)">&#9889; Finish EN</button>')
            if h < en and not _hold:
                acts += (f'<button class="tr-rest hi" title="Translate Hindi for verses that have English but no Hindi"'
                         f' onclick="translateRest(\'{code}\',\'hi\',this)">&#2361;&#2367; Add Hindi</button>')
            acts_html = f'<div class="cardacts">{acts}</div>' if acts else ''
            acts_html += _hold_note(code, _hold, aside.get(code))   # HOLD_2026_10_14
            # DESK_HEAL_2026_10_10: what the last run said, when it could not do the work
            _shown = []
            for _n in notes.get(code, []):
                if ((_n["lang"] == "en" and pct >= 100) or (_n["lang"] == "hi" and h >= en)
                        or (_n["lang"] == "both" and pct >= 100 and h >= en)):
                    continue
                _shown.append(_n)
            # REPAIR_PATH_2026_10_10: the notes, and the repair path under them; a text set aside says why
            acts_html = _repair_html(code, acts_html, _shown, aside.get(code), judged.get(code))
            # Filled in by refreshBooksmith() once /api/booksmith/state answers.
            acts_html += f'<div class="bsacts" id="bs-{_html.escape(code)}"></div>'
            body += (
                f'<div class="card-wrap" data-doc="{_html.escape(code)}">'
                # BOOKSMITH_WIRING_2026_09_12 - the checkbox sits OUTSIDE the
                # <a>, or clicking it would navigate to the reader instead of
                # selecting the text.
                f'<label class="pick" title="Select this text for a PDF">'
                f'<input type="checkbox" class="pickbox" value="{_html.escape(code)}"/>'
                f'</label>'
                f'<a class="card" href="/reader/{code}">'
                f'<div class="ttl">{_html.escape(title)}</div>'
                f'<div class="code">{_html.escape(code)}</div>'
                f'<div class="bar"><i style="width:{pct}%"></i></div>'
                f'<div class="meta"><span class="badge en" title="The working English (Gemini): what the reader shows first, and '
                f'what the names, the search by meaning and the Hindi are made from. SC beside it is the scholarly '
                f'English, a separate translation (UI_CLARITY_2026_10_22).">EN {en}/{total}</span>'
                f'{_scholar_badge(code, sc)}{hi_badge}{qa_badge}'
                f'<span class="pct">{pct}%</span></div></a>'
                f'{_scholar_line(code, sc)}{_redeem_note(code, rdm)}{acts_html}</div>'   # REDEEM_2026_10_14, LIBRARY_SCHOLAR_2026_10_16
            )
        body += '</div>'
    if not _rd_wait:
        body += _repair_waiting(rows, cats, notes, aside, judged)   # REPAIR_PATH_2026_10_10: no English yet, held by its scan
    if _rd_lib is not None:   # DESK_READ_2026_12_12: the time the counts are of, and Refresh counts (free)
        body = _rd_counts_html(_rd_lib["snap"], _rd_lib["job"], lambda s_: _html.escape(str(s_), quote=True)) + body

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Srangam &mdash; Corpus Library</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+Devanagari:wght@500;700&family=EB+Garamond&family=Inter:wght@300;400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58;--green:#5aaa7a;--blue:#5b9bd5}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--cream);font-family:'EB Garamond',Georgia,serif;min-height:100vh}}
header{{background:var(--card);border-bottom:1px solid var(--border);padding:14px 24px;display:flex;align-items:center;gap:16px;position:sticky;top:0;z-index:10}}
header .back{{color:var(--muted);font-size:12px;text-decoration:none;font-family:'Inter',sans-serif}}
header .back:hover{{color:var(--gold)}}
header h1{{font-size:20px;color:var(--gold);font-family:'Inter',sans-serif;font-weight:700;letter-spacing:.5px}}
header .sub{{color:var(--muted);font-size:12px;font-family:'Inter',sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:24px 20px 60px}}
.cat{{font-family:'Inter',sans-serif;font-size:12px;text-transform:uppercase;letter-spacing:2px;color:var(--gold);margin:26px 0 12px;border-bottom:1px solid var(--border);padding-bottom:6px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}}
.card{{display:block;background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px 16px;text-decoration:none;color:inherit;transition:all .15s}}
.card:hover{{border-color:var(--gold);background:var(--card2);transform:translateY(-2px)}}
.ttl{{font-size:17px;color:var(--cream);margin-bottom:2px;font-weight:500}}
.code{{font-family:'Inter',monospace;font-size:10px;color:var(--muted);margin-bottom:10px}}
.bar{{height:5px;background:var(--border);border-radius:4px;overflow:hidden;margin-bottom:8px}}
.bar i{{display:block;height:100%;background:linear-gradient(90deg,var(--gold),var(--green))}}
.meta{{display:flex;gap:6px;align-items:center;font-family:'Inter',sans-serif;font-size:10px}}
.badge{{border-radius:20px;padding:2px 8px;font-weight:600}}
.badge.en{{background:#22304a;color:var(--blue)}}
.badge.hi{{background:#3a2a0f;color:var(--gold);font-family:'Noto Serif Devanagari',serif}}
.badge.q-hi{{background:#12351f;color:var(--green)}}
.badge.q-mid{{background:#3a2f0f;color:var(--gold)}}
.badge.q-lo{{background:#3a1616;color:#d98a8a}}
.pct{{margin-left:auto;color:var(--muted)}}
.empty{{color:var(--muted);text-align:center;padding:60px 20px;font-family:'Inter',sans-serif}}
.card-wrap{{display:flex;flex-direction:column}}
.cardacts{{display:flex;gap:6px;margin-top:6px}}
.tr-rest{{flex:1;background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 8px;font-family:'Inter',sans-serif;font-size:10.5px;font-weight:600;cursor:pointer;transition:all .15s}}
.tr-rest:hover{{border-color:var(--gold);color:var(--gold)}}
.tr-rest.hi{{font-family:'Noto Serif Devanagari',serif}}
.tr-rest:disabled{{opacity:.6;cursor:default}}
.cardnote{{margin-top:6px;font-family:'Inter',sans-serif;font-size:10.5px;line-height:1.45;color:#d9b36a;border-left:2px solid #6b5420;padding:2px 0 2px 7px;cursor:help}}
{_REPAIR_CSS}
{_JUDGED_CSS}
{_REDEEM_CSS}
{_SCHOLAR_CSS}
/* BOOKSMITH_WIRING_2026_09_12 */
.card-wrap{{position:relative}}
.pick{{position:absolute;top:8px;right:8px;z-index:3;cursor:pointer;padding:4px}}
.pickbox{{width:15px;height:15px;accent-color:var(--gold);cursor:pointer}}
.card-wrap.sel .card{{border-color:var(--gold);background:var(--card2)}}
.bsacts{{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}}
.bsacts a,.bsacts span{{font-family:'Inter',sans-serif;font-size:10px;font-weight:600;
  border-radius:7px;padding:4px 8px;text-decoration:none;border:1px solid var(--border)}}
.bsacts a.pdf{{color:var(--green);border-color:#23492f}}
.bsacts a.pdf:hover{{background:#12351f}}
.bsacts a.bsui{{color:var(--muted)}}
.bsacts a.bsui:hover{{color:var(--gold);border-color:var(--gold)}}
.bsacts span.warn{{color:#d98a8a;border-color:#3a1616}}
.bsacts span.busy{{color:var(--gold);border-color:#3a2f0f}}
#buildbar{{position:fixed;left:50%;transform:translateX(-50%);bottom:18px;z-index:40;
  display:none;align-items:center;gap:12px;background:var(--card2);
  border:1px solid var(--gold);border-radius:12px;padding:10px 16px;
  font-family:'Inter',sans-serif;font-size:12.5px;box-shadow:0 10px 30px #0009}}
#buildbar b{{color:var(--gold)}}
#buildbar select{{background:var(--card);color:var(--cream);border:1px solid var(--border);
  border-radius:7px;padding:5px 8px;font-family:'Inter',sans-serif;font-size:12px}}
#buildbar button{{background:var(--card);border:1px solid var(--border);color:var(--cream);
  border-radius:7px;padding:6px 12px;font-weight:600;cursor:pointer;font-size:12px}}
#buildbar button.go{{border-color:var(--gold);color:var(--gold)}}
#buildbar button:hover{{background:#000}}
#buildbar button:disabled{{opacity:.55;cursor:default}}
#buildbar .hint{{color:var(--muted);font-size:11px;max-width:300px}}
</style></head><body>
<header>
  <a class="back" href="/">&#8592; Dashboard</a>
  <h1>&#2384; Srangam Library</h1>
  <span class="sub">{total_docs} readable texts &middot; {total_en:,} English &middot; {total_hi:,} Hindi verses{_scholar_sum(sc)}{(" &middot; <a href='/redeem' style='color:var(--green);text-decoration:none' title='REDEEM_2026_10_14: what of the English is kept, and what is not'>" + format((rdm.get("totals") or {}).get("keep", 0), ",") + " kept</a>") if rdm else ""}</span>
  <a class="back" href="/sources" title="JUDGE_DESK_2026_10_11: every text whose scan stops its translation, judged, with the editions found" style="margin-left:auto;color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#128269; Sources &amp; repairs</a>
  <a class="back" href="/path" title="PATH_2026_10_12: the way forward for every text: repair, find a source, retire, translate, judge" style="color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#129517; The path</a>
  <a class="back" href="/redeem" title="REDEEM_2026_10_14: what of the translation already paid for is kept, and what is not" style="color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#9878; What is redeemed</a>
  <a class="back" href="/scholar" title="SCHOLAR_2026_10_14: the scholarly English, verse by verse: drafted with its context and glossary, read by a critic, revised, judged" style="color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#128220; Scholarly English</a>
  <a class="back" href="/desk" title="TRANSLATION_DESK_2026_10_17: every text by its stage, and the scholarly English begun from its page" style="color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#128221; The desk</a>
  <a class="back" href="/methodology" title="How source and translation quality are measured" style="color:var(--muted);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#9878;&#65039; Quality methodology</a>
  <a class="back" href="/ask" style="color:var(--gold);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#128172; Ask the Corpus</a>
  <a class="back" href="/relations" title="RELATIONS_UI_2026_10_24: whom our texts name together, what the indexes state of each person, the lines of descent" style="color:var(--gold);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#128279; Relations</a>
  <a class="back" href="/vamsa" title="VAMSA_UI_2026_10_25: the lines of descent, generation by generation, each step with the Sanskrit verse where both names stand" style="color:var(--gold);border:1px solid var(--border);padding:5px 12px;border-radius:7px">&#127795; Vamsa</a>
</header>
<main>{body}</main>
<!-- BOOKSMITH_WIRING_2026_09_12 -->
<div id="buildbar">
  <span><b id="bbn">0</b> selected</span>
  <select id="bbmode" title="Which languages go into the witness Booksmith parses">
    <option value="tri">Sanskrit + IAST + English + Hindi</option>
    <option value="en">Sanskrit + IAST + English</option>
    <option value="hi">Sanskrit + IAST + Hindi</option>
  </select>
  <select id="bbproduct" title="Audit edition is the whole text and is never gated. Layout proof is eight representative units.">
    <option value="audit">Audit edition &mdash; whole text</option>
    <option value="proof">Layout proof &mdash; 8 units</option>
  </select>
  <button class="go" id="bbgo" onclick="buildSelected()">Build PDFs</button>
  <button onclick="clearSel()">Clear</button>
  <span class="hint">Every mode carries the Sanskrit source: Booksmith requires two to four reading languages, so a single-language witness is outside its model.</span>
</div>
<div id="toast" style="position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--card2);border:1px solid var(--gold);color:var(--cream);padding:10px 18px;border-radius:8px;font-family:'Inter',sans-serif;font-size:13px;display:none;z-index:50"></div>
<script>
function _toast(m){{var t=document.getElementById('toast');t.textContent=m;t.style.display='block';clearTimeout(t._h);t._h=setTimeout(function(){{t.style.display='none';}},4200);}}
async function translateRest(doc, lang, btn){{   // DESK_HEAL_2026_10_10: says what the run did, not only that it started
  btn.disabled=true; var orig=btn.textContent; btn.textContent='starting...';
  try{{
    var r=await fetch('/api/translate',{{method:'POST',headers:{{'Content-Type':'application/json'}},
      body:JSON.stringify({{doc:doc,lang:lang,limit:100000}})}});
    var d=await r.json();
    if(r.status===409 && d.needs_force && confirm(d.say+'\\n\\nTranslate it anyway?')){{   // TRANSLATION_DESK_2026_10_17
      r=await fetch('/api/translate',{{method:'POST',headers:{{'Content-Type':'application/json'}},
        body:JSON.stringify({{doc:doc,lang:lang,limit:100000,force:true}})}});
      d=await r.json();
    }}
    if(!d.job){{ _toast('Could not start: '+(d.error||'unknown')); btn.textContent=orig; btn.disabled=false; return; }}
    btn.textContent='queued...';
    _watchJob(d.job, doc, lang, btn, orig, 0);
  }}catch(e){{ _toast('Request failed: '+e); btn.textContent=orig; btn.disabled=false; }}
}}
function _jobVerdict(j){{
  var out=(j.out||'')+' '+(j.err||'');
  if(j.ok===false && /allow-debris|ocr_consensus|TRANSLATE_DEBRIS_GUARD/.test(out)) return {{word:'held', text:'Held: the OCR of this text carries Tesseract debris and its page PDFs are in the inbox, so the source is repaired first (OCR consensus, no spend). Reload the Library: the note under the text has the command.'}};
  if(j.ok===false && /HOLD_2026_10_14/.test(out)) return {{word:'held', text:'Held: this text is withdrawn or set aside (data/source_verdicts.jsonl), so it is not translated further: a better source first. Nothing was spent.'}};
  if(j.ok===false && /KILLED/.test(out)) return {{word:'stopped', text:'Stopped by hand.'}};
  if(j.ok===false && /GRETIL_FIRST_P0_2026_12_11/.test(out) && /one translation per text/.test(out)) return {{word:'refused', text:'Refused: one translation per text - compare and confirm on /witness-first', link:'/witness-first'}};   /* WITNESS_FIRST_2026_12_11 */
  if(j.ok===false) return {{word:'failed', text:'It failed: the Dashboard History has the reason.'}};
  if(out.indexOf('[NOTHING]')>=0) return {{word:'nothing to do', text:'Nothing to translate: every verse has it already, or what is left is illegible OCR (re-OCR it rather than translate).'}};
  var m=out.match(/Done[.] ([0-9]+)[/]([0-9]+) translated [|] ([0-9]+) quality-skipped/);
  if(m) return {{word:'done: '+m[1]+' of '+m[2], text:m[1]+' of '+m[2]+' verses translated; '+m[3]+' below the OCR quality bar were not sent.'}};
  return {{word:'done', text:'Done.'}};
}}
async function _watchJob(id, doc, lang, btn, orig, n){{
  try{{
    var j=await (await fetch('/api/job/'+encodeURIComponent(id))).json();
    if(j.state==='done'){{
      var v=_jobVerdict(j); btn.textContent=v.word; btn.title=v.text; btn.disabled=false;
      if(v.link && btn.parentNode && !btn.parentNode.querySelector('a.wflink')){{ var a=document.createElement('a'); a.className='wflink'; a.href=v.link; a.textContent='compare and confirm'; a.style.marginLeft='6px'; btn.parentNode.insertBefore(a, btn.nextSibling); }}   /* WITNESS_FIRST_2026_12_11 */
      _toast(doc+' ('+lang.toUpperCase()+'): '+v.text); return;
    }}
    btn.textContent = j.state==='queued' ? 'queued: after the running one' : 'translating...';
    if(n===45) _toast(doc+' ('+lang.toUpperCase()+') is still running: this button follows it; so does the Dashboard.');
  }}catch(e){{ if(n>400) {{ btn.textContent=orig; btn.disabled=false; return; }} }}
  setTimeout(function(){{ _watchJob(id, doc, lang, btn, orig, n+1); }}, n<45 ? 2000 : 10000);
}}
{_REPAIR_JS}

/* BOOKSMITH_WIRING_2026_09_12
   Selection, dispatch, and per-card state. The state endpoint is the single
   source of truth for what exists on disk; this script never infers that a
   PDF was produced from the fact that a job was started. */
var SEL = new Set();
function allDocs(){{
  return Array.from(document.querySelectorAll('.card-wrap[data-doc]'))
              .map(function(w){{ return w.getAttribute('data-doc'); }});
}}
function syncBar(){{
  var bar=document.getElementById('buildbar');
  document.getElementById('bbn').textContent=SEL.size;
  bar.style.display = SEL.size ? 'flex' : 'none';
}}
function clearSel(){{
  SEL.clear();
  document.querySelectorAll('.pickbox').forEach(function(b){{
    b.checked=false; b.closest('.card-wrap').classList.remove('sel');
  }});
  syncBar();
}}
document.addEventListener('change', function(e){{
  if(!e.target.classList.contains('pickbox')) return;
  var doc=e.target.value, wrap=e.target.closest('.card-wrap');
  if(e.target.checked){{ SEL.add(doc); wrap.classList.add('sel'); }}
  else {{ SEL.delete(doc); wrap.classList.remove('sel'); }}
  syncBar();
}});

function bsRender(s){{
  var el=document.getElementById('bs-'+s.doc);
  if(!el) return;
  var h='';
  if(s.job){{ h+='<span class="busy">building\u2026</span>'; }}
  // LIBRARY_MODES_2026_09_13 - one set of links per edition that exists,
  // instead of one link for whichever edition happened to build last. A
  // server from before this change sends no variants[]; render what it used
  // to rather than a blank card.
  var vs=(s.variants&&s.variants.length)?s.variants:null;
  if(!vs){{
    vs=[];
    if(s.pdf||s.project){{
      vs.push({{mode:'tri',label:'Trilingual',ui:s.ui,pdf:s.pdf,last:s.last}});
    }}
  }}
  var many=vs.length>1;
  vs.forEach(function(v){{
    if(v.pdf){{
      var kb=Math.round(v.pdf.bytes/1024);
      var what=(v.pdf.kind!=='book')?'layout proof':(v.output_mode==='audit'?'audit proof PDF':'PDF');
      h+='<a class="pdf" href="/api/booksmith/pdf/'+encodeURIComponent(s.doc)+
         '?mode='+encodeURIComponent(v.mode)+'" '+
         'title="'+v.label+' '+what+', '+kb+' KB, built '+v.pdf.mtime+'">'+
         '\u2b07 '+v.label+' '+what+'</a>';
    }}
    h+='<a class="bsui" target="_blank" rel="noopener" href="'+v.ui+'" '+
       'title="Open the '+v.label+' project in Booksmith to '+
       'review findings and build the reading edition">Booksmith \u2197'+
       (many?(' '+v.mode):'')+'</a>';
    if(v.last && v.last.blocked){{
      h+='<span class="warn" title="'+v.label+': '+
         (v.last.blockers||[]).join(' ').replace(/"/g,'')+'">'+
         (many?(v.label+' '):'')+'reading edition blocked</span>';
    }}
  }});
  el.innerHTML=h;
}}

var BS_TIMER=null;
async function refreshBooksmith(once){{
  var docs=allDocs();
  if(!docs.length) return;
  try{{
    var r=await fetch('/api/booksmith/state?docs='+encodeURIComponent(docs.join(',')));
    var d=await r.json();
    if(d.states) d.states.forEach(bsRender);
    var busy=(d.states||[]).some(function(s){{ return s.job; }});
    if(BS_TIMER) clearTimeout(BS_TIMER);
    if(busy && !once) BS_TIMER=setTimeout(refreshBooksmith,3000);
  }}catch(e){{ /* the dashboard may be restarting; the next tick retries */ }}
}}

async function buildSelected(){{
  if(!SEL.size) return;
  var go=document.getElementById('bbgo');
  var mode=document.getElementById('bbmode').value;
  var product=document.getElementById('bbproduct').value;
  go.disabled=true; var orig=go.textContent; go.textContent='starting\u2026';
  try{{
    var r=await fetch('/api/booksmith/build',{{method:'POST',
      headers:{{'Content-Type':'application/json'}},
      body:JSON.stringify({{docs:Array.from(SEL),mode:mode,product:product}})}});
    var d=await r.json();
    if(d.error){{ _toast(d.error); }}
    else{{
      _toast('Queued '+d.started.length+' build(s). Export, ingest, audit, then PDF \u2014 watch the cards.');
      if(d.rejected && d.rejected.length) _toast(d.rejected.length+' rejected: '+d.rejected[0].why);
      clearSel();
      setTimeout(function(){{ refreshBooksmith(); }},800);
    }}
  }}catch(e){{ _toast('Request failed: '+e); }}
  go.textContent=orig; go.disabled=false;
}}
document.addEventListener('DOMContentLoaded',function(){{ refreshBooksmith(true); }});
</script>
</body></html>"""


@app.post("/api/quick_translate")
def api_quick_translate():
    """Ad-hoc, on-demand translation of arbitrary Sanskrit into English + Hindi.

    Synchronous (the caller clicked and waits a few seconds). Uses a THROWAWAY
    in-memory DB so it never contends with the live context.db — safe to use
    even while translate/heal jobs are writing. No corpus row is touched."""
    data   = request.get_json(force=True) or {}
    text   = (data.get("text") or "").strip()
    engine = data.get("engine") or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    want   = data.get("langs") or ["en", "hi"]
    if not text:
        return jsonify({"error": "no text supplied"}), 400
    if len(text) > 8000:
        return jsonify({"error": "text too long (max 8000 chars) — translate in parts"}), 400
    try:
        import sys as _sys
        _sys.path.insert(0, str(SCRIPTS))
        from infer_mt import translate_batch
        from db_utils import ensure_schema, migrate_schema
        mem = sqlite3.connect(":memory:")
        ensure_schema(mem)
        try:
            migrate_schema(mem)
        except Exception:
            pass
        out = {}
        for lg in want:
            if lg not in ("en", "hi"):
                continue
            try:
                res = translate_batch(mem, [text], engine=engine, tgt=lg)
                out[lg] = (res[0] if res else "") or ""
            except Exception as e:
                out[lg] = f"[error: {type(e).__name__}: {e}]"
        mem.close()
        return jsonify({"engine": engine, "text": text, "translations": out})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.get("/translate")
def quick_translate_page():
    """On-demand translator: paste any Sanskrit, get English + Hindi right now."""
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Srangam &mdash; Quick Translate</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+Devanagari:wght@400;500;600&family=EB+Garamond:ital@0;1&family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58;--green:#5aaa7a;--blue:#5b9bd5}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'EB Garamond',Georgia,serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 24px;display:flex;align-items:center;gap:16px;position:sticky;top:0;z-index:10}
header a.back{color:var(--muted);font-size:12px;text-decoration:none;font-family:'Inter',sans-serif}
header a.back:hover{color:var(--gold)}
header h1{font-size:20px;color:var(--gold);font-family:'Inter',sans-serif;font-weight:700;letter-spacing:.5px}
main{max-width:1100px;margin:0 auto;padding:24px 20px 60px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px;font-family:'Inter',sans-serif;font-size:12px}
select,textarea{background:var(--card2);border:1px solid var(--border);color:var(--cream);border-radius:8px;font-size:15px}
select{padding:7px 10px;font-family:'Inter',sans-serif;font-size:12px}
textarea{width:100%;min-height:120px;padding:14px 16px;font-family:'Noto Serif Devanagari',serif;line-height:1.9;resize:vertical}
.langs{display:flex;gap:6px}
.chip{border:1px solid var(--border);border-radius:20px;padding:4px 12px;cursor:pointer;color:var(--muted);font-weight:600;user-select:none}
.chip.on{background:var(--gold);color:#000;border-color:var(--gold)}
.btn{background:linear-gradient(135deg,#3a2a0f,#2a1f0a);color:var(--gold);border:1px solid var(--gold);border-radius:8px;padding:9px 22px;font-size:14px;font-weight:700;cursor:pointer;font-family:'Inter',sans-serif}
.btn:hover{background:var(--gold);color:#000}
.btn:disabled{opacity:.5;cursor:wait}
.results{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:20px}
@media(max-width:720px){.results{grid-template-columns:1fr}}
.rescard{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:16px 18px;min-height:80px}
.rescard h3{font-family:'Inter',sans-serif;font-size:11px;text-transform:uppercase;letter-spacing:1.5px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center}
.rescard .en{color:var(--blue)} .rescard .hi{color:var(--gold)}
.res-en{font-size:16px;line-height:1.7;color:var(--cream)}
.res-hi{font-family:'Noto Serif Devanagari',serif;font-size:16px;line-height:1.95;color:var(--cream)}
.copy{font-family:'Inter',sans-serif;font-size:10px;color:var(--muted);border:1px solid var(--border);border-radius:5px;padding:2px 8px;cursor:pointer;background:transparent}
.copy:hover{color:var(--gold);border-color:var(--gold)}
.muted{color:var(--muted);font-family:'Inter',sans-serif;font-size:12px}
</style></head><body>
<header>
  <a class="back" href="/">&#8592; Dashboard</a>
  <h1>&#9889; Quick Translate</h1>
  <span class="muted">paste Sanskrit &rarr; get English + Hindi, on demand</span>
</header>
<main>
  <div class="row">
    <span class="muted">Engine</span>
    <select id="engine">
      <option value="gemini:gemini-2.5-flash">Gemini 2.5 Flash (default)</option>
      <option value="gemini:gemini-2.5-pro">Gemini 2.5 Pro (higher quality)</option>
      <option value="openai:gpt-4o">GPT-4o</option>
    </select>
    <span class="muted" style="margin-left:12px">Into</span>
    <div class="langs">
      <span class="chip on" id="chip-en" onclick="toggleLang('en')">English</span>
      <span class="chip on" id="chip-hi" onclick="toggleLang('hi')">&#2361;&#2367;&#2344;&#2381;&#2342;&#2368;</span>
    </div>
  </div>
  <textarea id="src" placeholder="Paste Devanagari Sanskrit here (a verse, a line, a paragraph)&hellip;"></textarea>
  <div class="row" style="margin-top:12px">
    <button class="btn" id="go" onclick="run()">&#9889; Translate</button>
    <span class="muted" id="status"></span>
  </div>
  <div class="results" id="results" style="display:none">
    <div class="rescard" id="card-en"><h3><span class="en">&#x1F4DC; English</span><button class="copy" onclick="copyRes('en')">copy</button></h3><div class="res-en" id="out-en"></div></div>
    <div class="rescard" id="card-hi"><h3><span class="hi">&#2361;&#2367;&#2344;&#2381;&#2342;&#2368; Hindi</span><button class="copy" onclick="copyRes('hi')">copy</button></h3><div class="res-hi" id="out-hi"></div></div>
  </div>
</main>
<script>
var LANGS = {en:true, hi:true};
function toggleLang(l){ LANGS[l]=!LANGS[l]; document.getElementById('chip-'+l).classList.toggle('on',LANGS[l]); }
function esc(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function copyRes(l){ var t=document.getElementById('out-'+l).textContent||''; navigator.clipboard && navigator.clipboard.writeText(t); }
async function run(){
  var text=document.getElementById('src').value.trim();
  var want=Object.keys(LANGS).filter(function(k){return LANGS[k];});
  if(!text){ document.getElementById('status').textContent='Enter some Sanskrit first.'; return; }
  if(!want.length){ document.getElementById('status').textContent='Pick at least one language.'; return; }
  var btn=document.getElementById('go'); btn.disabled=true;
  document.getElementById('status').textContent='Translating… (a few seconds)';
  document.getElementById('results').style.display='grid';
  document.getElementById('card-en').style.display = LANGS.en?'block':'none';
  document.getElementById('card-hi').style.display = LANGS.hi?'block':'none';
  document.getElementById('out-en').textContent=''; document.getElementById('out-hi').textContent='';
  try{
    var r=await fetch('/api/quick_translate',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text:text,engine:document.getElementById('engine').value,langs:want})});
    var d=await r.json();
    if(d.error){ document.getElementById('status').textContent='Error: '+d.error; btn.disabled=false; return; }
    var tr=d.translations||{};
    if('en' in tr) document.getElementById('out-en').textContent = tr.en || '(empty — source may be illegible)';
    if('hi' in tr) document.getElementById('out-hi').textContent = tr.hi || '(empty — source may be illegible)';
    document.getElementById('status').textContent='Done · engine '+esc(d.engine);
  }catch(e){ document.getElementById('status').textContent='Failed: '+e; }
  btn.disabled=false;
}
document.getElementById('src').addEventListener('keydown',function(e){ if((e.ctrlKey||e.metaKey)&&e.key==='Enter') run(); });
</script>
</body></html>"""


@app.get("/reader/<doc>")
def reader(doc):
    """Scholarly three-column reader: Sanskrit | English | Footnotes/Metadata."""
    doc = _validate_doc(doc)
    if not doc:
        return "Invalid document name", 400
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{doc} — Sanskrit Reader</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+Devanagari:wght@400;500;600;700&family=EB+Garamond:ital,wght@0,400;0,500;0,600;1,400;1,500&family=Inter:wght@300;400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<style>
:root{{
  --bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;
  --gold:#c9952a;--gold-dim:#c9952a50;--cream:#ede4cc;--muted:#7a6d58;
  --green:#5aaa7a;--blue:#5b9bd5;--red:#c06060;--amber:#d4852a;
  --dev-col:#e8dcc8;--en-col:#c8d4e8;--meta-col:#9aaa8a;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--cream);font-family:'EB Garamond',Georgia,serif;min-height:100vh;font-size:16px}}
/* ── Header ── */
header{{background:var(--card);border-bottom:1px solid var(--border);padding:10px 20px;display:flex;align-items:center;gap:14px;position:sticky;top:0;z-index:20;backdrop-filter:blur(8px)}}
.back{{color:var(--muted);font-size:12px;text-decoration:none;font-family:'Inter',sans-serif}}
.back:hover{{color:var(--gold)}}
h1{{font-size:17px;color:var(--gold);font-weight:600;font-family:'Inter',sans-serif;letter-spacing:.5px}}
.prog-wrap{{flex:1;max-width:240px}}
.prog-bar{{background:var(--border);border-radius:8px;height:4px;overflow:hidden}}
.prog-bar i{{display:block;height:100%;background:linear-gradient(90deg,var(--gold),var(--amber));border-radius:8px;transition:width .6s ease}}
.prog-pct{{font-size:10px;color:var(--muted);margin-top:3px;font-family:'Inter',sans-serif}}
.filter-bar{{display:flex;gap:6px;align-items:center}}
.filter-btn{{background:var(--card2);color:var(--muted);border:1px solid var(--border);border-radius:20px;padding:3px 10px;font-size:10px;cursor:pointer;font-family:'Inter',sans-serif;transition:all .2s}}
.filter-btn.active{{background:var(--gold-dim);color:var(--gold);border-color:var(--gold)}}
.lang-bar{{display:flex;gap:6px;align-items:center}}
.lang-btn{{background:var(--card2);color:var(--muted);border:1px solid var(--border);border-radius:20px;padding:3px 12px;font-size:11px;cursor:pointer;font-family:'Inter',sans-serif;transition:all .2s;font-weight:600}}
.lang-btn.active{{background:var(--gold);color:#000;border-color:var(--gold)}}
.refresh-label{{font-size:10px;color:var(--muted);font-family:'Inter',sans-serif}}
/* ── Main ── */
main{{max-width:1400px;margin:0 auto;padding:20px 16px 48px}}
/* ── Page group ── */
.page-group{{margin-bottom:40px}}
.page-label{{
  font-family:'Inter',sans-serif;font-size:10px;color:var(--muted);
  text-transform:uppercase;letter-spacing:2px;
  border-bottom:1px solid var(--border);padding-bottom:6px;margin-bottom:14px;
  display:flex;gap:12px;align-items:center
}}
.chapter-badge{{background:var(--gold-dim);color:var(--gold);border-radius:10px;padding:1px 8px;font-size:9px}}
/* ── Three-column verse card ── */
.verse-card{{
  display:grid;grid-template-columns:2fr 2fr 1fr;gap:0;
  background:var(--card);border:1px solid var(--border);border-radius:10px;
  margin-bottom:10px;overflow:hidden;transition:border-color .2s;
}}
.verse-card:hover{{border-color:var(--gold-dim)}}
.col-dev,.col-en,.col-meta{{padding:14px 16px}}
.col-dev{{border-right:1px solid var(--border);background:linear-gradient(135deg,var(--card),#1a1710)}}
.col-en{{border-right:1px solid var(--border)}}
.col-meta{{background:var(--card2);font-family:'Inter',sans-serif}}
/* ── Column labels ── */
.col-label{{font-family:'Inter',sans-serif;font-size:9px;text-transform:uppercase;letter-spacing:1.5px;margin-bottom:8px;display:flex;align-items:center;gap:6px}}
.col-label-dev{{color:var(--gold)}}
.col-label-en{{color:var(--blue)}}
.col-label-meta{{color:var(--meta-col)}}
/* ── Sanskrit text ── */
.dev-text{{font-family:'Noto Serif Devanagari',serif;font-size:15px;line-height:2.0;color:var(--dev-col);white-space:pre-wrap}}\n.ocr-var{{border-bottom:1px dotted #c9a227;cursor:help;background:rgba(201,162,39,.10)}}\n.ocr-var:hover{{background:rgba(201,162,39,.28)}}\n.src-badge{{margin-top:6px;font-size:9px;color:#8a8a8a}}\n.src-badge.src-fallback{{color:#d08a3a}}\n.var-count{{color:#c9a227}}
/* ── English text ── */
.en-text{{font-size:15px;line-height:1.75;color:var(--en-col);font-style:italic}}
.en-text em{{font-style:normal;color:var(--cream)}}
/* Localized (e.g. Hindi) translation: Devanagari face, upright, not italic. */
.hi-text{{font-family:'Noto Serif Devanagari',serif;font-size:15px;line-height:1.9;color:var(--cream)}}
.en-pending{{color:var(--muted);font-style:italic;font-size:13px;font-family:'Inter',sans-serif}}
/* LIBRARY_SCHOLAR_2026_10_16: the scholarly English above the working English */
.col-label-sch{{color:#c3a6e8}}
.sch-text{{font-size:15px;line-height:1.75;color:var(--cream);margin-bottom:6px}}
.sch-text em{{font-style:italic;color:#e8dcc8}}
.sch-by{{font-family:'Inter',sans-serif;font-size:10px;color:var(--muted);margin-bottom:12px;padding-bottom:10px;border-bottom:1px dashed var(--border)}}
.sch-by a{{color:#c3a6e8}}
.sch-st{{border-radius:4px;padding:0 6px;font-size:9px;text-transform:none;letter-spacing:0;border:1px solid var(--border)}}
.sch-st.ok{{color:var(--green);border-color:#2f6b45}}
.sch-st.mid{{color:#d9b36a;border-color:#6b5420}}
.sch-st.lo{{color:#e09a9a;border-color:#7a2f2f}}
.sch-sent{{font-size:9px;color:var(--muted);text-transform:none;letter-spacing:0}}
.en-illegible{{color:#c06060;font-style:italic;font-size:12px;font-family:'Inter',sans-serif}}
.en-source{{color:#9a8f70;font-style:italic;font-size:12px;font-family:'Inter',sans-serif}}
.tr-one-btn{{margin-top:8px;background:#3a2a0f;border:1px solid #7a5a1a;color:#e0b050;border-radius:5px;padding:4px 11px;font-size:11px;cursor:pointer;font-family:'Inter',sans-serif;font-weight:600}}
.tr-one-btn:hover{{background:var(--gold);color:#000}}
.tr-one-btn:disabled{{opacity:.6;cursor:wait}}
/* ── Metadata column ── */
.meta-row{{display:flex;flex-direction:column;gap:8px}}
.meta-item{{font-size:11px;line-height:1.4}}
.meta-key{{color:var(--muted);font-size:9px;text-transform:uppercase;letter-spacing:1px;display:block;margin-bottom:1px}}
.meta-val{{color:var(--meta-col)}}
.verse-ref-badge{{
  display:inline-block;background:var(--gold-dim);color:var(--gold);
  border-radius:4px;padding:1px 7px;font-size:11px;font-weight:600;margin-bottom:6px
}}
.type-badge{{display:inline-block;border-radius:4px;padding:1px 7px;font-size:9px;font-weight:600;text-transform:uppercase;letter-spacing:.5px}}
.type-mula{{background:#5aaa7a20;color:var(--green)}}
.type-tika{{background:#5b9bd520;color:var(--blue)}}
.type-prose{{background:#c0606020;color:var(--red)}}
.type-colophon{{background:#d4852a20;color:var(--amber)}}
.type-noise{{background:#44444420;color:#666}}
.quality-bar{{height:3px;border-radius:2px;background:var(--border);overflow:hidden;margin-top:3px}}
.quality-bar i{{display:block;height:100%;border-radius:2px}}
.iast-text{{font-family:'EB Garamond',serif;font-size:12px;color:var(--muted);margin-top:4px;line-height:1.5;word-break:break-all}}
/* ── Loading / Empty ── */
.loading{{text-align:center;padding:60px;color:var(--muted);font-family:'Inter',sans-serif;font-size:14px}}
/* ── Pagination ── */
.pagination{{display:flex;gap:8px;justify-content:center;padding:20px;align-items:center}}
.pag-btn{{background:var(--card);color:var(--gold);border:1px solid var(--border);padding:6px 18px;border-radius:6px;cursor:pointer;font-family:'Inter',sans-serif;font-size:12px;transition:all .2s}}
.pag-btn:hover{{border-color:var(--gold);background:var(--gold-dim)}}
.pag-label{{color:var(--muted);font-family:'Inter',sans-serif;font-size:12px}}
footer{{text-align:center;padding:20px;color:var(--muted);font-size:12px;font-family:'Inter',sans-serif;border-top:1px solid var(--border)}}
</style>
</head>
<body>
<header>
  <a href="/" class="back">&#8592; Dashboard</a>
  <h1 id="docTitle">{doc.replace('_',' ').title()}</h1>
  <div class="prog-wrap">
    <div class="prog-bar"><i id="progBar" style="width:0%"></i></div>
    <div class="prog-pct"><span id="progText">Loading&hellip;</span></div>
  </div>
  <div class="filter-bar">
    <button class="filter-btn active" id="filter-all"    onclick="setFilter('')">All</button>
    <button class="filter-btn"        id="filter-mula"   onclick="setFilter('mula')">M&#363;la</button>
    <button class="filter-btn"        id="filter-tika"   onclick="setFilter('tika')">&#7788;&#299;k&#257;</button>
    <button class="filter-btn"        id="filter-prose"  onclick="setFilter('prose')">Prose</button>
  </div>
  <div class="lang-bar" id="langBar" title="Translation language"></div>
  <span class="refresh-label" id="refreshLabel">Auto &#8635;</span>
</header>
<main id="main"><div class="loading">Loading passages&hellip;</div></main>
<footer>Sanskrit Automaton v2 &mdash; Scholarly Reader &mdash; {doc}</footer>
<script>
const DOC = {json.dumps(doc)};
let currentPage = 1; const LIMIT = 50;
let refreshTimer = null; let activeFilter = '';
let activeLang = 'en';
const LANG_LABELS = {{ en: '&#x1F4DC; English', hi: '&#2361;&#2367;&#2344;&#2381;&#2342;&#2368; Hindi', sa: '&#2360;&#2306;&#2360;&#2381;&#2325;&#2371;&#2340;' }};
const LANG_SHORT  = {{ en: 'EN', hi: '&#2361;&#2367;', sa: 'SA' }};

function renderLangBar(available, current){{
  const bar = document.getElementById('langBar');
  if (!available || available.length <= 1){{ bar.innerHTML=''; return; }}
  bar.innerHTML = available.map(function(l){{
    const cls = 'lang-btn' + (l === current ? ' active' : '');
    const lab = LANG_SHORT[l] || String(l).toUpperCase();
    return '<button class="'+cls+'" onclick="setLang(\\''+l+'\\')" title="'+(LANG_LABELS[l]||l)+'">'+lab+'</button>';
  }}).join('');
}}

function setLang(l){{
  if (l === activeLang) return;
  activeLang = l;
  loadPage(1);
}}

// Garbage-OCR heuristic: low Devanagari density with notable Latin noise means
// the SOURCE is unreadable, so an empty translation is correct — the fix is
// re-OCR, not re-translation. We surface that instead of offering a translate.
function looksIllegible(t){{
  if (!t) return false;
  var s = String(t);
  var dev = (s.match(/[ऀ-ॿ]/g) || []).length;
  var lat = (s.match(/[A-Za-z]/g) || []).length;
  var tot = s.replace(/\\s/g,'').length || 1;
  return (dev / tot) < 0.45 && lat > 6;
}}

// Coherent English SOURCE (book front-matter, title pages, editorial prefaces like the
// Ballantyne "ADVERTISEMENT"). This is NOT garbled OCR — it is legible English that
// simply needs no Sanskrit->English translation. Distinguished from illegible Sanskrit
// so it is labelled honestly instead of flagged for re-OCR (2026-08-28).
// ---- apparatus criticus -------------------------------------------------
// Vision is the source of record, but it is not always right: on this corpus
// Tesseract carried the correct reading roughly one time in nine (तरुण where
// vision wrote the non-word तरुश). merge_ocr_sources.py keeps the losing
// reading; this marks the word so a reader can see a machine made a choice.
function markVariants(text, rawVariants){{
  const safe = esc(text || '');
  if (!rawVariants) return safe;
  let vs;
  try {{ vs = JSON.parse(rawVariants); }} catch(e) {{ return safe; }}
  if (!Array.isArray(vs) || !vs.length) return safe;
  let out = safe;
  vs.slice(0, 40).forEach(function(d){{
    if (!d || !d.v || !d.t) return;
    const v = esc(d.v), t = esc(d.t);
    if (out.indexOf(v) < 0) return;
    out = out.split(v).join(
      '<span class="ocr-var" title="Tesseract read: ' + t +
      '  (similarity ' + (d.sim != null ? d.sim : '?') + ')">' + v + '</span>');
  }});
  return out;
}}

function engineBadge(p){{
  const e = p.ocr_engine || '';
  let vn = 0;
  try {{ const a = JSON.parse(p.ocr_variants || '[]'); vn = Array.isArray(a) ? a.length : 0; }} catch(_){{}}
  if (!e && !vn) return '';
  let cls = 'src-vision', label = 'vision OCR';
  if (e === 'tesseract-fallback') {{ cls = 'src-fallback'; label = 'Tesseract fallback \u2014 vision failed here'; }}
  else if (e && e.indexOf('gemini-vision') !== 0) {{ cls = 'src-other'; label = esc(e); }}
  return '<div class="src-badge ' + cls + '">' + label +
         (vn ? ' &middot; <span class="var-count">' + vn + ' engine disagreement' + (vn===1?'':'s') + '</span>' : '') +
         '</div>';
}}

// LIBRARY_SCHOLAR_2026_10_16: a verse's scholarly English (scholar_translate.py) above its working English, with its
// status and a link to its notes and checks on /scholar/<doc>. The working English below it is what the site shows.
function scholarHtml(p){{
  var s = p.scholar;
  if (!s || !s.translation) return '';
  var st = s.review === 'accept' ? 'accepted by a person' : (s.review === 'reject' ? 'rejected by a person'
           : String(s.status || '').replace('_', ' '));
  var cls = (s.review === 'accept' || (s.status === 'passed' && s.review !== 'reject')) ? 'ok'
            : ((s.status === 'source_doubt' || s.review === 'reject') ? 'lo' : 'mid');
  var eng = String(s.engine || '').split(':').pop();
  var txt = esc(s.translation).replace(/\\*([^*\\n]{{1,80}})\\*/g, '<em>$1</em>');
  return '<div class="col-label col-label-sch">&#128220; Scholarly English <span class="sch-st ' + cls + '">' + esc(st)
       + '</span>' + (s.sentence ? '<span class="sch-sent" title="one Sanskrit sentence over these verses">sentence '
       + esc(s.sentence) + '</span>' : '') + '</div><div class="sch-text">' + txt + '</div>'
       + '<div class="sch-by">' + esc(eng) + ' &middot; <a href="' + esc(s.href) + '" target="_blank">its notes and '
       + 'checks</a></div>';
}}

function looksEnglish(t){{
  if (!t) return false;
  var s = String(t);
  var lat = (s.match(/[A-Za-z]/g) || []).length;
  var dev = (s.match(/[ऀ-ॿ]/g) || []).length;
  var letters = lat + dev || 1;
  if (lat/letters < 0.85 || lat < 12) return false;   // Latin-dominant, enough text
  var lc = ' ' + s.toLowerCase().replace(/[^a-z]+/g,' ') + ' ';
  var words = [' the ',' of ',' and ',' to ',' in ',' is ',' was ',' this ',' that ',
               ' with ',' by ',' for ',' as ',' which ',' work ',' published ',' edited ',
               ' commentary ',' following ',' printed ',' society ',' college ',' preface ',
               ' aphorisms ',' oriental ',' collection '];
  var hits = 0; for (var i=0;i<words.length;i++){{ if (lc.indexOf(words[i])>=0) hits++; }}
  return hits >= 3;                                    // >=3 common English words = coherent English
}}

// On-demand translate of ONE verse into the active language; saves to the corpus.
async function translateVerse(page, idx, btn){{
  btn.disabled = true; var old = btn.innerHTML; btn.innerHTML = '&#8987; translating&hellip;';
  try{{
    var r = await fetch('/api/translate-one', {{method:'POST', headers:{{'Content-Type':'application/json'}},
      body: JSON.stringify({{doc: DOC, page_no: page, idx: idx, lang: activeLang}})}});
    var j = await r.json();
    if (j.error){{ btn.innerHTML = old; btn.disabled = false; alert('Translate: ' + j.error); return; }}
    await pollOne(j.job);
    loadPage(currentPage);
  }} catch(e){{ btn.innerHTML = old; btn.disabled = false; }}
}}

async function pollOne(jid){{
  for (var i = 0; i < 150; i++){{
    await new Promise(function(res){{ setTimeout(res, 2000); }});
    try{{ var j = await (await fetch('/api/job/' + jid)).json(); if (!j.running) return; }}
    catch(e){{ return; }}
  }}
}}

function esc(s){{ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}

function chandas_display(c){{
  const map = {{
    anustubh:'Anu&#7779;&#7789;ubh (8&#215;4)',
    tristubh:'Tri&#7779;&#7789;ubh (11&#215;4)',
    jagati:'Jagat&#299; (12&#215;4)',
    sardula_vikridata:'&#346;&#257;rd&#363;lavikr&#299;&#7693;ita',
    malini:'M&#257;lin&#299;',
    vasantatilaka:'Vasantatilak&#257;',
    sloka:'&#346;loka',
  }};
  return map[c] || c || '';
}}

function quality_color(q){{
  if (!q && q!==0) return '#444';
  if (q >= 0.7) return '#5aaa7a';
  if (q >= 0.4) return '#d4852a';
  return '#c06060';
}}

function setFilter(f){{
  activeFilter = f;
  document.querySelectorAll('.filter-btn').forEach(function(b){{ b.classList.remove('active'); }});
  document.getElementById('filter-' + (f||'all')).classList.add('active');
  loadPage(1);
}}

async function loadPage(p){{
  currentPage = p;
  try{{
    let url = '/api/passages/' + DOC + '?page=' + p + '&limit=' + LIMIT + '&lang=' + activeLang;
    if (activeFilter) url += '&text_type=' + activeFilter;
    const r = await fetch(url);
    const d = await r.json();
    if (d.error){{ document.getElementById('main').innerHTML='<div class="loading">Error: '+esc(d.error)+'</div>'; return; }}
    // Sync to the language the server actually served (falls back to 'en' if the
    // requested track has no rows) and (re)draw the switcher from availability.
    activeLang = d.lang || 'en';
    renderLangBar(d.available_langs || ['en'], activeLang);
    const pct = d.total ? Math.round(100*d.translated/d.total) : 0;
    document.getElementById('progBar').style.width = pct + '%';
    document.getElementById('progText').textContent = d.translated + '/' + d.total + ' translated (' + pct + '%)';
    if (d.scholar_count) document.getElementById('progText').textContent += ' ' + String.fromCharCode(183) + ' '
        + d.scholar_count + ' in scholarly English';   // LIBRARY_SCHOLAR_2026_10_16

    let html = '';
    let curPage = null; let curChapter = null;
    d.passages.forEach(function(p){{
      // Page group header
      if (p.page_no !== curPage){{
        if (curPage !== null) html += '</div>';
        let chBadge = '';
        if (p.chapter && p.chapter !== curChapter){{
          curChapter = p.chapter;
          chBadge = '<span class="chapter-badge">Adhy&#257;ya ' + esc(p.chapter) + '</span>';
        }}
        html += '<div class="page-group"><div class="page-label">Page ' + p.page_no + chBadge + '</div>';
        curPage = p.page_no;
      }}

      const hasTr = p.translation && p.translation.trim();
      const ttype = p.text_type || 'mula';
      const ref   = p.verse_ref;
      const chan  = p.chandas;
      const qual  = p.quality_score;      // SOURCE: OCR/Devanagari cleanliness
      const tqa   = p.translation_qa;     // TRANSLATION: structural QA of the rendering
      const iast  = p.iast;

      // Type badge
      const typeBadge = '<span class="type-badge type-' + esc(ttype) + '">' + esc(ttype) + '</span>';

      // Quality bar
      const qPct = qual ? Math.round(qual * 100) : 0;
      const qColor = quality_color(qual);
      const qBar = '<div class="quality-bar"><i style="width:'+qPct+'%;background:'+qColor+'"></i></div>';

      // Build metadata column
      let metaHtml = '<div class="meta-row">';
      if (ref) metaHtml += '<div class="verse-ref-badge">&#2383; ' + esc(ref) + '</div>';
      metaHtml += typeBadge;
      if (chan){{
        metaHtml += '<div class="meta-item"><span class="meta-key">Chandas</span><span class="meta-val">' + chandas_display(chan) + '</span></div>';
      }}
      if (qual !== null && qual !== undefined){{
        // Labelled "Source OCR", not bare "Quality": this measures the SANSKRIT SOURCE's
        // OCR cleanliness, NOT the translation. Conflating the two misleads the reader
        // (see /methodology). Translation QA is shown separately below (2026-08-28).
        metaHtml += '<div class="meta-item" title="Source OCR cleanliness: Devanagari density + verse punctuation. NOT a translation score — see Quality methodology.">'
                 + '<span class="meta-key">Source OCR ' + qPct + '%</span>' + qBar + '</div>';
      }}
      // Separate, explicitly-named TRANSLATION quality — shown only when a translation
      // exists, so the two axes are never confused with each other.
      if (hasTr && tqa !== null && tqa !== undefined){{
        var tPct = Math.round(tqa * 100);
        var tCol = quality_color(tqa);
        metaHtml += '<div class="meta-item" title="Structural QA of the translation (length band, residue, truncation). Structural soundness, not certified semantic fidelity — see Quality methodology.">'
                 + '<span class="meta-key">Translation QA ' + tPct + '%</span>'
                 + '<div class="quality-bar"><i style="width:'+tPct+'%;background:'+tCol+'"></i></div></div>';
      }}
      if (iast && iast.trim()){{
        metaHtml += '<div class="iast-text">' + esc(iast.substring(0,120)) + (iast.length>120?'&hellip;':'') + '</div>';
      }}
      metaHtml += '</div>';

      html += '<div class="verse-card">' +
        // Column 1: Sanskrit Devanagari
        '<div class="col-dev">' +
          '<div class="col-label col-label-dev">&#2344;&#2350;&#2307; Sanskrit</div>' +
          '<div class="dev-text">' + markVariants(p.text, p.ocr_variants) + '</div>' +
          engineBadge(p) +
        '</div>' +
        // Column 2: translation (English or localized, e.g. Hindi)
        '<div class="col-en">' +
          scholarHtml(p) +
          '<div class="col-label col-label-en">' + (LANG_LABELS[activeLang] || activeLang) + (p.scholar ? ' &middot; the working English' : '') + '</div>' +
          (hasTr
            ? '<div class="' + (activeLang === 'en' ? 'en-text' : 'hi-text') + '">' + esc(p.translation) + '</div>'
            : ((ttype === 'frontmatter' || ttype === 'noise')
                ? '<div class="en-source">&#128196; The edition&#39;s own matter (front matter, noise, or its translation or commentary in a modern language): not the Sanskrit, so not translated</div>'
                : looksEnglish(p.text)
                ? '<div class="en-source">&#128196; Source is English &mdash; no translation needed</div>'
                : looksIllegible(p.text)
                ? '<div class="en-illegible">&#9888; Source illegible &mdash; needs re-OCR, not translation</div>'
                : '<div class="en-pending">&#x231B; Not yet translated' + (p.scholar ? ' (the working English, which the site shows)' : '') + '</div>'
                  + '<button class="tr-one-btn" onclick="translateVerse(' + p.page_no + ',' + p.idx + ',this)">&#9889; Translate to ' + (LANG_SHORT[activeLang] || String(activeLang).toUpperCase()) + '</button>')) +
        '</div>' +
        // Column 3: Metadata / Footnotes
        '<div class="col-meta">' +
          '<div class="col-label col-label-meta">&#x1F4CC; Notes</div>' +
          metaHtml +
        '</div>' +
      '</div>';
    }});
    if (curPage !== null) html += '</div>';
    if (d.passages.length === 0) html = '<div class="loading">No passages found for this filter. Try "All".</div>';

    // Pagination
    const totalPages = Math.ceil(d.total / LIMIT);
    if (totalPages > 1){{
      html += '<div class="pagination">';
      if (currentPage > 1) html += '<button class="pag-btn" onclick="loadPage('+(currentPage-1)+')">&#8592; Prev</button>';
      html += '<span class="pag-label">Page ' + currentPage + ' / ' + totalPages + '</span>';
      if (currentPage < totalPages) html += '<button class="pag-btn" onclick="loadPage('+(currentPage+1)+')">Next &#8594;</button>';
      html += '</div>';
    }}
    document.getElementById('main').innerHTML = html;
  }} catch(e){{
    document.getElementById('main').innerHTML = '<div class="loading">Error: ' + esc(String(e)) + '</div>';
  }}
}}

function scheduleRefresh(){{
  if (refreshTimer) clearTimeout(refreshTimer);
  refreshTimer = setTimeout(function(){{ loadPage(currentPage); scheduleRefresh(); }}, 30000);
}}

loadPage(1);
scheduleRefresh();
</script>
</body>
</html>"""





# ──────────────────────────────────────────────────────────────────────────────
# Ask the Corpus — retrieval-augmented Q&A over the growing translations.
# FTS retrieves the most relevant translated verses; the chosen Gemini model
# answers USING ONLY those verses and cites each with a [doc verse_ref] tag.
# Read-only on the DB (safe while jobs write); the translation engine is untouched.
# ──────────────────────────────────────────────────────────────────────────────
_ASK_STOP = set(
    "the a an of to and or in on at for with is are was were be by that this those "
    "these he she it they his her its their who whom which what when where why how "
    "did do does said say once also then thus there here into from as not but".split()
)
try:                                   # reuse the engine's safety config if importable
    from infer_mt import _GEMINI_SAFETY as _ASK_SAFETY
except Exception:
    _ASK_SAFETY = None

_ASK_TOKEN_RE = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ'ऀ-ॿ]+")

def _ask_fts_query(q: str):
    toks = [t for t in _ASK_TOKEN_RE.findall((q or "").lower())
            if len(t) >= 3 and t not in _ASK_STOP]
    if not toks:
        return None
    return " OR ".join('"%s"' % t.replace('"', '') for t in toks[:12])

def _ask_withdrawn(con=None) -> set:
    """PATH_2026_10_12: the texts withdrawn from the site (repair_text.py --withdraw) are left out of Ask here too;
    the register beside the database asked (as the Library reads it), else data/."""
    try:
        folder = None
        if con is not None:
            f = (con.execute("PRAGMA database_list").fetchone() or (None, None, ""))[2]
            folder = pathlib.Path(f).parent if f else None
        return {d for d, r in _source_verdicts(folder).items() if r.get("status") == "withdrawn"}
    except Exception:
        return set()


def _ask_retrieve(con, q, k=12):
    m = _ask_fts_query(q)
    if not m:
        return []
    try:
        rows = con.execute(
            """SELECT d.code, p.verse_ref, p.page_no, p.idx, p.translation
               FROM passages_fts f
               JOIN passages p ON p.rowid = f.rowid
               JOIN docs d ON d.id = p.doc_id
               WHERE passages_fts MATCH ?
                 AND TRIM(COALESCE(p.translation,'')) <> ''
                 AND d.code NOT LIKE '%-RETIRED'
                 AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')   -- ASK_NOISE_2026_10_07
               ORDER BY bm25(passages_fts) LIMIT ?""",
            (m, k),
        ).fetchall()
        wd = _ask_withdrawn(con)   # PATH_2026_10_12
        return [r for r in rows if r[0] not in wd]
    except sqlite3.OperationalError:
        return []


_ASK_VEC_CACHE = {}   # ASK_VECTOR_CACHE_2026_10_04: {key, ids, mat}
_ASK_QV = {}          # BRAIN_ITEMS_2026_10_07: question -> (model, normalised vector), briefly


def _ask_brain_items(con, q, data):
    """BRAIN_ITEMS_2026_10_07: approved stories, found episodes and approved images close to the
    question, from brain_items (scripts/brain_items.py). [] when there is no such index."""
    got = _ASK_QV.pop(q, None)
    if not got:
        return []
    try:
        import brain_items as _bi
        try:
            k = max(0, min(6, int(data.get("k_editorial", 3))))
        except (TypeError, ValueError):
            k = 3
        return _bi.retrieve(con, got[1], got[0], k=k, include_drafts=True if data.get("drafts") else None)
    except Exception as e:
        print(f"[ask] editorial items skipped: {type(e).__name__}: {e}")
        return []


def _ask_semantic_retrieve(con, q, k=12):
    """Vector (meaning-based) retrieval using passage_embeddings, if it exists
    and is populated. Returns a list of (code, verse_ref, page, idx, translation)
    ranked by cosine similarity, or None to signal 'fall back to keyword FTS'.
    Read-only; brute-force cosine over ~10^4 vectors is a few ms."""
    try:
        if not con.execute("SELECT COUNT(*) FROM passage_embeddings").fetchone()[0]:
            return None
    except sqlite3.OperationalError:
        return None                      # table not built yet → FTS fallback
    try:
        import numpy as np
        import google.generativeai as genai
    except Exception:
        return None
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    row = con.execute("SELECT model, dim FROM passage_embeddings "
                      "GROUP BY model ORDER BY COUNT(*) DESC LIMIT 1").fetchone()
    if not row:
        return None
    model, dim = row[0], int(row[1] or 0)
    try:
        genai.configure(api_key=key)
        res = genai.embed_content(model=model, content=q, task_type="retrieval_query")
        try:   # METER_GATES_2026_10_04: about $0.000001 a question, but recorded like any paid call
            from usage_meter import meter as _meter
            _dbf = (con.execute("PRAGMA database_list").fetchone() or (None, None, ""))[2]
            if _dbf:   # the file this question was asked of, never a default path
                _meter(kind="ask_embed", doc="", engine=model, in_chars=len(q), units=1, db=_dbf)
        except Exception:
            pass
        qv = np.asarray(res["embedding"] if isinstance(res, dict) else res.embedding,
                        dtype="float32")
    except Exception:
        return None                      # query-embed failed → FTS fallback
    n = float(np.linalg.norm(qv))
    if n > 0:
        qv = qv / n
    _ASK_QV[q] = (model, qv)   # BRAIN_ITEMS_2026_10_07: the same vector finds editorial items, no second call
    while len(_ASK_QV) > 64:
        _ASK_QV.pop(next(iter(_ASK_QV)))
    # ASK_VECTOR_CACHE_2026_10_04: read the matrix once; rebuild only when the index changes.
    _sig = con.execute("SELECT COUNT(*), MAX(updated_at) FROM passage_embeddings WHERE model=?",
                       (model,)).fetchone()
    _key = (model, dim, _sig[0], _sig[1])
    if _ASK_VEC_CACHE.get("key") != _key:
        ids, mats = [], []
        for pid, blob in con.execute(
                "SELECT passage_id, vec FROM passage_embeddings WHERE model=?", (model,)):
            v = np.frombuffer(blob, dtype="float32")
            if dim and v.shape[0] != dim:
                continue
            ids.append(pid); mats.append(v)
        if not ids:
            return None
        _ASK_VEC_CACHE.clear()
        _ASK_VEC_CACHE.update(key=_key, ids=ids, mat=np.vstack(mats))
    ids = _ASK_VEC_CACHE["ids"]
    sims = _ASK_VEC_CACHE["mat"] @ qv    # both L2-normalised → dot == cosine
    order = np.argsort(-sims)[: k * 3 + 64]   # over-fetch, then filter retired and noise (ASK_NOISE_2026_10_07)
    top_ids = [ids[j] for j in order]
    ph = ",".join("?" * len(top_ids))
    got = {r[0]: r for r in con.execute(
        f"""SELECT p.id, d.code, p.verse_ref, p.page_no, p.idx, p.translation
            FROM passages p JOIN docs d ON d.id = p.doc_id
            WHERE p.id IN ({ph}) AND d.code NOT LIKE '%-RETIRED'
              AND COALESCE(p.text_type,'mula') NOT IN ('noise','frontmatter')   -- ASK_NOISE_2026_10_07
              AND TRIM(COALESCE(p.translation,'')) <> ''""", top_ids)}
    out, wd = [], _ask_withdrawn(con)   # PATH_2026_10_12: withdrawn texts left out
    for pid in top_ids:
        r = got.get(pid)
        if r and r[1] not in wd:
            out.append((r[1], r[2], r[3], r[4], r[5]))
        if len(out) >= k:
            break
    return out or None


def _ask_enrich(db, sources):
    """ASK_UI_2026_10_22: what the Ask page shows beside each verse it cites, read from the same database, free and
    read-only: the Sanskrit (Devanagari, and IAST where stored), the scholarly English where it passed (or was accepted)
    and its Sanskrit is unchanged since, the names the passage names, the engines, and the text's state in the register
    (data/source_verdicts.jsonl). The model is sent nothing more than before: the answer is as before (phase A1,
    ask-v2, is where the model reads more). Never stops Ask: on any error the sources stay as they were."""
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    except Exception:
        return
    try:
        tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cols = {r[1] for r in con.execute("PRAGMA table_info(passages)")}
        sh = None
        if "scholar_translations" in tabs:
            try:
                sh = _scholar_st().src_hash
            except Exception:
                sh = None
        try:
            _f = (con.execute("PRAGMA database_list").fetchone() or (None, None, ""))[2]
            reg = _source_verdicts(pathlib.Path(_f).parent if _f else None)
        except Exception:
            reg = {}
        pick = ", ".join(["p.id", "p.text"] + [("p.%s" % c if c in cols else "NULL") for c in ("iast", "engine", "ocr_engine")])
        q = ("SELECT %s FROM passages p JOIN docs d ON d.id = p.doc_id WHERE d.code = ? AND p.page_no = ? AND p.idx = ? "
             "LIMIT 1" % pick)
        names = "entity_mentions" in tabs and "entities" in tabs
        for s in sources:
            if s.get("kind") or s.get("link"):
                continue                      # an editorial item: its own page shows it
            r = con.execute(q, (s.get("doc"), s.get("page_no"), s.get("idx"))).fetchone()
            if not r:
                continue
            pid, text, iast, mt, ocr = r
            s["pid"] = pid
            s["sanskrit"] = (text or "")[:700]
            if iast:
                s["iast"] = str(iast)[:700]
            if mt:
                s["mt"] = mt
            if ocr:
                s["ocr"] = ocr
            s["witness"] = "__w_" in str(s.get("doc") or "")
            st = reg.get(s.get("doc"))
            if st:
                s["state"] = st.get("status")
            if sh is not None:
                row = con.execute("SELECT translation, status, review_verdict, src_hash, engine FROM scholar_translations "
                                  "WHERE passage_id = ? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
                if (row and (row[0] or "").strip() and row[3] == sh(text) and row[2] != "reject"
                        and (row[1] == "passed" or row[2] == "accept")):
                    s["scholar"] = row[0][:1200]
                    s["scholar_engine"] = row[4] or ""
                    s["scholar_state"] = "accepted" if row[2] == "accept" else "passed"
            if names:
                s["names"] = [{"name": c, "kind": k or ""} for c, k in con.execute(
                    "SELECT e.canonical, e.kind FROM entity_mentions m JOIN entities e ON e.id = m.entity_id "
                    "WHERE m.passage_id = ? GROUP BY e.id ORDER BY CASE e.kind WHEN 'person' THEN 0 WHEN 'deity' THEN 1 "
                    "WHEN 'place' THEN 2 ELSE 3 END, e.canonical LIMIT 8", (pid,))]
    except Exception as e:
        print(f"[ask] the sources were not enriched: {type(e).__name__}: {e}")
    finally:
        con.close()


_ASK_SYSTEM = (
    "You are a careful scholar of Sanskrit scripture. Answer the user's question "
    "USING ONLY the numbered passages provided, which are English translations of "
    "verses from a Sanskrit corpus. Cite every claim with the passage's bracket tag "
    "exactly as given, e.g. [MBh01 1.1.0]. If the passages do not contain the answer, "
    "say so plainly instead of inventing one. Be concise, precise, and scholarly; do "
    "not add outside knowledge unless you clearly label it as background context."
    # BRAIN_ITEMS_2026_10_07
    " Items labelled EDITORIAL (a retelling, an episode pointer or an illustration) were made from this corpus "
    "by the project; they are not scripture. Ground every claim in the passages, and cite an editorial item only "
    "for what it adds, such as where an episode is told or that a retelling or picture of it exists."
)

# ASK_PROF_2026_10_23: the Professor (BRAIN_PATH B4, RELATIONS_AND_ASK A1). Asked with mode "professor", Ask
# gives the model more than the working English: the scholarly English where a verse has it (else the working), the
# IAST, the names the verses name and whom our texts name them with (entity_links), what Raychaudhuri's Political
# History says of those names (data/shelf/claims.db), and the relations the indexes state of them, already checked
# (data/shelf/kin.db). Each statement of a scholar or an index is numbered [S1] ... and the model cites it so. All
# read-only and free; the one paid call is the answer, metered as "ask_prof". Without the shelf's files the Professor
# answers from the verses and the links alone, and says so.
_ASK_SYSTEM_PROF = (
    "You are the corpus's professor: a historian of ancient India and a scholar of Sanskrit, with the translator's "
    "discipline (every word answerable to the text, a note where the text is uncertain) and the historian's method "
    "(synchronisms, genealogies, the comparison of sources). Answer the question USING ONLY the evidence given: the "
    "numbered PASSAGES (verses of our corpus, cited by their bracket tag exactly as given, e.g. [MBh01 1.89.47]), the "
    "NAMES (whom our texts name together, and how often), and the SCHOLARS AND INDEXES (statements of printed "
    "scholarship, cited by their number, e.g. [S2]). Keep three things apart and say which is which: what the verses "
    "themselves say; what the scholars and the indexes state; what you infer from them, and how firm each inference "
    "is. Where a scholar or an index and the verses differ, say so. Attribute to a scholar only what the SCHOLARS AND "
    "INDEXES list gives; never quote or paraphrase a scholar from memory, and do not speak as any real person. If the "
    "evidence does not answer the question, say so plainly and name what would settle it (a text the scholars cite "
    "that is not among the passages). Begin with a short answer, then the evidence and the reasoning. English, "
    "precise and plain; Sanskrit names in IAST. "
    # ASK_HOMONYM_2026_10_24: the indexes number the persons who share a name; one of our names stands for them all
    "A name with a number, as Janamejaya (II) or Jaratkaru[2], is one of several persons of that name in its index "
    "(the entry is given as s.v.): keep each numbered person apart, never join two of them into one life or one line "
    "of descent, and say which person a statement is about."
)
_PROF_SHELF = {"pui": "Purana Index (Dikshitar)", "vei": "Vedic Index (Macdonell and Keith)",
               "inm": "Soerensen, Index to the Mahabharata"}
_PROF_CLAIM_RELS = ("contemporary_of", "son_of", "father_of", "pupil_of", "teacher_of", "priest_of", "king_of",
                    "successor_of", "predecessor_of", "brother_of", "descendant_of", "ancestor_of", "married",
                    "capital_of", "fought", "defeated", "dated_to")
# ASK_ROOM_2026_10_28: the room the model is given, its thinking included. gemini-2.5-flash counts its thinking inside
# max_output_tokens: at 3,072 the Professor's thinking took about 2,900 tokens and its answer was cut after about 130
# (28 Oct: two answers of 545 and 423 characters, 3,068 tokens each in usage_log). The room is a ceiling, not a cost:
# an answer is billed for the tokens it uses (at most about $0.04 at 16,384).
_ASK_ROOM = {"professor": 16384, "verses": 6144}


def _ask_text(resp) -> str:
    """ASK_ROOM_2026_10_28: the answer's text; "" when the reply holds no part (the SDK's .text raises then, as when
    the limit is reached inside the thinking), instead of an error for the whole question."""
    try:
        return (resp.text or "").strip()
    except Exception:
        try:
            return "".join(getattr(p, "text", "") or "" for p in resp.candidates[0].content.parts).strip()
        except Exception:
            return ""


def _ask_cut(resp) -> bool:
    """ASK_ROOM_2026_10_28: whether the model stopped at the length limit (finish reason MAX_TOKENS, 2)."""
    try:
        fr = resp.candidates[0].finish_reason
    except Exception:
        return False
    name = getattr(fr, "name", None)
    if isinstance(name, str):
        return name == "MAX_TOKENS"
    try:
        return int(fr) == 2
    except (TypeError, ValueError):
        return str(fr).upper().endswith("MAX_TOKENS")


def _ask_scholarly(db, sources, max_names=8, per_name=3, max_items=24):
    """ASK_PROF_2026_10_23: {"names": [{name, kind, in_sources, together: [{name, passages, texts}]}],
    "items": [{n: "S1", kind: "claim"|"index", about, source, where, text, note}], "read": {...}}: read-only."""
    out = {"names": [], "items": [], "read": {"links": False, "claims": False, "indexes": False}}
    pids = [s["pid"] for s in sources if s.get("pid")]
    if not pids:
        return out
    ids, shelf = [], pathlib.Path(db).resolve().parent / "shelf"
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    except Exception:
        return out
    try:
        _f = (con.execute("PRAGMA database_list").fetchone() or (None, None, ""))[2]
        if _f:   # the shelf beside the database asked, as _ask_withdrawn finds the register
            shelf = pathlib.Path(_f).parent / "shelf"
        tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"entity_mentions", "entities"} <= tabs:
            return out
        ph = ",".join("?" * len(pids))
        top = con.execute(
            "SELECT m.entity_id, e.canonical, e.kind, COUNT(DISTINCT m.passage_id) FROM entity_mentions m "
            "JOIN entities e ON e.id = m.entity_id WHERE m.passage_id IN (%s) GROUP BY m.entity_id "
            "ORDER BY COUNT(DISTINCT m.passage_id) DESC, CASE e.kind WHEN 'person' THEN 0 ELSE 1 END, e.canonical "
            "LIMIT ?" % ph, pids + [max_names]).fetchall()
        links = "entity_links" in tabs
        out["read"]["links"] = links
        for eid, canon, kind, n in top:
            nb = []
            if links:
                nb = con.execute(
                    "SELECT e.canonical, l.passages, l.texts FROM entity_links l JOIN entities e ON e.id = "
                    "(CASE WHEN l.a = ? THEN l.b ELSE l.a END) WHERE (l.a = ? OR l.b = ?) AND l.rel = 'together' "
                    "ORDER BY l.passages DESC, e.canonical LIMIT 5", (eid, eid, eid)).fetchall()
            ids.append((eid, canon))
            out["names"].append({"name": canon, "kind": kind or "", "in_sources": n,
                                 "together": [{"name": c, "passages": p, "texts": t} for c, p, t in nb]})
    except Exception as e:
        print(f"[ask] the names were not read: {type(e).__name__}: {e}")
    finally:
        con.close()
    items, seen = [], set()
    cp = shelf / "claims.db"
    if ids and cp.exists():
        try:
            c2 = sqlite3.connect(cp.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                rels = ",".join("'%s'" % r for r in _PROF_CLAIM_RELS)
                works = {}   # ASK_ROOM_2026_10_28: each claim cited by its own work
                if c2.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='claim_works'").fetchone():
                    _wc = {r[1] for r in c2.execute("PRAGMA table_info(claim_works)")}
                    if {"code", "author", "title", "year", "licence"} <= _wc:
                        for _c, _a, _t, _y, _l in c2.execute("SELECT code, author, title, year, licence FROM claim_works"):
                            works[_c] = {"author": _a, "title": _t, "year": _y, "licence": _l}
                for eid, canon in ids:
                    for cid, printed, rel, claim, stance, hedge, work in c2.execute(
                            "SELECT DISTINCT c.id, c.printed, c.relation, c.claim, c.stance, c.hedge, c.work FROM claim_links l "
                            "JOIN claims c ON c.id = l.claim_id WHERE l.entity_id = ? AND c.read_id IN (SELECT MAX(id) "
                            "FROM claim_reads WHERE status = 'ok' GROUP BY work, pdf_page) ORDER BY CASE WHEN "
                            "c.relation IN (%s) THEN 0 ELSE 1 END, c.id LIMIT ?" % rels, (eid, per_name)):
                        if ("c", cid) in seen:
                            continue
                        seen.add(("c", cid))
                        # ASK_ROOM_2026_10_28: the claim's own work (claims.db's claim_works); a work not in the
                        # public domain is marked as private reading (the Professor runs on this PC only, and
                        # index_sync.py sends only the public-domain works to the site)
                        _w = works.get(work) or {}
                        _wn = ("Raychaudhuri, Political History of Ancient India (1923)" if work == "phai1923" else
                               "%s, %s (%s)" % (_w.get("author") or "?", _w.get("title") or work, _w.get("year") or "?")
                               if _w else str(work or "a scholar's work"))
                        _wp = ("" if str(_w.get("licence") or "public domain").lower().startswith("public domain") else
                               "in copyright: private reading on this PC, never on the site")
                        items.append({"kind": "claim", "about": canon,
                                      "source": _wn,
                                      "where": "p. %s" % (printed or "?"), "text": claim or "",
                                      "note": ", ".join(x for x in (stance, hedge, _wp) if x)})
                out["read"]["claims"] = True
            finally:
                c2.close()
        except Exception as e:
            print(f"[ask] the claims were not read: {type(e).__name__}: {e}")
    kp = shelf / "kin.db"
    if ids and kp.exists():
        try:
            c3 = sqlite3.connect(kp.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                for eid, canon in ids:
                    for kid, src, head, subj, rel, obj, words, refs, verdict in c3.execute(
                            "SELECT k.id, k.source, k.head, k.subject, k.relation, k.object, k.words, k.refs, t.verdict "
                            "FROM kin_ties t JOIN kin k ON k.id = t.kin_id WHERE (t.subject_entity = ? OR "
                            "t.object_entity = ?) AND k.words_check IN ('exact', 'close') AND k.direction <> 'disagrees' "
                            "ORDER BY CASE t.verdict WHEN 'named together' THEN 0 WHEN 'named near' THEN 1 ELSE 2 END, "
                            "k.id LIMIT ?", (eid, eid, per_name)):
                        if ("k", kid) in seen:
                            continue
                        seen.add(("k", kid))
                        try:
                            refs = "; ".join(json.loads(refs or "[]"))
                        except ValueError:
                            refs = ""
                        items.append({"kind": "index", "about": canon, "source": _PROF_SHELF.get(src, src),
                                      "where": "s.v. %s" % head, "text": "%s %s %s: \"%s\"%s" % (
                                          subj, (rel or "").replace("_", " "), obj, words,
                                          (" (%s)" % refs) if refs else ""),
                                      "note": "our texts: %s" % (verdict or "unchecked")})
                out["read"]["indexes"] = True
            finally:
                c3.close()
        except Exception as e:
            print(f"[ask] the indexes' relations were not read: {type(e).__name__}: {e}")
    for i, it in enumerate(items[:max_items], 1):
        it["n"] = "S%d" % i
    out["items"] = items[:max_items]
    return out


def _ask_prof_message(q, sources, sch):
    """ASK_PROF_2026_10_23: the Professor's evidence, in the order the system instruction names it."""
    lines = ["PASSAGES:"]
    for s in sources:
        if s.get("kind") or s.get("link"):
            lines.append(f"[{s['n']}] [{s['tag']}] (EDITORIAL: {s.get('label') or s.get('kind')}) {(s.get('english') or '')[:500]}")
            continue
        eng = s.get("scholar") or s.get("english") or ""
        which = "scholarly English" if s.get("scholar") else "working English"
        iast = (s.get("iast") or "")[:300]
        lines.append(f"[{s['n']}] [{s['tag']}]" + (f" IAST: {iast} |" if iast else "") + f" {which}: {eng[:700]}")
    lines.append("")
    lines.append("NAMES (in these passages; whom our texts name them with, in one passage):")
    for nm in sch.get("names") or []:
        tog = "; ".join("%s (%d passages, %d texts)" % (t["name"], t["passages"], t["texts"]) for t in nm["together"])
        lines.append("- %s (%s), in %d of the passages%s" % (nm["name"], nm["kind"] or "name", nm["in_sources"],
                                                            (": named with " + tog) if tog else ""))
    if not sch.get("names"):
        lines.append("- (none read)")
    lines.append("")
    lines.append("SCHOLARS AND INDEXES (cite by number):")
    for it in sch.get("items") or []:
        lines.append("[%s] %s, %s, on %s: %s%s" % (it["n"], it["source"], it["where"], it["about"], it["text"],
                                                   (" (%s)" % it["note"]) if it["note"] else ""))
    if not sch.get("items"):
        lines.append("(none for these names)")
    lines.append("")
    lines.append(f"QUESTION: {q}")
    lines.append("")
    lines.append("Answer as the professor, citing [tags] and [S numbers]:")
    return "\n".join(lines)


@app.post("/api/ask")
def api_ask():
    data = request.get_json(force=True) or {}
    q = (data.get("q") or "").strip()
    if not q:
        return jsonify({"error": "empty question"}), 400
    db = data.get("db") or "data/context.db"
    try:
        k = max(3, min(24, int(data.get("k") or 12)))
    except (TypeError, ValueError):
        k = 12
    engine = data.get("engine") or os.environ.get("MT_ENGINE", "gemini:gemini-2.5-flash")
    model = engine.split(":", 1)[1] if ":" in engine else engine
    # 1. Retrieve (read-only — never contends with the writer lock)
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except Exception as e:
        return jsonify({"error": f"cannot open db: {e}"}), 500
    mode = "keyword"
    extra = []   # BRAIN_ITEMS_2026_10_07
    try:
        rows = _ask_semantic_retrieve(con, q, k)   # meaning-based if embeddings built
        if rows:
            mode = "semantic"
            extra = _ask_brain_items(con, q, data)
        else:
            rows = _ask_retrieve(con, q, k)        # else keyword FTS
    finally:
        con.close()
    if not rows:
        return jsonify({"answer": "No matching passages were found in the corpus for that "
                        "question. Try different or more specific wording.", "sources": []})
    sources, ctx = [], []
    for i, (code, vref, page, idx, tr) in enumerate(rows, 1):
        tag = f"{code} {vref}" if vref else f"{code} p{page}.{idx}"
        sources.append({"n": i, "tag": tag, "doc": code, "verse_ref": vref,
                        "page_no": page, "idx": idx, "english": tr})
        ctx.append(f"[{i}] [{tag}] {(tr or '')[:600]}")
    for j, it in enumerate(extra, len(sources) + 1):   # BRAIN_ITEMS_2026_10_07
        sources.append({"n": j, "tag": it["tag"], "doc": it["doc"], "verse_ref": None, "page_no": it["page"],
                        "idx": it["idx"], "english": it["text"][:600], "kind": it["kind"], "link": it["link"],
                        "label": it["label"]})
        ctx.append(f"[{j}] [{it['tag']}] ({it['label']}) {it['text'][:700]}")
    _ask_enrich(db, sources)   # ASK_UI_2026_10_22: shown beside each verse; the model is sent the same as before
    ask_mode = "professor" if str(data.get("mode") or "") == "professor" else "verses"   # ASK_PROF_2026_10_23
    scholarly = _ask_scholarly(db, sources) if ask_mode == "professor" else None
    if scholarly is not None:
        user_msg = _ask_prof_message(q, sources, scholarly)
    else:
        user_msg = "PASSAGES:\n" + "\n".join(ctx) + f"\n\nQUESTION: {q}\n\nAnswer, citing [tags]:"
    # METER_GATES_2026_10_04: Ask is a paid call like any other. It asks the budget first and is metered.
    try:
        from usage_meter import budget_ok as _bok
        if not _bok(db):
            return jsonify({"error": "The spend cap is reached, so Ask is paused. The passages below were "
                                     "found without a paid call. Raise the cap with python scripts\\set_budget.py.",
                            "sources": sources, "mode": mode, "ask_mode": ask_mode, "scholarly": scholarly}), 402
    except Exception:
        pass
    # 2. LLM answer — self-contained Gemini config so the translation engine is untouched
    _cut = False   # ASK_ROOM_2026_10_28
    try:
        import google.generativeai as genai
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            return jsonify({"error": "GEMINI_API_KEY not set in .env", "sources": sources}), 500
        genai.configure(api_key=key)
        _sys = _ASK_SYSTEM_PROF if ask_mode == "professor" else _ASK_SYSTEM   # ASK_PROF_2026_10_23
        kwargs = dict(model_name=model,
                      generation_config=genai.GenerationConfig(temperature=0.2,
                                                               max_output_tokens=_ASK_ROOM[ask_mode]),   # ASK_ROOM_2026_10_28
                      system_instruction=_sys)
        if _ASK_SAFETY is not None:
            kwargs["safety_settings"] = _ASK_SAFETY
        _t0 = time.time()
        resp = genai.GenerativeModel(**kwargs).generate_content(user_msg)
        try:   # METER_GATES_2026_10_04
            from usage_meter import meter as _meter
            try:
                _out = len(_ask_text(resp))   # ASK_ROOM_2026_10_28
            except Exception:
                _out = 0
            _meter(kind=("ask_prof" if ask_mode == "professor" else "ask"), doc="", engine=engine, resp=resp,
                   in_chars=len(user_msg) + len(_sys),
                   out_chars=_out, units=1, duration_s=time.time() - _t0, db=db)
        except Exception:
            pass
        answer = _ask_text(resp) or \
                 "(The model returned no text — try rephrasing or a smaller k.)"   # ASK_ROOM_2026_10_28
        _cut = _ask_cut(resp)
        if _cut:
            answer += ("\n\n[The answer was cut at the length limit (%d tokens, the model's thinking included). "
                       "Ask a narrower question, or with fewer passages (k).]" % _ASK_ROOM[ask_mode])
    except Exception as e:
        return jsonify({"error": f"LLM error: {e}", "sources": sources}), 500
    return jsonify({"answer": answer, "sources": sources, "engine": engine, "cut": _cut,   # ASK_ROOM_2026_10_28
                    "k": k, "mode": mode, "editorial": len(extra),   # BRAIN_ITEMS_2026_10_07
                    "ask_mode": ask_mode, "scholarly": scholarly})   # ASK_PROF_2026_10_23


@app.get("/ask")
def ask_page():
    return send_from_directory(str(SCRIPTS), "ask.html")


# RELATIONS_UI_2026_10_24: the names and their relations, seen and chosen (scripts/relations.html), read-only.
@app.get("/relations")
def relations_page():
    return send_from_directory(str(SCRIPTS), "relations.html")


@app.get("/api/relations")
def api_relations():
    """RELATIONS_UI_2026_10_24: ?find=<text> -> {"names": [our names that match]}; ?id=<entity id> -> whom our texts
    name it with, what the indexes state of each person of that name, the lines of descent, Raychaudhuri's claims
    (scripts/relations_view.py). Read-only: context.db, data/shelf/kin.db and claims.db opened mode=ro."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import relations_view as rv
    db = str(ROOT / "data" / "context.db")
    try:
        if "id" in request.args:
            eid = int(request.args.get("id") or 0)
            k = max(1, min(60, int(request.args.get("k") or 24)))
            return jsonify(rv.view(db, eid, ROOT / "data" / "shelf", k=k))
        return jsonify({"names": rv.find(db, request.args.get("find", ""), limit=12), "mark": rv.MARK})
    except (ValueError, sqlite3.Error) as e:
        return jsonify({"error": "%s: %s" % (type(e).__name__, str(e)[:200])}), 400


# VAMSA_UI_2026_10_25: the lines of descent, generation by generation, each step with its verse (scripts/vamsa.html).
@app.get("/vamsa")
def vamsa_page():
    return send_from_directory(str(SCRIPTS), "vamsa.html")


@app.get("/api/vamsa")
def api_vamsa():
    """VAMSA_UI_2026_10_25: ?lines=1[&src=] -> the longest lines of each index; ?find=<text>[&src=] -> the index's
    persons of that name; ?src=<pui|inm|vei>&entry=<id>[&path=<ids>|&via=<a parent>] -> the line up and down, each
    step with the index's words, the verse where both names stand, the epics' verses and our passages
    (scripts/vamsa_view.py).
    Read-only: context.db, data/shelf/kin.db and vamsa.db opened mode=ro; no model is called."""
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import vamsa_view as vv
    db = str(ROOT / "data" / "context.db")
    shelf = ROOT / "data" / "shelf"
    src = (request.args.get("src") or "").strip()
    try:
        if request.args.get("lines"):
            return jsonify(vv.lines(db, str(shelf / "kin.db"), src=src))
        if "find" in request.args:
            return jsonify({"persons": vv.find(db, str(shelf / "kin.db"), request.args.get("find", ""), src=src),
                            "mark": vv.MARK})
        entry = int(request.args.get("entry") or 0)
        path = [int(x) for x in (request.args.get("path") or "").split(",") if x.strip()][:400] or None
        via = int(request.args["via"]) if (request.args.get("via") or "").lstrip("-").isdigit() else None
        return jsonify(vv.tree(db, str(shelf / "kin.db"), str(shelf / "vamsa.db"), src, entry, path=path, via=via))
    except (ValueError, sqlite3.Error) as e:
        return jsonify({"error": "%s: %s" % (type(e).__name__, str(e)[:200])}), 400


# DESK_GENEALOGY_2026_12_12 ---------------------------------------------------------------------------------------
# /genealogy: the genealogy desk, read only (docs\ASKS_2026-10-22.md, sections 40 to 44: "the desk's screens for the
# alignment, the findings and the sync"). (1) The alignment, data/vamsa_read/aligned.json (scripts/vamsa_align.py):
# each dynasty's generations and how the texts stand on each. (2) Our findings, data/vamsa_findings/<dynasty>.json
# (scripts/vamsa_findings.py): proposed, approved, dropped and refused, and the approved ones held back from the site
# because what they cite stands elsewhere in the alignment now (index_sync.moved, as index_sync.py decides it), each
# with its decision as a line to copy. (3) The sync (scripts/index_sync.py), which keeps no record of its own: the
# scheduled task (scripts/corpus_mirror_task.ps1, every 2 hours) writes its output to D:\backups\corpus_mirror_log.txt,
# read here (its tail). Three buttons run the free steps as desk jobs (kind repair, doc genealogy): vamsa_align.py,
# vamsa_findings.py --report and index_sync.py --dynasty-works every (no model is called, nothing is sent); the POST
# takes a step's name and nothing else, one run at a time; each output, a failed one too (its rc), is kept in
# data/genealogy_runs.json with its time. A decision (--approve, --drop), a reading (--yes, paid) and a send (--apply)
# stay on the command line.
GEN_ALIGNED_FILE = ROOT / "data" / "vamsa_read" / "aligned.json"   # written by vamsa_align.py
GEN_FINDINGS_DIR = ROOT / "data" / "vamsa_findings"                # written by vamsa_findings.py
GEN_RUNS_FILE = ROOT / "data" / "genealogy_runs.json"              # the free runs' last output, written by this page
GEN_FINDINGS_PY = SCRIPTS / "vamsa_findings.py"                    # read for the KEEP guard's marker only
GEN_MIRROR_LOG = pathlib.Path(r"D:\backups\corpus_mirror_log.txt")  # as scripts\corpus_mirror_task.ps1 writes it
_GN_MARK = "DESK_GENEALOGY_2026_12_12"
_GN_KEEP = "VAMSA_FINDINGS_KEEP_2026_12_11"
_GN_STALE_H = 12          # a kept run older than this is said to be old
_GN_TAIL = 256 * 1024     # the log's last bytes read here (about 80 ticks)
_GN_SHOWN = 8             # the log's runs shown
_GN_ST = (("agree", "agree"), ("most", "mostly"), ("differ", "differ"), ("one", "one text"))
_GN_FS = ("proposed", "approved", "dropped", "refused")
_GN_STEPS = {
    "align": ("gen_align", "vamsa_align.py", (), "Align again (free)",
              "Free: no model is called and nothing is sent. Its normal run: it rewrites data\\vamsa_read\\aligned.json, "
              "exports\\vamsa_align.md and exports\\vamsa_align_<dynasty>.csv; the next tick sends the vamsa rows again "
              "(their time changes), and an approved finding whose generation or verse moves is held back from the site "
              "until its dynasty is read again."),
    "findings": ("gen_findings", "vamsa_findings.py", ("--report",), "Findings report (free)",
                 "Free: no model is called and nothing is decided. It reads the findings and writes "
                 "exports\\vamsa_findings.md, the review page with the sources resolved (not in git: it names Law's "
                 "claims)."),
    "sync": ("gen_sync", "index_sync.py", ("--dynasty-works", "every"), "Sync plan (free)",
             "Free: nothing is sent (no --apply). It builds the rows from the database (read-only), asks the site what "
             "it holds (when CORPUS_SYNC_SECRET is set) and prints what would be sent and what is held back.")}
_GN_ORDER = ("align", "findings", "sync")
_GN_LOCK = threading.Lock()          # data/genealogy_runs.json, read and written whole
_GN_RUN_LOCK = threading.Lock()      # the busy check and the launch, together: one run at a time
_GN_MOD_LOCK = threading.RLock()     # index_sync and vamsa_align, loaded again when their files change
_GN_MODS = {"key": None}
_GN_POLL = 1.0                       # how often a run's end is looked for (seconds)
_GN_WAIT_S = 6 * 3600                # a run's end is looked for this long at most
_GN_START = re.compile(r"^index_sync\.py  \S+  (APPLY|PLAN.*)$")
_GN_TS = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] (.*)$")
_GN_DONE = re.compile(r"^DONE - index genealogies rc=(-?\d+) ([0-9.,]+)s$")
_GN_TABLE = re.compile(r"^  (\w+)\s+here\s+(\d+), there\s+(\d+): (\d+) to send, (\d+) to delete$")
_GN_HELD = re.compile(r"^  held back: (\S+) finding (\S+): (.*)$")
_GN_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]{0,99}")


def _gn_json(path) -> tuple:
    """DESK_GENEALOGY_2026_12_12: (a file's JSON, ""), or (None, what is wrong: "missing", or why it does not read)."""
    try:
        raw = pathlib.Path(path).read_bytes()
    except FileNotFoundError:
        return None, "missing"
    except OSError as ex:
        return None, "cannot be read (%s)" % type(ex).__name__
    try:
        return json.loads(raw.decode("utf-8")), ""
    except Exception as ex:   # not UTF-8, not JSON, nested too deep
        return None, "does not read as JSON (%s)" % type(ex).__name__


def _gn_dt(s):
    """DESK_GENEALOGY_2026_12_12: a time as the desk writes it (2026-12-11T16:58:10, 2026-12-12 08:33:20), or None."""
    import datetime as _dt
    try:
        return _dt.datetime.fromisoformat(str(s or "")[:19].replace(" ", "T"))
    except ValueError:
        return None


def _gn_hours(s):
    """DESK_GENEALOGY_2026_12_12: how many hours ago, or None."""
    import datetime as _dt
    t = _gn_dt(s)
    return None if t is None else (_dt.datetime.now() - t).total_seconds() / 3600


def _gn_when(s) -> str:
    """DESK_GENEALOGY_2026_12_12: a time to read, with how long ago; "" when there is none."""
    t, h = _gn_dt(s), _gn_hours(s)
    if t is None:
        return str(s or "")
    ago = ("%.0f min ago" % (h * 60)) if 0 <= h < 1 else ("%.0f h ago" % h) if h >= 1 else "a time still to come"
    return "%s (%s)" % (t.isoformat(sep=" "), ago)


def _gn_alignment() -> dict:
    """DESK_GENEALOGY_2026_12_12: aligned.json as vamsa_align.py writes it: {"at", "dyn": [{"slug", "title", "anchor",
    "father", "works", "rows", "counts"}], "err", "bad"}; a dynasty that does not read is counted in "bad", the others
    shown as they are."""
    out = {"at": "", "dyn": [], "err": "", "bad": 0}
    al, err = _gn_json(GEN_ALIGNED_FILE)
    if al is None:
        out["err"] = err
        return out
    if not isinstance(al, dict) or not isinstance(al.get("dynasties"), list):
        out["err"] = "is not as vamsa_align.py writes it (no list of dynasties)"
        return out
    out["at"] = al.get("at") if isinstance(al.get("at"), str) else ""
    for dy in al["dynasties"]:
        if not isinstance(dy, dict) or not isinstance(dy.get("slug"), str) or not dy["slug"]:
            out["bad"] += 1
            continue
        rows = [r for r in dy["rows"] if isinstance(r, dict)] if isinstance(dy.get("rows"), list) else []
        c = dy.get("counts") if isinstance(dy.get("counts"), dict) else {}
        if all(k in c for k, _l in _GN_ST):
            counts = {k: max(0, _bt_int(c.get(k))) for k, _l in _GN_ST}
        else:   # the file has no counts: counted from its rows
            counts = {k: sum(1 for r in rows if r.get("status") == k) for k, _l in _GN_ST}
        out["dyn"].append({"slug": dy["slug"], "title": str(dy.get("title") or dy["slug"]),
                           "anchor": str(dy.get("anchor") or ""), "father": str(dy.get("father") or ""),
                           "works": [str(w) for w in dy["order"]] if isinstance(dy.get("order"), list) else [],
                           "rows": rows, "counts": counts})
    return out


def _gn_gens(rows: list) -> list:
    """DESK_GENEALOGY_2026_12_12: a dynasty's generations as index_sync.vamsa_rows hands them to findings_for (the
    generation, its standing, its name, each text's name, verse and words)."""
    out = []
    for r in rows:
        cells = r.get("cells") if isinstance(r.get("cells"), dict) else {}
        out.append({"gen": r.get("gen"), "status": r.get("status") or "", "name": r.get("name") or "",
                    "cells": {wk: {k: c.get(k) for k in ("name", "ref", "words") if c.get(k)}
                              for wk, c in sorted(cells.items(), key=lambda kv: str(kv[0])) if isinstance(c, dict)}})
    return out


def _gn_reading(slug: str) -> dict:
    """DESK_GENEALOGY_2026_12_12: one dynasty's reading (data/vamsa_findings/<slug>.json) as vamsa_findings.py stores
    it: {"err" (the file's), "error" (the reading's own), "at", "at_raw", "aligned_at", "model", "prompt", "cost",
    "pinned", "gens" (a list, or None when not kept), "raw" (its findings, dicts only), "fs" (each: n, kind, status,
    text, cites, problems, warnings, reviewed_at)}."""
    rd = {"err": "", "error": "", "at": "", "at_raw": None, "aligned_at": "", "model": "", "prompt": "", "cost": 0.0,
          "pinned": None, "gens": None, "raw": [], "fs": []}
    if not isinstance(slug, str) or not _GN_SLUG.fullmatch(slug):
        rd["err"] = "has a name that cannot be a file's"
        return rd
    d, err = _gn_json(GEN_FINDINGS_DIR / ("%s.json" % slug))
    if d is None or not isinstance(d, dict):
        rd["err"] = err or "is not as vamsa_findings.py writes it"
        return rd
    s = lambda v: v if isinstance(v, str) else ""
    ls = lambda v: [str(x) for x in v] if isinstance(v, list) else []
    rd.update(at=s(d.get("at")), at_raw=d.get("at"), aligned_at=s(d.get("aligned_at")), model=s(d.get("model")),
              prompt=s(d.get("prompt_version")), cost=_bt_num(d.get("cost_usd")), error=s(d.get("error")),
              pinned=d.get("pinned") if isinstance(d.get("pinned"), dict) else None,
              gens=d.get("gens") if isinstance(d.get("gens"), list) else None)
    rd["raw"] = [f for f in (d.get("findings") if isinstance(d.get("findings"), list) else []) if isinstance(f, dict)]
    for f in rd["raw"]:
        rd["fs"].append({"n": str(f.get("n")), "kind": s(f.get("kind")), "status": s(f.get("status")) or "?",
                         "text": s(f.get("text")).strip(), "cites": ls(f.get("cites")), "problems": ls(f.get("problems")),
                         "warnings": ls(f.get("warnings")), "reviewed_at": s(f.get("reviewed_at"))})
    return rd


def _gn_ix():
    """DESK_GENEALOGY_2026_12_12: index_sync (and vamsa_align, which its moved() uses), loaded again when either file
    changes on disk, as the dashboard runs for days across patches. Call it holding _GN_MOD_LOCK."""
    import importlib
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    key = []
    for n in ("index_sync.py", "vamsa_align.py"):
        try:
            st = (SCRIPTS / n).stat()
            key.append((n, st.st_mtime_ns, st.st_size))
        except OSError:
            key.append((n, None, None))
    key = tuple(key)
    had = {m: m in sys.modules for m in ("vamsa_align", "index_sync")}
    import vamsa_align as _va
    import index_sync as _ix
    if _GN_MODS["key"] != key:
        if had["vamsa_align"]:
            _va = importlib.reload(_va)
        if had["index_sync"]:
            _ix = importlib.reload(_ix)
        _GN_MODS["key"] = key
    return _ix


def _gn_held(rd: dict, rows: list, al_at: str) -> tuple:
    """DESK_GENEALOGY_2026_12_12: ({n: why}, error): the approved findings index_sync.py holds back from the site, as
    its findings_for decides (VAMSA_FINDINGS_PIN_2026_12_11): a reading without its generations and older than the
    alignment, held whole; else each finding whose cited generation or verse stands elsewhere now (index_sync.moved)."""
    try:
        with _GN_MOD_LOCK:
            _ix = _gn_ix()
            pinned, at = rd["gens"], rd["at_raw"]
            stale = ""
            if pinned is None and al_at and at and al_at > at:
                stale = "read %s, before the alignment of %s, its generations not kept" % (at, al_at)
            gens = _gn_gens(rows)
            out = {}
            for f in rd["raw"]:
                if f.get("status") != "approved" or f.get("problems") or not isinstance(f.get("text"), str):
                    continue
                why = [stale] if stale else _ix.moved(f, pinned, gens) if pinned is not None else []
                if why:
                    out[str(f.get("n"))] = "; ".join(str(w) for w in why)
        return out, ""
    except Exception as ex:
        return {}, "%s: %s" % (type(ex).__name__, str(ex)[:200])


def _gn_runs() -> dict:
    """DESK_GENEALOGY_2026_12_12: the free runs' last output kept by this page ({step: {"as_of", "rc", "ok", "out",
    "err"}}); a step that does not read is left out, {} when there is none."""
    d, _err = _gn_json(GEN_RUNS_FILE)
    out = {}
    if isinstance(d, dict):
        for k in _GN_ORDER:
            r = d.get(k)
            if isinstance(r, dict) and isinstance(r.get("out"), str) and isinstance(r.get("as_of") or "", str):
                out[k] = r
    return out


def _gn_record(step: str, job) -> None:
    """DESK_GENEALOGY_2026_12_12: a free run's output kept for /genealogy (data/genealogy_runs.json, with its time, its
    rc and whether it succeeded: a failed run is kept too), the other steps' as they were; written whole or not at all;
    never raises."""
    try:
        import datetime as _dt
        ok = getattr(job, "ok", None)
        with _GN_LOCK:
            d, _e = _gn_json(GEN_RUNS_FILE)
            d = d if isinstance(d, dict) else {}
            d[step] = {"as_of": _dt.datetime.now().isoformat(timespec="seconds"), "rc": getattr(job, "rc", None),
                       "ok": ok if isinstance(ok, bool) else None, "killed": bool(getattr(job, "killed", False)),
                       "out": (getattr(job, "out", "") or "")[-60000:], "err": (getattr(job, "err", "") or "")[-4000:]}
            d["mark"] = _GN_MARK
            GEN_RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = GEN_RUNS_FILE.with_name(GEN_RUNS_FILE.name + ".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, GEN_RUNS_FILE)
    except Exception:
        pass


def _gn_watch(jid: str, step: str) -> None:
    """DESK_GENEALOGY_2026_12_12: waits for a free run to end (launch's then() runs on success only), then keeps it,
    failed or not (_gn_record). Ends at once when the job is not known; never raises."""
    try:
        t0 = time.time()
        while time.time() - t0 < _GN_WAIT_S:
            with JOBS_LOCK:
                job = JOBS.get(jid)
            if job is None:
                return
            if job.end is not None:   # set last, after its output, its rc and its ok
                _gn_record(step, job)
                return
            time.sleep(_GN_POLL)
    except Exception:
        pass


def _gn_log_runs(path) -> tuple:
    """DESK_GENEALOGY_2026_12_12: ([index_sync.py's runs in the tick's log, oldest first], error), from its last
    _GN_TAIL bytes: {"start" (the tick's line before it), "end", "rc", "secs", "mode", "lines"}; a run with no DONE
    line ends at the next TICK or at the log's end (running, or cut off)."""
    try:
        with open(str(path), "rb") as fh:
            end = fh.seek(0, os.SEEK_END)
            start = max(0, end - _GN_TAIL)
            fh.seek(start)
            buf = fh.read(_GN_TAIL)
    except FileNotFoundError:
        return [], "missing"
    except OSError as ex:
        return [], "cannot be read (%s)" % type(ex).__name__
    lines = buf.decode("utf-8", errors="replace").splitlines()
    if start > 0 and lines:
        lines = lines[1:]   # the first piece is the end of a line read only in part
    runs, cur, last_ts = [], None, ""
    for ln in lines:
        m = _GN_TS.match(ln)
        if m:
            last_ts = m.group(1)
            dm = _GN_DONE.match(m.group(2).strip())
            if cur is not None and dm:
                cur.update(end=m.group(1), rc=int(dm.group(1)), secs=dm.group(2))
                runs.append(cur)
                cur = None
            elif cur is not None and m.group(2).startswith("TICK"):
                runs.append(cur)
                cur = None
            continue
        if _GN_START.match(ln.strip()):
            if cur is not None:
                runs.append(cur)
            cur = {"start": last_ts, "end": "", "rc": None, "secs": "", "mode": _GN_START.match(ln.strip()).group(1),
                   "lines": []}
            continue
        if cur is not None and len(cur["lines"]) < 400:
            cur["lines"].append(ln)
    if cur is not None:
        runs.append(cur)
    return runs, ""


def _gn_parse(lines) -> dict:
    """DESK_GENEALOGY_2026_12_12: what index_sync.py printed, as it prints it: its VERDICT, NEXT and ALSO lines, the
    findings held back ("  held back: <dynasty> finding <n>: <why>"), the tables that differ ("  <table> here N, there
    M: a to send, b to delete"), those left for later, and its "built in" line."""
    r = {"verdict": "", "next": "", "also": [], "held": [], "tables": [], "waiting": [], "built": "", "refuse": []}
    for ln in lines or []:
        t = ln.rstrip()
        m, k = _GN_HELD.match(t), _GN_TABLE.match(t)
        if t.startswith("VERDICT: "):
            r["verdict"] = t[9:]
        elif t.startswith("NEXT: "):
            r["next"] = t[6:]
        elif t.startswith("ALSO: "):
            r["also"].append(t[6:])
        elif m:
            r["held"].append((m.group(1), m.group(2), m.group(3)))
        elif k:
            r["tables"].append((k.group(1), int(k.group(2)), int(k.group(3)), int(k.group(4)), int(k.group(5))))
        elif t.startswith("built in "):
            r["built"] = t
        elif t.endswith("left for later"):
            r["waiting"].append(t.strip())
        elif t.lstrip().startswith(("REFUSE", "Traceback", "stopped:")):
            r["refuse"].append(t.strip())
    return r


_GN_CSS = (".gnsum{font-size:13px;margin:6px 0;color:var(--cream);font-weight:600}.gnbar{display:flex;height:8px;"
           "width:150px;border:1px solid var(--border);border-radius:4px;overflow:hidden;margin-top:4px;background:"
           "var(--card2)}.gnbar i{display:block;height:100%}.gn-agree{background:#2f6b4a}.gn-most{background:#6fae8a}"
           ".gn-differ{background:#a34848}.gn-one{background:#5a5242}.gnst{display:inline-block;border-radius:5px;"
           "padding:1px 7px;font-size:11px;border:1px solid var(--border);white-space:nowrap}.gnst[data-s=agree],"
           ".gnst[data-s=approved]{border-color:#2f6b4a;color:#9fd8b5}.gnst[data-s=most],.gnst[data-s=proposed]{"
           "border-color:#6b5420;color:#e6c27a}.gnst[data-s=differ],.gnst[data-s=refused],.gnst[data-s=held]{"
           "border-color:#7a3a3a;color:#e8a3a3}.gnst[data-s=one],.gnst[data-s=dropped]{color:var(--muted)}"
           ".gndy{margin-top:16px}.gndy h3{font-size:13.5px;color:var(--cream);margin-bottom:4px;font-weight:700}"
           "table.gngen{border-collapse:collapse;font-size:11.5px;margin:6px 0 4px}table.gngen td{padding:2px 10px 2px 0;"
           "vertical-align:top;border:0}.gnft{font-size:12.5px;color:var(--cream)}")

_GN_JS = r"""/* DESK_GENEALOGY_2026_12_12: the three free runs as desk jobs (vamsa_align.py, vamsa_findings.py --report,
   index_sync.py --dynasty-works every); the server takes the step's name and nothing else */
async function gnRun(step, btn){
  var out = document.getElementById('gnout_' + step);
  var orig = btn.textContent; btn.disabled = true; btn.textContent = 'running (free)...';
  try{
    var r = await fetch('/api/genealogy/run', {method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({step: step})});
    var d = await r.json();
    if (!d.job){ out.textContent = 'Not started: ' + (d.error || 'unknown'); btn.disabled = false; btn.textContent = orig; return; }
    for (var n = 0; n < 900; n++){
      await new Promise(function(ok){ setTimeout(ok, 1000); });
      var j = await (await fetch('/api/job/' + encodeURIComponent(d.job))).json();
      out.textContent = ((j.out || '') + (j.err ? String.fromCharCode(10) + j.err : '')).slice(-4000);
      if (j.state === 'done'){ setTimeout(function(){ location.reload(); }, 2500); return; }   /* kept, failed or not */
      if (j.error){ btn.disabled = false; btn.textContent = orig; return; }
    }
  }catch(e){ out.textContent = 'Request failed: ' + e; }
  btn.disabled = false; btn.textContent = orig;
}"""


@app.get("/genealogy")
def genealogy_page():
    """DESK_GENEALOGY_2026_12_12: the genealogy desk, read only: the alignment, our findings and the sync to the site,
    each free step a button (a desk job), every other step a line to copy. Local only, by the desk's own name and port.
    A file missing or malformed is said so, never raised."""
    import html as _html
    e = lambda s: _html.escape(str(s), quote=True)
    if not _bt_local_host():
        return Response("local only: open it at http://127.0.0.1:5057/genealogy", status=403, mimetype="text/plain")
    try:
        body = _gn_body(e)
    except Exception as ex:   # the page never fails whole: what could not be read is said
        body = '<div class="bt"><p class="btbad">This page could not be drawn: %s</p></div>' % e(
            "%s: %s" % (type(ex).__name__, str(ex)[:300]))
    return ("""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>The genealogy desk</title>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond&family=Inter:wght@400;600;700&display=swap" rel="stylesheet"/>
<style>
:root{--bg:#0b0a08;--card:#161410;--card2:#1e1b16;--border:#2a271f;--gold:#c9952a;--cream:#ede4cc;--muted:#7a6d58}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--cream);font-family:'Inter',sans-serif;min-height:100vh}
header{background:var(--card);border-bottom:1px solid var(--border);padding:14px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:var(--muted);font-size:12px;text-decoration:none}
header a:hover{color:var(--gold)}
header h1{font-size:18px;color:var(--gold);font-weight:700}
.tr-rest{background:var(--card2);border:1px solid var(--border);color:var(--muted);border-radius:7px;padding:5px 9px;font-family:'Inter',sans-serif;font-size:11.5px;font-weight:600;cursor:pointer}
.tr-rest:hover{border-color:var(--gold);color:var(--gold)}
.tr-rest:disabled{opacity:.6;cursor:default}
""" + _SOURCES_CSS + _WF_CSS + _BT_CSS + _GN_CSS + """
</style></head><body>
<header><a href="/">Dashboard</a><a href="/vamsa">Vamsa</a><a href="/relations">Relations</a><a href="/batches">Batches and the credit</a><h1>The genealogy desk</h1></header>
""" + body + """
<script>
""" + _GN_JS + """
</script>
</body></html>""")


def _gn_button(e, step: str) -> str:
    """DESK_GENEALOGY_2026_12_12: one free run's button, its command to copy and what it does."""
    mode, name, args, label, note = _GN_STEPS[step]
    return ('<div class="repairbar" style="margin-top:10px"><button class="tr-rest" onclick="gnRun(\'%s\', this)">%s'
            '</button><span class="btcopy">%s</span><div class="btnote">%s</div><pre class="btout" id="gnout_%s"></pre>'
            '</div>' % (step, e(label), e("python scripts\\%s%s" % (name, "".join(" " + a for a in args))), e(note),
                        step))


def _gn_kept(e, runs: dict, step: str) -> str:
    """DESK_GENEALOGY_2026_12_12: the last output of a free run from this page: its time (older than 12 hours: said
    so), its VERDICT, NEXT and ALSO lines, and its whole text (WARNING and REFUSE lines marked)."""
    r = runs.get(step)
    label = _GN_STEPS[step][3]
    if not r:
        return '<div class="btnote" style="margin-top:8px">%s has not been run from this page yet.</div>' % e(label)
    out = r.get("out") or ""
    h = _gn_hours(r.get("as_of"))
    tail = [ln.strip() for ln in out.splitlines() if ln.startswith(("VERDICT: ", "NEXT: ", "ALSO: ", "REFUSE"))]
    body, nw = _bt_out_html(e, out + (("\n" + r["err"]) if isinstance(r.get("err"), str) and r["err"] else ""))
    return ('<div class="btbox" style="margin-top:8px"><div>%s, last run from this page: <b>%s</b>, %s.%s</div>%s'
            '<details class="wfex"%s><summary>Its whole output%s</summary><pre class="btout">%s</pre></details></div>' % (
                e(label), e(_gn_when(r.get("as_of")) or "?"), _gn_rc(e, r),
                (' <span class="btwarn">Older than %d hours: run it again.</span>' % _GN_STALE_H)
                if h is None or h > _GN_STALE_H else "",
                "".join("<div>%s</div>" % e(t) for t in tail), " open" if nw else "",
                (" (%d line(s) with WARNING or REFUSE, marked)" % nw) if nw else "", body))


def _gn_failed(r: dict) -> bool:
    """DESK_GENEALOGY_2026_12_12: a kept run that failed: ok false, or its rc not 0."""
    return r.get("ok") is False or (r.get("rc") is not None and r.get("rc") != 0)


def _gn_rc(e, r: dict) -> str:
    """DESK_GENEALOGY_2026_12_12: a kept run's rc, and "failed" (or "stopped by hand") when it did not succeed."""
    if _gn_failed(r):
        return '<span class="btbad">%s, rc %s</span>' % ("stopped by hand" if r.get("killed") else "failed",
                                                           e(r.get("rc")))
    return "rc %s" % e(r.get("rc"))


def _gn_bar(c: dict) -> str:
    n = sum(max(0, c.get(k, 0)) for k, _l in _GN_ST)
    if not n:
        return ""
    return '<div class="gnbar">%s</div>' % "".join('<i class="gn-%s" style="width:%.1f%%"></i>' % (k, 100.0 * c[k] / n)
                                                  for k, _l in _GN_ST if c.get(k, 0) > 0)


def _gn_body(e) -> str:
    """DESK_GENEALOGY_2026_12_12: the page's body: the alignment, the findings, the sync, the commands; a section that
    cannot be drawn says so, the others are shown as they are."""
    al = _gn_alignment()
    runs = _gn_runs()
    reads, held, herr = {}, {}, {}
    for dy in al["dyn"]:
        rd = reads[dy["slug"]] = _gn_reading(dy["slug"])
        if not rd["err"]:
            held[dy["slug"]], herr[dy["slug"]] = _gn_held(rd, dy["rows"], al["at"])
    names = {dy["slug"] for dy in al["dyn"]}
    try:
        extra = sorted(p.stem for p in GEN_FINDINGS_DIR.glob("*.json") if p.stem not in names and
                       _GN_SLUG.fullmatch(p.stem))
    except OSError:
        extra = []
    lruns, lerr = _gn_log_runs(GEN_MIRROR_LOG)
    h = ['<div class="bt"><p class="wfintro">The genealogies on one page: the dynasties aligned across the texts '
         '(G6c), our findings on them (R1) and their sync to the site. This page reads files and sends nothing. Its '
         'three buttons run the free steps as desk jobs: no model is called and nothing is sent to the site. A '
         'decision, a reading (paid: the Claude credit) and a send stay on the command line: each line below is a '
         'PowerShell command to copy, from the repository&#39;s folder.</p>']
    tally, nheld = {k: 0 for k in _GN_FS}, 0
    for slug, rd in reads.items():
        for f in rd["fs"]:
            if f["status"] in tally:
                tally[f["status"]] += 1
        nheld += len(held.get(slug) or {})
    chips = []
    if not al["err"]:
        chips.append("%d dynasties, %d generations" % (len(al["dyn"]), sum(len(d["rows"]) for d in al["dyn"])))
        chips.append("aligned %s" % (str(al["at"]).replace("T", " ")[:16] or "?"))
    chips.append("%d approved, %d held back" % (tally["approved"], nheld))
    chips.append("%d proposed, to decide" % tally["proposed"])
    if lruns:
        chips.append("the last sync %s, rc %s" % ((lruns[-1]["end"] or "not ended")[:16],
                                                   "?" if lruns[-1]["rc"] is None else lruns[-1]["rc"]))
    h.append('<div class="wfchips">%s</div>' % "".join("<span>%s</span>" % e(c) for c in chips))
    for name, fn in (("the alignment", lambda: _gn_sec_align(e, al, runs)),
                     ("our findings", lambda: _gn_sec_findings(e, al, reads, held, herr, extra, runs, tally, nheld)),
                     ("the sync", lambda: _gn_sec_sync(e, al, reads, held, runs, lruns, lerr)),
                     ("the commands", lambda: _gn_sec_cmds(e))):
        try:
            h.append(fn())
        except Exception as ex:   # that section only: the others as they are
            h.append('<p class="btbad">The section on %s could not be drawn: %s</p>' % (
                e(name), e("%s: %s" % (type(ex).__name__, str(ex)[:300]))))
    h.append("</div>")
    return "".join(h)


def _gn_cells(e, r: dict) -> str:
    """DESK_GENEALOGY_2026_12_12: one generation's texts: each text's name and verse where they part, a count where
    they agree."""
    cells = r.get("cells") if isinstance(r.get("cells"), dict) else {}
    cs = [(str(w), c) for w, c in sorted(cells.items(), key=lambda kv: str(kv[0])) if isinstance(c, dict)]
    if r.get("status") in ("agree",) and len(cs) > 1:
        return '<span class="muted" title="%s">%d texts, one name</span>' % (
            e("; ".join("%s %s" % (w, c.get("ref") or "") for w, c in cs)), len(cs))
    return "; ".join("%s <b>%s</b> <span class=\"muted\">%s</span>" % (e(w), e(c.get("name") or "-"), e(c.get("ref") or ""))
                     for w, c in cs) or '<span class="muted">-</span>'


def _gn_sec_align(e, al: dict, runs: dict) -> str:
    """DESK_GENEALOGY_2026_12_12: (1) the alignment, dynasty by dynasty, and its totals line."""
    from urllib.parse import quote
    lab = dict(_GN_ST)
    h = ['<h2>1. The alignment (data\\vamsa_read\\aligned.json)</h2><div class="btbox">']
    if al["err"]:
        h.append('<div class="btbad">The alignment cannot be shown: data\\vamsa_read\\aligned.json %s. It is made, free, '
                 'by python scripts\\vamsa_align.py (once vamsa_read.py has read the texts).</div></div>' % e(
                     "is not here" if al["err"] == "missing" else al["err"]))
        return "".join(h) + _gn_button(e, "align") + _gn_kept(e, runs, "align")
    tot = {k: sum(d["counts"][k] for d in al["dyn"]) for k, _l in _GN_ST}
    h.append('<div>Aligned at <b>%s</b> by scripts\\vamsa_align.py: each dynasty&#39;s line in every text that tells '
             'it, generation by generation. A generation <b>agrees</b> when every text that has it gives one name, '
             '<b>mostly</b> when more than half do, <b>differs</b> otherwise, <b>one text</b> when a single text has '
             'it: a correlation of the texts, not a ruling between them.</div>' % e(_gn_when(al["at"]) or "(no time)"))
    h.append('<div class="gnsum">%d dynasties aligned: %d generations agree, %d mostly, %d differ, %d in one work only '
             '(%d generations)</div>' % (len(al["dyn"]), tot["agree"], tot["most"], tot["differ"], tot["one"],
                                        sum(len(d["rows"]) for d in al["dyn"])))
    if al["bad"]:
        h.append('<div class="btwarn">%d dynasty entr(ies) of the file could not be read and are left out.</div>'
                 % al["bad"])
    h.append("</div>")
    trs = ""
    for d in al["dyn"]:
        try:
            c = d["counts"]
            trs += ('<tr><td><b>%s</b><br><span class="muted">%s: from %s%s</span></td><td>%d<br><span class="wfnum">%s'
                    '</span></td><td><b>%d</b>%s</td>%s<td><span class="wfnum">%s</span></td><td>%s<span class="btcopy">'
                    'python scripts\\vamsa_align.py --anchor %s</span><span class="btnote">its generations, printed '
                    '(free; writes nothing)</span></td></tr>' % (
                        e(d["title"]), e(d["slug"]), e(d["anchor"] or "?"), (" son of %s" % e(d["father"]))
                        if d["father"] else "", len(d["works"]), e(", ".join(d["works"])), len(d["rows"]), _gn_bar(c),
                        "".join("<td>%d</td>" % c[k] for k, _l in _GN_ST), e(str(al["at"]).replace("T", " ") or "?"),
                        ('<a href="/vamsa?name=%s" title="the /vamsa page draws the indexes&#39; lines: the founder by '
                         'name">%s on /vamsa</a>' % (e(quote(d["anchor"], safe="")), e(d["anchor"])))
                        if d["anchor"] else "", e(d["slug"])))
        except Exception as ex:   # that row only
            trs += '<tr><td colspan="9" class="btbad">%s: this row could not be read: %s</td></tr>' % (
                e(d.get("slug")), e("%s: %s" % (type(ex).__name__, str(ex)[:200])))
    h.append('<div class="srcwrap" style="margin-top:10px"><table class="srct"><thead><tr><th>Dynasty</th><th>Texts</th>'
             '<th>Generations</th><th>Agree</th><th>Mostly</th><th>Differ</th><th>One text</th><th>Aligned at</th>'
             '<th>Open</th></tr></thead><tbody>%s</tbody></table></div>' % (
                 trs or '<tr><td colspan="9" class="muted">The file lists no dynasty.</td></tr>'))
    for d in al["dyn"]:
        try:
            rows = "".join('<tr><td>%s</td><td><span class="gnst" data-s="%s">%s</span></td><td><b>%s</b></td><td>%s'
                           '</td></tr>' % (e(r.get("gen")), e(r.get("status")), e(lab.get(r.get("status"), r.get("status"))),
                                            e(r.get("name") or "-"), _gn_cells(e, r)) for r in d["rows"])
            h.append('<details class="wfex"><summary>%s: the %d generations</summary><table class="gngen">%s</table>'
                     '</details>' % (e(d["title"]), len(d["rows"]), rows))
        except Exception as ex:
            h.append('<div class="btbad">%s: its generations could not be shown: %s</div>' % (
                e(d.get("slug")), e("%s: %s" % (type(ex).__name__, str(ex)[:200]))))
    return "".join(h) + _gn_button(e, "align") + _gn_kept(e, runs, "align")


def _gn_frow(e, slug: str, f: dict, why) -> str:
    """DESK_GENEALOGY_2026_12_12: one finding: its first line, status (held back, and why), citations, checks and its
    decision as lines to copy (nothing is decided from the page)."""
    st = f["status"]
    first = (f["text"].splitlines() or [""])[0]
    short = first if len(first) <= 280 else first[:277].rsplit(" ", 1)[0] + " ..."
    key = "%s:%s" % (slug, f["n"])
    stx = '<span class="gnst" data-s="%s">%s</span>' % (e(st), e(st))
    if why is not None:
        stx += ('<br><span class="gnst" data-s="held">held back from the site</span><div class="wfwhy">%s</div>'
                % e(why))
    chk = []
    if f["problems"]:
        chk.append('<div class="btbad">refused by the checks: %s</div>' % e("; ".join(f["problems"])))
    if f["warnings"]:
        chk.append('<div class="btwarn">look before approving: %s</div>' % e("; ".join(f["warnings"])))
    if f["reviewed_at"]:
        chk.append('<div class="btnote">decided %s</div>' % e(f["reviewed_at"].replace("T", " ")))
    cmds = []
    if st in ("proposed", "dropped"):
        cmds.append(("python scripts\\vamsa_findings.py --approve %s" % key, "approve (free); the next tick sends it"))
    if st in ("proposed", "approved"):
        cmds.append(("python scripts\\vamsa_findings.py --drop %s" % key, "drop (free)%s" % (
            "; it leaves the site at the next tick" if st == "approved" else "")))
    nx = "".join('<span class="btcopy">%s</span><span class="btnote">%s</span>' % (e(c), e(w)) for c, w in cmds)
    if st == "refused":
        nx = '<span class="muted">refused: it cannot be approved</span>'
    return ('<tr><td>%s</td><td>%s</td><td>%s</td><td><div class="gnft">%s</div><details class="wfex"><summary>the '
            'whole finding and its citations</summary><div>%s</div><div class="wfcmd">%s</div></details></td><td>%d</td>'
            '<td>%s</td><td>%s</td></tr>' % (
                e(f["n"]), e(f["kind"] or "-"), stx, e(short), e(f["text"]), e(", ".join(f["cites"]) or "none"),
                len(f["cites"]), "".join(chk) or '<span class="muted">-</span>', nx or '<span class="muted">-</span>'))


def _gn_sec_findings(e, al, reads, held, herr, extra, runs, tally, nheld) -> str:
    """DESK_GENEALOGY_2026_12_12: (2) our findings, dynasty by dynasty: the counts, the held, each finding and its
    decision to copy; the KEEP guard's note."""
    try:
        keep_on = _GN_KEEP.encode() in pathlib.Path(GEN_FINDINGS_PY).read_bytes()
    except OSError:
        keep_on = None
    nread = sum(1 for rd in reads.values() if not rd["err"])
    h = ['<h2>2. Our findings (data\\vamsa_findings)</h2><div class="btbox">']
    h.append('<div class="gnsum">%d approved (%s), %d proposed, %d dropped, %d refused; %d of %d dynasties read</div>' % (
        tally["approved"], ("none held back: all %d go to the site" % tally["approved"]) if not nheld else
        ("%d held back from the site, %d go to it" % (nheld, tally["approved"] - nheld)), tally["proposed"],
        tally["dropped"], tally["refused"], nread, len(al["dyn"])))
    h.append('<div>A finding is a sentence or three in our own words, citing the texts and the scholars (scripts\\'
             'vamsa_findings.py: one Claude call a dynasty, the machine&#39;s checks, then a person). Only an approved '
             'one goes to the site, and only while what it cites stands where it stood when it was read: when the '
             'alignment moves a generation or a verse it cites, index_sync.py holds it back until its dynasty is read '
             'again. A decision is free and changes one file (data\\vamsa_findings\\&lt;dynasty&gt;.json); the next '
             'tick (every 2 hours) sends it. Nothing is decided from this page: copy the line.</div>')
    h.append('<div style="margin-top:6px"><b>The guard</b> (VAMSA_FINDINGS_KEEP_2026_12_11): reading a dynasty again '
             '(--again --yes, paid) replaces all its findings, the approved ones too; it refuses while the dynasty has '
             'approved findings, names them and gives the command; --replace-approved goes on (the approved ones leave '
             'the site until the new ones are approved). %s</div>' % (
                 '<span class="btgood">Applied here.</span>' if keep_on else
                 '<span class="btwarn">Not applied here: python scripts\\patch_vamsa_findings_keep_2026_12_11.py</span>'
                 if keep_on is False else '<span class="btwarn">scripts\\vamsa_findings.py could not be read.</span>'))
    h.append("</div>")
    for d in al["dyn"]:
        slug, rd = d["slug"], reads.get(d["slug"])
        try:
            h.append(_gn_dyn(e, d, rd, held.get(slug) or {}, herr.get(slug) or "", al["at"]))
        except Exception as ex:   # that dynasty only
            h.append('<div class="btbad">%s: its findings could not be shown: %s</div>' % (
                e(slug), e("%s: %s" % (type(ex).__name__, str(ex)[:200]))))
    if extra:
        h.append('<div class="btbox btwarn" style="margin-top:12px">Read but not in the alignment (index_sync.py sends '
                 'the findings of the alignment&#39;s dynasties only): %s</div>' % e(", ".join(extra)))
    return "".join(h) + _gn_button(e, "findings") + _gn_kept(e, runs, "findings")


def _gn_dyn(e, d: dict, rd: dict, hd: dict, herr: str, al_at: str) -> str:
    """DESK_GENEALOGY_2026_12_12: one dynasty's findings."""
    slug = d["slug"]
    h = ['<div class="gndy" id="f-%s"><h3>%s <span class="muted">(%s)</span></h3>' % (e(slug), e(d["title"]), e(slug))]
    if rd is None or rd["err"]:
        if rd is None or rd["err"] == "missing":
            h.append('<div class="btnote">Not read yet.</div><span class="btcopy">python scripts\\vamsa_findings.py '
                     '--dynasty %s --yes</span><span class="btnote">reads it (paid: the Claude credit, a few cents); '
                     'python scripts\\vamsa_findings.py shows the plan and its estimate (free)</span></div>' % e(slug))
        else:
            h.append('<div class="btbad">data\\vamsa_findings\\%s.json %s.</div></div>' % (e(slug), e(rd["err"])))
        return "".join(h)
    n = {k: sum(1 for f in rd["fs"] if f["status"] == k) for k in _GN_FS}
    h.append('<div class="wfchips">%s<span>held back <b>%d</b></span></div>' % (
        "".join("<span>%s <b>%d</b></span>" % (k, n[k]) for k in _GN_FS), len(hd)))
    pin = rd["pinned"] or {}
    h.append('<div class="btnote">Read %s (%s, %s, $%.4f) against the alignment of %s%s.</div>' % (
        e(rd["at"].replace("T", " ") or "?"), e(rd["prompt"] or "?"), e(rd["model"] or "?"), rd["cost"],
        e(rd["aligned_at"].replace("T", " ") or "?"),
        " (the current one)" if rd["aligned_at"] and rd["aligned_at"] == al_at else
        (", an earlier one: its generations kept (pinned %s, by %s)" % (e(str(pin.get("at") or "?").replace("T", " ")),
                                                                      e(pin.get("by") or "?")))
        if rd["gens"] is not None and rd["pinned"] is not None else
        ", an earlier one: its generations kept with the reading" if rd["gens"] is not None else
        ", its generations not kept"))
    if rd["error"]:
        h.append('<div class="btbad">The reading failed: %s</div>' % e(rd["error"]))
    if herr:
        h.append('<div class="btwarn">Which findings are held back could not be worked out here: %s</div>' % e(herr))
    if hd:
        h.append('<div class="btwarn">%d approved finding(s) held back from the site: what they cite stands elsewhere '
                 'in the alignment now. Read the dynasty again (paid: the Claude credit, a few cents), then decide '
                 'the new findings:</div><span class="btcopy">python scripts\\vamsa_findings.py --dynasty %s --again '
                 '--yes</span><span class="btnote">refused by the guard while %s has approved findings</span>'
                 '<span class="btcopy">python scripts\\vamsa_findings.py --dynasty %s --again --replace-approved --yes'
                 '</span><span class="btnote">replaces them (they leave the site until the new ones are approved)'
                 '</span>' % (len(hd), e(slug), e(slug), e(slug)))
    trs = ""
    for f in rd["fs"]:
        try:
            trs += _gn_frow(e, slug, f, hd.get(f["n"]) if f["status"] == "approved" else None)
        except Exception as ex:   # that finding only
            trs += '<tr><td colspan="7" class="btbad">A finding could not be shown: %s</td></tr>' % e(
                "%s: %s" % (type(ex).__name__, str(ex)[:200]))
    h.append('<div class="srcwrap" style="margin-top:6px"><table class="srct"><thead><tr><th>#</th><th>Kind</th>'
             '<th>Status</th><th>The finding (its first line)</th><th>Citations</th><th>Checks</th><th>The decision, to '
             'copy</th></tr></thead><tbody>%s</tbody></table></div></div>' % (
                 trs or '<tr><td colspan="7" class="muted">The reading has no finding.</td></tr>'))
    return "".join(h)


def _gn_run_line(e, p: dict) -> str:
    """DESK_GENEALOGY_2026_12_12: what a run of index_sync.py found: the tables that differed, or none."""
    diff = [t for t in p["tables"] if t[3] or t[4]]
    if diff:
        return "; ".join("%s %d to send, %d to delete" % (t[0], t[3], t[4]) for t in diff)
    return "nothing differed" if p["verdict"] else "-"


def _gn_site(e, al, reads, held, last, p) -> str:
    """DESK_GENEALOGY_2026_12_12: what the last run says of the site's findings. index_sync.py records no count of
    them: when its verdict says the site equals the desk and nothing was aligned, read or decided since, the site
    carries the approved findings the desk sends (those not held back); else what changed since is said."""
    end = _gn_dt(last.get("end") or last.get("start"))
    also = " ".join(p["also"])
    if "our findings wait" in also:
        return ('<div class="btwarn">The site does not take our findings yet (C31): the run says "%s".</div>'
                % e(also[:300]))
    nheld = sum(len(v) for v in held.values())
    sent = sum(1 for rd in reads.values() if not rd["err"] for f in rd["fs"]
               if f["status"] == "approved" and not f["problems"]) - nheld
    head = ("The site&#39;s count of our findings: index_sync.py does not print it, so neither the log nor this page "
            "has it. ")
    if "equal" not in p["verdict"] or end is None:
        return '<div>%sThe last run did not say the site equals the desk: see its verdict above.</div>' % head
    since = []
    t = _gn_dt(al["at"])
    if t is not None and t > end:
        since.append("aligned again at %s" % al["at"].replace("T", " "))
    for slug, rd in reads.items():
        if rd["err"]:
            continue
        t = _gn_dt(rd["at"])
        if t is not None and t > end:
            since.append("%s read again at %s" % (slug, rd["at"].replace("T", " ")))
        k = sum(1 for f in rd["fs"] if (_gn_dt(f["reviewed_at"]) or end) > end)
        if k:
            since.append("%s: %d decision(s)" % (slug, k))
    if not since:
        return ('<div>%sIts last run found the site&#39;s genealogies equal to the desk&#39;s, and nothing has been '
                'aligned, read or decided since: the site carries the <b>%d</b> approved finding(s) the desk sends '
                '(%d held back).</div>' % (head, sent, nheld))
    return ('<div>%sIts last run found the site equal to the desk; since then: %s. The next tick sends what changed '
            '(<b>%d</b> approved finding(s) to be on the site, %d held back).</div>' % (
                head, e("; ".join(since[:12]) + ("; ..." if len(since) > 12 else "")), sent, nheld))


def _gn_sec_sync(e, al, reads, held, runs, lruns, lerr) -> str:
    """DESK_GENEALOGY_2026_12_12: (3) the sync: the tick's runs of index_sync.py from its log, what the last one sent
    and held back, what it says of the site's findings, and the last Sync plan from this page."""
    import datetime as _dt
    path = str(GEN_MIRROR_LOG)
    h = ['<h2>3. The sync to the site (scripts\\index_sync.py)</h2><div class="btbox">',
         '<div>index_sync.py keeps no record of its own runs. The scheduled task (scripts\\corpus_mirror_task.ps1, '
         'every 2 hours) runs <b>index_sync.py --apply --if-configured --dynasty-works every</b> and writes its output '
         'to <b>%s</b>, read here (its last %d KB). A run by hand prints to its window only: it is not in the log.'
         '</div>' % (e(path), _GN_TAIL // 1024)]
    plan = '<span class="btcopy">python scripts\\index_sync.py --dynasty-works every</span>'
    if lerr or not lruns:
        h.append('<div class="btwarn" style="margin-top:6px">%s: no run of the sync can be shown from it. Its plan '
                 '(free: what would be sent, what is held back) is below (Sync plan), or:</div>%s' % (
                     e(("The log is not here" if lerr == "missing" else "The log %s" % lerr) if lerr else
                       "The log's last %d KB hold no run of index_sync.py" % (_GN_TAIL // 1024)), plan))
    else:
        last = lruns[-1]
        p = _gn_parse(last["lines"])
        end = _gn_dt(last["end"])
        nxt = ""
        if end is not None:
            nxt = " The next tick about %s (every 2 hours, while the PC is awake)." % (
                end + _dt.timedelta(hours=2)).isoformat(sep=" ")[:16]
        h.append('<div style="margin-top:6px">The last run: <b>%s</b>, rc <b>%s</b>%s, %s.%s</div>' % (
            e(("ended " + _gn_when(last["end"])) if last["end"] else "not ended in the log (running now, or cut off)"),
            e(last["rc"] if last["rc"] is not None else "?"), (", %s s" % e(last["secs"])) if last["secs"] else "",
            e("APPLY (it sends)" if last["mode"] == "APPLY" else last["mode"]), e(nxt)))
        if p["verdict"]:
            h.append("<div>VERDICT: %s</div>" % e(p["verdict"]))
        for x in p["refuse"]:
            h.append('<div class="btbad">%s</div>' % e(x))
        h.append("<div>What differed: %s</div>" % e(_gn_run_line(e, p)))
        if p["held"]:
            h.append('<div class="btwarn">Held back: %d finding(s):</div>%s' % (len(p["held"]), "".join(
                '<div class="wfwhy">%s finding %s: %s</div>' % (e(a), e(b), e(c)) for a, b, c in p["held"])))
        else:
            h.append("<div>Held back: none.</div>")
        for x in p["waiting"] + p["also"]:
            h.append('<div class="btnote">%s</div>' % e(x))
        if any("\ufffd" in ln for ln in last["lines"]):
            h.append('<div class="btnote">Names outside ASCII are garbled in this log (PowerShell writes it in the '
                     'system&#39;s code page); the Sync plan below shows them as they are.</div>')
        h.append(_gn_site(e, al, reads, held, last, p))
        trs = ""
        for r in reversed(lruns[-_GN_SHOWN:]):
            q = _gn_parse(r["lines"])
            trs += ('<tr><td><span class="wfnum">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td>'
                    '<td>%s</td></tr>' % (e(r["end"] or ("started after " + (r["start"] or "?"))), e(r["mode"]),
                                          e(r["rc"] if r["rc"] is not None else "?"), e(r["secs"] or "-"), len(q["held"]),
                                          e(_gn_run_line(e, q)), e((q["verdict"] or "-")[:220])))
        h.append('<div class="srcwrap" style="margin-top:8px"><table class="srct"><thead><tr><th>Ended</th><th>Mode</th>'
                 '<th>rc</th><th>Took (s)</th><th>Held back</th><th>What differed</th><th>Verdict</th></tr></thead>'
                 '<tbody>%s</tbody></table></div>' % trs)
    h.append("</div>")
    r = runs.get("sync")
    if r:
        q = _gn_parse((r.get("out") or "").splitlines())
        hh = _gn_hours(r.get("as_of"))
        h.append('<div class="btbox" style="margin-top:8px"><div>The last Sync plan from this page: <b>%s</b>, %s.%s</div>'
                 '<div>VERDICT: %s</div><div>What differs: %s</div>%s%s</div>' % (
                     e(_gn_when(r.get("as_of")) or "?"), _gn_rc(e, r),
                     (' <span class="btwarn">Older than %d hours: plan again.</span>' % _GN_STALE_H)
                     if hh is None or hh > _GN_STALE_H else "", e(q["verdict"] or "-"), e(_gn_run_line(e, q)),
                     ('<div class="btwarn">Held back: %d finding(s):</div>%s' % (len(q["held"]), "".join(
                         '<div class="wfwhy">%s finding %s: %s</div>' % (e(a), e(b), e(c)) for a, b, c in q["held"])))
                     if q["held"] else "<div>Held back: none.</div>",
                     "".join('<div class="btnote">%s</div>' % e(x) for x in q["waiting"] + q["also"])))
    return "".join(h) + _gn_button(e, "sync") + _gn_kept(e, runs, "sync")


def _gn_sec_cmds(e) -> str:
    """DESK_GENEALOGY_2026_12_12: (4) the commands, in order, to copy."""
    rows = (("python scripts\\vamsa_align.py", "the alignment again (free; rewrites data\\vamsa_read\\aligned.json)"),
            ("python scripts\\vamsa_findings.py --report", "the findings and their checks; exports\\vamsa_findings.md "
                                                           "(free)"),
            ("python scripts\\vamsa_findings.py --approve DYNASTY:N --drop DYNASTY:N",
             "a person's decision (free; each finding's own line is above)"),
            ("python scripts\\index_sync.py --dynasty-works every", "the plan: what would be sent, what is held back "
                                                                     "(free)"),
            ("python scripts\\index_sync.py --dynasty-works every --apply", "sends now (the task does it every 2 hours); "
                                                                            "not from this page"),
            ("python scripts\\vamsa_findings.py --dynasty DYNASTY --again --yes", "reads a dynasty again (paid: the "
             "Claude credit, a few cents); refused while it has approved findings"),
            ("python scripts\\vamsa_findings.py --dynasty DYNASTY --again --replace-approved --yes",
             "and replaces its approved findings too (they leave the site until the new ones are approved)"))
    return ('<h2>4. The commands, in order</h2><div class="btbox">%s</div>' % "".join(
        '<span class="btcopy">%s</span><span class="btnote">%s</span>' % (e(c), e(w)) for c, w in rows))


@app.post("/api/genealogy/run")
def api_genealogy_run():
    """DESK_GENEALOGY_2026_12_12: one of the three free runs of /genealogy as a desk job (kind repair, doc genealogy):
    {"step": "align"} vamsa_align.py, {"step": "findings"} vamsa_findings.py --report, {"step": "sync"} index_sync.py
    --dynasty-works every. The step's name chooses one of the three fixed commands; nothing else of the body is read.
    The rules of /api/witness-first/confirm: local only, a JSON request from this desk's own page; one run at a time."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "local only"}), 403
    if not request.is_json or not _wf_same_origin():
        return jsonify({"error": "a JSON request from this desk's own page only"}), 403
    data = request.get_json(silent=True)
    step = data.get("step") if isinstance(data, dict) else None
    if not isinstance(step, str) or step not in _GN_STEPS:
        return jsonify({"error": "step must be align, findings or sync"}), 400
    modes = [v[0] for v in _GN_STEPS.values()]
    mode, name, args, _label, _note = _GN_STEPS[step]
    with _GN_RUN_LOCK:   # two clicks at once on two steps: the second sees the first
        with JOBS_LOCK:
            busy = [(j.id, j.mode) for j in JOBS.values() if j.ok is None and j.mode in modes]
        if busy:
            return jsonify({"error": "a genealogy run is going already (%s): wait for it to end" % busy[0][1],
                            "running": busy[0][0]}), 409
        jid = launch("repair", "genealogy", py(script(name), *args), mode=mode)
    threading.Thread(target=_gn_watch, args=(jid, step), daemon=True).start()   # kept when it ends, failed or not
    return jsonify({"job": jid, "kind": "repair", "step": mode})


# ── Launch Datasette (SQL explorer) on a consistent snapshot, from the UI ──────
_DATASETTE = {"proc": None, "port": 8001}

def _port_serving(host, port):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(0.4)
    try:
        s.connect((host, int(port))); return True
    except Exception:
        return False
    finally:
        try: s.close()
        except Exception: pass

@app.post("/api/db/open")
def api_db_open():
    """Open the corpus in Datasette for SQL querying. Snapshots the live DB
    (consistent copy — never opens the writable DB in a GUI), then launches
    Datasette read-only on the snapshot. Idempotent: if something is already
    serving the port, just returns its URL."""
    import shutil, subprocess as sp
    data = request.get_json(force=True) or {}
    db   = data.get("db") or "data/context.db"
    port = int(_DATASETTE["port"])
    url  = f"http://127.0.0.1:{port}"
    # FILTERS3_2026_09_27: say how old the snapshot is, and refresh it when
    # asked or when it is older than max_age_s (default 600) - but only a
    # Datasette THIS dashboard started; one left by an earlier dashboard
    # process is reported, never killed from here.
    _snap = ROOT / "query_snapshot.db"
    _age = (time.time() - _snap.stat().st_mtime) if _snap.exists() else None
    if _port_serving("127.0.0.1", port):
        _p = _DATASETTE.get("proc")
        _owned = _p is not None and _p.poll() is None
        try:
            _max = float(data.get("max_age_s", 600))
        except (TypeError, ValueError):
            _max = 600.0
        _want = bool(data.get("refresh")) or (_age is not None and _age > _max)
        if not (_want and _owned):
            return jsonify({"url": url, "status": "already-running",
                            "snapshot_age_s": int(_age) if _age is not None else None,
                            "owned": _owned, "stale": bool(_want and not _owned)})
        _p.terminate()
        try:
            _p.wait(timeout=10)
        except Exception:
            _p.kill()
        for _i in range(20):
            if not _port_serving("127.0.0.1", port):
                break
            time.sleep(0.5)
    if not shutil.which("datasette"):
        return jsonify({"error": "Datasette is not installed. Run:  pip install datasette"}), 500
    snap = str((ROOT / "query_snapshot.db").resolve())
    try:
        r = sp.run(py(script("db_backup.py"), db, snap),
                   capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout or "")[-300:]
            return jsonify({"error": f"snapshot failed (is a job writing the DB?): {tail}"}), 500
    except Exception as e:
        return jsonify({"error": f"snapshot error: {e}"}), 500
    try:
        _DATASETTE["proc"] = sp.Popen(
            ["datasette", snap, "-h", "127.0.0.1", "--port", str(port),
             "--setting", "sql_time_limit_ms", "8000"],
            stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    except Exception as e:
        return jsonify({"error": f"could not launch Datasette: {e}"}), 500
    return jsonify({"url": url, "status": "starting", "snapshot": snap})


# ──────────────────────────────────────────────────────────────────────────────
# Static dashboard is maintained in scripts/dashboard_static.html (canonical).
# The embedded fallback below is intentionally minimal — it is only written to
# disk if dashboard_static.html is missing entirely (e.g. fresh clone without
# the file). It redirects the user to regenerate the file.
# ──────────────────────────────────────────────────────────────────────────────

_DASHBOARD_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Sanskrit Automaton \u2014 dashboard file missing</title>
<style>
 body{font-family:system-ui,-apple-system,sans-serif;background:#12100e;color:#e8e0d0;
      max-width:640px;margin:60px auto;padding:0 22px;line-height:1.65}
 h1{color:#e0b062;font-size:20px;font-weight:600}
 code{background:#221e18;padding:2px 7px;border-radius:5px;color:#e0b062;
      font-family:ui-monospace,Consolas,monospace}
 p{margin:14px 0}
</style></head>
<body>
<h1>\u0938\u0902\u0938\u094d\u0915\u0943\u0924 \u00b7 Dashboard file not found</h1>
<p>The canonical UI file <code>scripts/dashboard_static.html</code> is missing, so this
minimal placeholder is served in its place. The full dashboard cannot render without it.</p>
<p>Restore it from version control and restart the dashboard:</p>
<p><code>git checkout -- scripts/dashboard_static.html</code></p>
<p>The API (<code>/api/status</code>, <code>/api/translate</code>, \u2026), the reader
(<code>/reader/&lt;doc&gt;</code>), the library (<code>/library</code>) and Ask
(<code>/ask</code>) pages keep working \u2014 only this landing page is degraded.</p>
</body></html>"""

# DESK_READ_2026_12_12 -----------------------------------------------------------------------------------------------
# The owner, 12 Dec 13:31, with the desk's home and /witness-first: "i dont see a ui/ux to get to the scholarly editions
# and translations from the attached entry points." /read ("Read the texts", the first item under Texts): one row a text
# of the database, with its kind (a scan, or an e-text witness and its scan), its verses, its working English and Hindi,
# its scholarly English, its state in the register, its editions (made here; published on Srangam) and the ways to read
# it: /reader/<doc>, /scholar/<doc> (and as prose), /desk/<doc>/edition, the published edition (the site serves
# public/scholarly/<slug>.html; its /editions page lists them) and the text's page in the site's working corpus
# (/corpus/<doc>, for signed-in readers) when the mirror's own rule puts it there. The same links on the dashboard's rows
# (/api/status: "read", only when it holds something), on /witness-first and on /batches.
# The counts come from one snapshot, data\desk_counts.json (scripts/desk_counts.py: one grouped query a table), for /read
# and for the totals of /library on the desk's own database (its count scanned all 225,862 passages: 49 s on a cold
# disk): built as a desk job when it is missing or older than READ_COUNTS_MAX_AGE_S, and on "Refresh counts (free)"; each
# page says the time the counts are of and renders at once, never waiting for a count. Read only; a table or a file
# missing is said, never raised.
READ_SITE = "https://srangam.nartiang.org"                # publish_editions.SITE_URL; the routes: its src/App.tsx
READ_EDITIONS_FILE = ROOT / "configs" / "editions.json"   # publish_editions.py's config: its site_repo and its entries
READ_SITE_INDEX = None                                    # the site's public/scholarly/index.json; None: site_repo's
READ_EXPORTS_DIR = None                                   # None: ROOT/exports, where /desk/<doc>/edition looks
READ_SYNC_LOG = ROOT / "data" / "corpus_sync_log.jsonl"   # corpus_sync.py's log: what its runs did of each witness
READ_RAW_DIR = None                                       # None: ROOT/data/raw, the OCR's pages (<doc>_<NNNN>.jsonl)
READ_COUNTS_FILE = ROOT / "data" / "desk_counts.json"     # written by scripts/desk_counts.py only (git-ignored)
READ_COUNTS_MAX_AGE_S = 12 * 3600.0                       # the owner's rule: a snapshot read again every 12 hours at most
READ_AUTO_EVERY_S = 600.0                                 # a build a page starts by itself: not more often than this
READ_TTL_S = 30.0
_RD_CACHE = {"at": 0.0, "key": None, "res": None}
_RD_SITE = {"at": 0.0, "key": None, "dbkey": None, "res": None}
_RD_EDS = {"key": None, "ikey": None, "ip": None, "res": None}
_RD_MADE = {"key": None, "names": []}
_RD_RUNS = {"key": None, "res": None}
_RD_KNOWN = {"at": 0.0, "key": None, "res": None}
READ_SITE_DB_EVERY_S = 60.0                               # the database changed: the site's set read again at most this often
_RD_COUNTS = {"key": None, "res": None}
_RD_AUTO = {"at": 0.0}
_RD_RUN_LOCK = threading.Lock()
_RD_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
_RD_FILE = re.compile(r"^/scholarly/[a-z0-9][a-z0-9-]{0,80}\.html$")
_RD_STATES = {"released": "released", "witness": "a witness (local only)",
              "in_repair": "in repair (the site keeps its last version)", "withdrawn": "withdrawn from the site",
              "held": "held: set aside for a better scan"}


def _rd_q(code) -> str:
    """DESK_READ_2026_12_12: a code as one segment of a path."""
    from urllib.parse import quote
    return quote(str(code), safe="")


def _rd_json(path):
    """DESK_READ_2026_12_12: a JSON file read with one short open, read and close (no handle kept: on Windows the
    writer's os.replace waits for none), or None."""
    try:
        with open(str(path), "rb") as f:
            raw = f.read()
        return json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def _rd_stat(path):
    """DESK_READ_2026_12_12: (mtime_ns, size) of a file, or None: the key the caches below are read again by."""
    try:
        st = os.stat(str(path))
        return (st.st_mtime_ns, st.st_size)
    except (OSError, TypeError, ValueError):
        return None


def _rd_epoch(at, utc: bool):
    """DESK_READ_2026_12_12: a time as the files write it (the mirror's log: UTC, ...Z; the register and
    data/witnesses.jsonl: this machine's time) in seconds, or None."""
    try:
        t = time.strptime(str(at)[:19], "%Y-%m-%dT%H:%M:%S")
        import calendar
        return float(calendar.timegm(t)) if utc else time.mktime(t)
    except (ValueError, TypeError, OverflowError):
        return None


def _rd_ed(slug: str, x: dict, published: bool) -> dict:
    """DESK_READ_2026_12_12: one edition: its address on the site (the index's "file", else /scholarly/<slug>.html as
    publish_editions.py writes it), its prose (the index's "prose"), its pages and verses."""
    f = str(x.get("file") or "") if published else ""
    pr = str(x.get("prose") or "") if published else ""
    pg = x.get("pages") if isinstance(x.get("pages"), list) else []
    return {"slug": slug, "title": str(x.get("title") or slug), "published": published,
            "url": READ_SITE + (f if _RD_FILE.match(f) else "/scholarly/%s.html" % slug),
            "prose": (READ_SITE + pr) if _RD_FILE.match(pr) else "",
            "pages": ("%s-%s" % (pg[0], pg[1])) if len(pg) == 2 else "",
            "verses": x.get("verses") if published and isinstance(x.get("verses"), int) else None}


def _rd_editions() -> tuple:
    """DESK_READ_2026_12_12: ({doc: [edition, ...]}, a note): the entries of configs/editions.json that are enabled,
    each published when the site's index (public/scholarly/index.json in the config's site_repo) lists it, and the
    index's editions no longer enabled here (the site serves them all the same). Read again only when one of the two
    files changes. Never raises."""
    ek = (_rd_stat(READ_EDITIONS_FILE), str(READ_EDITIONS_FILE), str(READ_SITE_INDEX))
    c = _RD_EDS
    if c["res"] is not None and c["key"] == ek and _rd_stat(c["ip"]) == c["ikey"]:
        return c["res"]
    cfg = _rd_json(READ_EDITIONS_FILE)
    cfg = cfg if isinstance(cfg, dict) else {}
    ents = [x for x in (cfg.get("editions") if isinstance(cfg.get("editions"), list) else []) if isinstance(x, dict)]
    ip = READ_SITE_INDEX
    if ip is None and cfg.get("site_repo"):
        ip = pathlib.Path(str(cfg["site_repo"])) / "public" / "scholarly" / "index.json"
    idx = _rd_json(ip) if ip is not None else None
    pub = {}
    if isinstance(idx, dict) and isinstance(idx.get("editions"), list):
        for x in idx["editions"]:
            if isinstance(x, dict) and _RD_SLUG.match(str(x.get("slug") or "")):
                pub[str(x["slug"])] = x
    note = "" if isinstance(idx, dict) else ("the site's index of the editions (%s) cannot be read here: an edition "
                                             "enabled in configs\\editions.json is shown, not whether it is on the site"
                                             % (ip or "configs\\editions.json names no site_repo"))
    out, seen = {}, set()
    for x in ents:
        slug = str(x.get("slug") or "")
        if not x.get("enabled") or not _RD_SLUG.match(slug) or not x.get("doc"):
            continue
        seen.add(slug)
        out.setdefault(str(x["doc"]), []).append(_rd_ed(slug, pub.get(slug) or x, slug in pub))
    for slug, x in pub.items():
        if slug not in seen and x.get("doc"):
            out.setdefault(str(x["doc"]), []).append(_rd_ed(slug, x, True))
    c.update(key=ek, ip=ip, ikey=_rd_stat(ip) if ip is not None else None, res=(out, note))
    return out, note


def _rd_edition_re(code: str):
    """DESK_READ_2026_12_12: the name of a text's scholarly edition as export_html.py writes it,
    <doc>_<from>-<to>[_tri]_scholar.html, and no other text's (the pattern <doc>_*_scholar.html of
    markandeya_purana also took markandeya_purana_w_gretil_626-780_scholar.html, its witness's)."""
    import export_html as _ex
    return re.compile(r"^%s_\d+-\d+(?:_[A-Za-z]+)?_scholar\.html$" % re.escape(_ex._safe_filename(str(code))), re.I)


def _rd_made(codes) -> set:
    """DESK_READ_2026_12_12: the codes that have a scholarly edition for /desk/<doc>/edition to serve (_rd_edition_re);
    the folder listed again only when it changes. Never raises."""
    d_ = pathlib.Path(READ_EXPORTS_DIR) if READ_EXPORTS_DIR is not None else ROOT / "exports"
    k = (str(d_), _rd_stat(d_))
    if _RD_MADE["key"] != k:
        try:
            names = [n for n in os.listdir(str(d_)) if n.lower().endswith("_scholar.html")]
        except OSError:
            names = []
        _RD_MADE.update(key=k, names=names)
    out = set()
    for c in codes:
        try:
            rx = _rd_edition_re(c)
        except Exception:
            continue
        if any(rx.match(n) for n in _RD_MADE["names"]):
            out.add(c)
    return out


_RD_ON = (": sent", ": the site keeps its copy")
_RD_OFF = (": released and licensed", ": not sent")


def _rd_runs() -> dict:
    """DESK_READ_2026_12_12: the mirror's successful runs in the last 512 KB of its log (apply true, stopped "done", no
    error: the 24 failed runs of 25-30 Nov say nothing of the site): {"last": the newest one's time (UTC, ...Z), "seen":
    {witness: (on the site, the time of the newest successful run that says so)}}. A run scoped to one text (corpus_sync.py
    --doc X; the log does not record the scope) speaks of X's witnesses only, so each witness is decided by the newest
    successful run that names it, sent / kept on the site, or not sent. Read again only when the log changes."""
    k = (str(READ_SYNC_LOG), _rd_stat(READ_SYNC_LOG))
    if _RD_RUNS["key"] == k and _RD_RUNS["res"] is not None:
        return _RD_RUNS["res"]
    res = {"last": "", "seen": {}}
    try:
        with open(str(READ_SYNC_LOG), "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 524288))
            data = f.read()
    except OSError:
        data = b""
    for line in data.decode("utf-8", "replace").splitlines():   # oldest first: a newer run overrides
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not (isinstance(r, dict) and r.get("apply") is True and r.get("stopped") == "done" and not r.get("error")):
            continue
        ts = str(r.get("ts") or "")
        res["last"] = ts
        for x in [str(y) for k_ in ("witnesses", "held") for y in (r.get(k_) or []) if isinstance(y, str)]:
            c, sep, rest = x.partition(":")
            if " kept as it is on the site" in c:
                res["seen"][c.split(" kept as it is on the site")[0].strip()] = (True, ts)
            elif sep and c.strip() and " " not in c.strip():   # "<code>: ...", a code has no space
                tail = ":" + rest
                if tail.startswith(_RD_ON):
                    res["seen"][c.strip()] = (True, ts)
                elif tail.startswith(_RD_OFF):
                    res["seen"][c.strip()] = (False, ts)
    _RD_RUNS.update(key=k, res=res)
    return res


def _rd_site_files() -> list:
    """DESK_READ_2026_12_12: the files the mirror's rule reads (corpus_sync.py: its register, witnesses, confirmed
    keys, editions and rights; SA_* name others, the tests) and its log: the site's set is read again when one changes."""
    return [READ_SYNC_LOG, WITNESSES_LOG,
            pathlib.Path(os.environ.get("SA_SOURCE_VERDICTS") or (ROOT / "data" / "source_verdicts.jsonl")),
            pathlib.Path(os.environ.get("SA_WITNESSES") or (ROOT / "data" / "witnesses.jsonl")),
            pathlib.Path(os.environ.get("SA_WITNESS_CONFIRMED") or (ROOT / "data" / "witness_confirmed.jsonl")),
            pathlib.Path(os.environ.get("SA_EDITIONS") or (ROOT / "configs" / "editions.json")),
            ROOT / "configs" / "edition_rights.json"]


def _rd_site(dbp) -> dict:
    """DESK_READ_2026_12_12: {"codes", "at", "at_s", "when", "note"}: the texts in the site's working corpus. A scan by
    the mirror's own rule (corpus_sync.live_docs: not retired, not withdrawn); an e-text witness by the newest successful
    run that names it (_rd_runs: sent, or kept there as it is; until C32 a released witness waits). "at" the newest
    successful run (its seconds "at_s"); "when" {witness: the run that decided it}. Read again when one of its files
    changes, or the database did and READ_SITE_DB_EVERY_S passed: a poll that finds nothing changed reads no file.
    Never raises."""
    p = pathlib.Path(dbp)
    key = (str(p),) + tuple(_rd_stat(f) for f in _rd_site_files())
    dbkey = (_rd_stat(p), _rd_stat(str(p) + "-wal"))
    c, now_ = _RD_SITE, time.time()
    if c["res"] is not None and c["key"] == key and (c["dbkey"] == dbkey or now_ - c["at"] < READ_SITE_DB_EVERY_S):
        return c["res"]
    res = {"codes": set(), "at": "", "at_s": None, "when": {}, "note": ""}
    try:
        import corpus_sync as _cs
        if not p.exists():
            raise OSError("the database is not here")
        con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            codes = [str(r[0]) for r in con.execute("SELECT code FROM docs") if r[0]]
            live = {str(r[1]) for r in _cs.live_docs(con)}
        finally:
            con.close()
        runs = _rd_runs()
        wl = _bt_witnesses()
        for code in codes:
            if "__w_" not in code and code not in wl:
                if code in live:
                    res["codes"].add(code)
            elif (runs["seen"].get(code) or (False, ""))[0]:
                res["codes"].add(code)
                res["when"][code] = runs["seen"][code][1]
        res["at"] = runs["last"]
        res["at_s"] = _rd_epoch(runs["last"], True)
        if not runs["last"]:
            res["note"] = ("the mirror's log (data\\corpus_sync_log.jsonl) has no successful run: no e-text witness is "
                           "shown on the site")
    except Exception as ex:
        res["note"] = "which texts are on the site cannot be read here (%s: %s)" % (type(ex).__name__, str(ex)[:160])
    c.update(at=now_, key=key, dbkey=dbkey, res=res)
    return res


def _rd_site_say(code: str, site: dict, changed_s):
    """DESK_READ_2026_12_12: (the label, its title) of a text on the site; a text that changed after the run that put it
    there (its register, its pages, its witness's lines; changed_s, this machine's seconds) is there "by the mirror's rule
    (sent at its next run)", never claimed live."""
    ref = site.get("when", {}).get(code) or site.get("at") or ""
    ref_s = _rd_epoch(ref, True) if ref else None
    if ref_s is None or (changed_s is not None and changed_s > ref_s):
        return ("On the site (next run)", "By the mirror's rule (sent at its next run): it changed after the mirror's "
                "last successful run%s" % ((" (%s)" % ref.replace("T", " ")) if ref else ""))
    return ("On the site", "Its page in the working corpus on Srangam, for signed-in readers: by the mirror's rule, "
            "sent by its run of %s" % ref.replace("T", " "))


def _rd_known() -> set:
    """DESK_READ_2026_12_12: the codes in the desk's database (its docs table), kept READ_TTL_S seconds; None when it
    cannot be read (the links are then given as they are)."""
    now_, k = time.time(), str(DESK_DB)
    if _RD_KNOWN["key"] == k and now_ - _RD_KNOWN["at"] < READ_TTL_S:
        return _RD_KNOWN["res"]
    res = None
    try:
        p = pathlib.Path(DESK_DB)
        if p.exists():
            con = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                res = {str(r[0]) for r in con.execute("SELECT code FROM docs") if r[0]}
            finally:
                con.close()
    except sqlite3.Error:
        res = None
    _RD_KNOWN.update(at=now_, key=k, res=res)
    return res


_RD_PAGES = {"at": 0.0, "key": None, "res": {}}


def _rd_changed() -> dict:
    """DESK_READ_2026_12_12: {code: this machine's seconds of its last page file}: one listing of data/raw (the OCR's
    pages, <doc>_<NNNN>.jsonl: the time of each text's highest-numbered page, one stat a text, never one a page: data/raw
    holds 14,459 files) and of WITNESS_DIR (data/raw_witness: each witness's folder). A repair's pages are told by the
    register. Read again when either folder changes, or after 10 minutes. Never raises."""
    raw = pathlib.Path(READ_RAW_DIR) if READ_RAW_DIR is not None else ROOT / "data" / "raw"
    wd = pathlib.Path(WITNESS_DIR)
    k, now_ = (str(raw), _rd_stat(raw), str(wd), _rd_stat(wd)), time.time()
    if _RD_PAGES["key"] == k and now_ - _RD_PAGES["at"] < 600.0:
        return _RD_PAGES["res"]
    out, top = {}, {}
    try:
        with os.scandir(str(raw)) as it:
            for en in it:
                n = en.name
                if not n.endswith(".jsonl") or "_" not in n:
                    continue
                code, _sep, num = n[:-6].rpartition("_")
                if num.isdigit() and (code not in top or int(num) > top[code][0]):
                    top[code] = (int(num), n)
    except OSError:
        pass
    for code, (_n, name) in top.items():
        try:
            out[code] = os.stat(str(raw / name)).st_mtime
        except OSError:
            continue
    try:
        with os.scandir(str(wd)) as it:
            for en in it:
                try:
                    out[en.name] = max(out.get(en.name, 0.0), en.stat().st_mtime)
                except OSError:
                    continue
    except OSError:
        pass
    _RD_PAGES.update(at=now_, key=k, res=out)
    return out


def _rd_n(x) -> int:
    return int(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 else 0


def _rd_counts() -> dict:
    """DESK_READ_2026_12_12: the snapshot data\\desk_counts.json: {"ok", "why" (missing | unreadable), "docs": {code:
    counts}, "as_of", "age_s", "secs", "missing", "errors", "_key"}; read again only when the file changes. Never
    raises."""
    p = pathlib.Path(READ_COUNTS_FILE)
    try:
        st = p.stat()
    except OSError:
        return {"ok": False, "why": "missing", "docs": {}, "_key": None, "age_s": None}
    key = (str(p), st.st_mtime_ns, st.st_size)
    if _RD_COUNTS["key"] != key:
        d = _rd_json(p)
        if isinstance(d, dict) and isinstance(d.get("docs"), dict):
            res = {"ok": True, "why": "", "docs": {str(c): x for c, x in d["docs"].items() if isinstance(x, dict)},
                   "as_of": str(d.get("as_of") or "")[:19], "secs": d.get("secs") if isinstance(d.get("secs"), (int, float))
                   else None, "missing": [str(x) for x in d.get("missing") or [] if isinstance(x, str)][:10],
                   "errors": [str(x)[:200] for x in d.get("errors") or [] if isinstance(x, str)][:10], "_key": key,
                   "mtime": st.st_mtime}
        else:
            res = {"ok": False, "why": "unreadable", "docs": {}, "_key": key, "mtime": st.st_mtime}
        _RD_COUNTS.update(key=key, res=res)
    res = dict(_RD_COUNTS["res"])
    res["age_s"] = max(0.0, time.time() - float(res.get("mtime") or 0))
    return res


def _rd_counts_job() -> str:
    """DESK_READ_2026_12_12: the counts' desk job running or waiting (kind repair, doc desk_counts), or ''."""
    with JOBS_LOCK:
        for j in JOBS.values():
            if j.ok is None and j.kind == "repair" and j.doc == "desk_counts":
                return j.id
    return ""


def _rd_counts_start() -> str:
    """DESK_READ_2026_12_12: python scripts\\desk_counts.py as a desk job (free, read only), one at a time: the job."""
    with _RD_RUN_LOCK:
        jid = _rd_counts_job()
        if jid:
            return jid
        return launch("repair", "desk_counts", py(script("desk_counts.py"), "--db", str(DESK_DB), "--out",
                                                   str(READ_COUNTS_FILE)), mode="desk_counts")


def _rd_counts_auto(snap: dict) -> str:
    """DESK_READ_2026_12_12: the build a page starts by itself when the snapshot is missing, unreadable or older than
    READ_COUNTS_MAX_AGE_S, for a request to this desk by its own name (_bt_local_host), at most every READ_AUTO_EVERY_S;
    the job running, or ''. Never raises."""
    try:
        jid = _rd_counts_job()
        if jid:
            return jid
        old = not snap.get("ok") or float(snap.get("age_s") or 0) > READ_COUNTS_MAX_AGE_S
        if old and _bt_local_host() and time.time() - _RD_AUTO["at"] > READ_AUTO_EVERY_S:
            _RD_AUTO["at"] = time.time()
            return _rd_counts_start()
    except Exception:
        pass
    return ""


_RD_COUNTS_JS = """<script>/* DESK_READ_2026_12_12: Refresh counts (free): scripts\\desk_counts.py as a desk job; read again when it ends */
function rdCountsWatch(id){
  fetch('/api/job/' + encodeURIComponent(id)).then(function(r){ return r.json(); }).then(function(j){
    var o = document.getElementById('rdcout');
    if (j.error){ if (o) o.textContent = 'the job is not known here: ' + j.error; return; }
    if (j.state === 'done'){
      if (o) o.textContent = j.ok ? 'counted: the page reads them again' : 'it did not finish (the History has why)';
      if (j.ok) setTimeout(function(){ location.reload(); }, 800);
      return;
    }
    if (o) o.textContent = 'counting (free; a minute or so)...';
    setTimeout(function(){ rdCountsWatch(id); }, 3000);
  }).catch(function(){ setTimeout(function(){ rdCountsWatch(id); }, 5000); });
}
function rdCounts(btn){
  btn.disabled = true;
  var o = document.getElementById('rdcout');
  if (o) o.textContent = 'starting...';
  fetch('/api/read/counts', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'})
    .then(function(r){ return r.json(); }).then(function(d){
      if (!d.job){ if (o) o.textContent = 'Could not start: ' + (d.error || 'unknown'); btn.disabled = false; return; }
      rdCountsWatch(d.job);
    }).catch(function(e){ if (o) o.textContent = 'Request failed: ' + e; btn.disabled = false; });
}
(function(){ var r = document.getElementById('rdcounts'); if (r && r.getAttribute('data-job')) rdCountsWatch(r.getAttribute('data-job')); })();
</script>"""


def _rd_counts_html(snap: dict, job: str, e) -> str:
    """DESK_READ_2026_12_12: the time the counts are of, with Refresh counts (free); a build going said so. Styled in
    place: /read and /library alike."""
    btn = ('<button onclick="rdCounts(this)" style="background:#1e1b16;border:1px solid #2a271f;color:#ede4cc;'
           'border-radius:7px;padding:4px 10px;font:inherit;font-size:11.5px;font-weight:600;cursor:pointer" '
           'title="python scripts\\desk_counts.py: one grouped query a table, read only; a minute or so on a cold disk">'
           'Refresh counts (free)</button> <span id="rdcout">%s</span>' % ("counting (free; a minute or so)..." if job
                                                                          else ""))
    old = False
    if snap.get("ok"):
        old = float(snap.get("age_s") or 0) > READ_COUNTS_MAX_AGE_S
        say = ("The counts are of <b>%s</b> (data\\desk_counts.json%s; read again every %d hours%s)." % (
            e(str(snap.get("as_of") or "?").replace("T", " ")), (", counted in %.1f s" % snap["secs"])
            if snap.get("secs") is not None else "", int(READ_COUNTS_MAX_AGE_S // 3600),
            (": older than that, being read again now" if job else ": older than that, press Refresh") if old else ""))
        say += "".join(" The %s table is not in the database." % e(m) for m in snap.get("missing") or [])
        say += "".join(" It could not count %s." % e(x) for x in snap.get("errors") or [])
    else:
        say = ("The counts are %s yet: %s" % (
            "not built" if snap.get("why") == "missing" else "not readable (data\\desk_counts.json)",
            "they are being counted now (free; a minute or so); the page reads them when that ends." if job else
            "press Refresh counts (free)."))
    return ('<p id="rdcounts" data-job="%s" style="font-family:\'Inter\',system-ui,sans-serif;font-size:12px;margin:6px 0 '
            '12px;color:%s">%s %s</p>%s' % (e(job or ""), "#e6c27a" if old or not snap.get("ok") else "#8a7d66", say, btn,
                                             _RD_COUNTS_JS))


def _rd_lib_counts(db_path, con, title_expr):
    """DESK_READ_2026_12_12: the Library's totals from the snapshot when it is asked for the desk's own database
    (DESK_DB): {"rows": [(code, title, category, passages, English)], "hi": {code: Hindi rows}, "qa": {code: mean QA},
    "snap", "job"}, the texts and their titles from docs (no scan); None for another database (a copy, a test), counted
    there as before."""
    try:
        if pathlib.Path(db_path).resolve() != pathlib.Path(DESK_DB).resolve():
            return None
    except (OSError, ValueError):
        return None
    snap = _rd_counts()
    job = _rd_counts_auto(snap)
    docs = snap.get("docs") or {}
    rows = []
    for code, title, cat in (con.execute(
            "SELECT d.code, %s, COALESCE(d.category,'other') FROM docs d WHERE d.code NOT LIKE '%%-RETIRED' "
            "ORDER BY COALESCE(d.category,'other'), d.code" % title_expr) if snap.get("ok") else []):   # not counted: none
        n = docs.get(code) or {}
        rows.append((code, title, cat, _rd_n(n.get("passages")), _rd_n(n.get("en_all"))))
    return {"rows": rows, "hi": {c: _rd_n(n.get("hi_all")) for c, n in docs.items() if _rd_n(n.get("hi_all"))},
            "qa": {c: round(float(n["qa"]), 2) for c, n in docs.items() if isinstance(n.get("qa"), (int, float))
                   and not isinstance(n.get("qa"), bool)}, "snap": snap, "job": job}


@app.post("/api/read/counts")
def api_read_counts():
    """DESK_READ_2026_12_12: Refresh counts (free): python scripts\\desk_counts.py as a desk job (kind repair, doc
    desk_counts), one at a time (a second press gets the first job). The rules of /api/witness-first/confirm: local only,
    a JSON request from this desk's own page; nothing of the body is read."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "local only"}), 403
    if not request.is_json or not _wf_same_origin():
        return jsonify({"error": "a JSON request from this desk's own page only"}), 403
    return jsonify({"job": _rd_counts_start(), "kind": "repair", "step": "desk_counts"})


_RD_REG = {"key": None, "res": None}
_RD_WAT = {"key": None, "res": None}


def _rd_register(folder) -> dict:
    """DESK_READ_2026_12_12: {doc: its latest record} of data/source_verdicts.jsonl beside the database, released and
    restored too (_source_verdicts keeps only the states that hold a text); read again only when the file changes."""
    f = pathlib.Path(folder) / "source_verdicts.jsonl"
    k = (str(f), _rd_stat(f))
    if _RD_REG["key"] != k:
        last = {}
        for r in _bt_jsonl(f)[0]:
            if r.get("doc"):
                last[str(r["doc"])] = r
        _RD_REG.update(key=k, res=last)
    return _RD_REG["res"]


def _rd_wit_at() -> dict:
    """DESK_READ_2026_12_12: {witness: this machine's seconds of its newest line in data/witnesses.jsonl} (an ingest, a
    mend); read again only when the file changes."""
    k = (str(WITNESSES_LOG), _rd_stat(WITNESSES_LOG))
    if _RD_WAT["key"] != k:
        out = {}
        for r in _bt_jsonl(WITNESSES_LOG)[0]:
            w, t = str(r.get("witness") or ""), _rd_epoch(r.get("at"), False)
            if w and t is not None and t > out.get(w, 0.0):
                out[w] = t
        _RD_WAT.update(key=k, res=out)
    return _RD_WAT["res"]


def _rd_changed_s(code: str, reg: dict, wat: dict, pages: dict):
    """DESK_READ_2026_12_12: this machine's seconds of the newest change of a text the desk knows of: its register's
    latest record, its newest page file, its witness's newest line; None when none is known."""
    ts = [t for t in (_rd_epoch((reg.get(code) or {}).get("at"), False), (pages or {}).get(code), wat.get(code))
          if t is not None]
    return max(ts) if ts else None


def _rd_state_of(code: str, witness: bool, rec: dict) -> str:
    st = (rec or {}).get("status")
    if st in ("witness", "in_repair", "withdrawn"):
        return st
    if st == "set_aside":
        return "held"
    if witness and st != "released":   # a witness travels once the register says released (corpus_sync.witness_plan)
        return "witness"
    return "released"


def _rd_state(fresh: bool = False) -> dict:
    """DESK_READ_2026_12_12: {"rows", "at", "secs", "notes", "site_at", "error", "counts", "job"}: every text of the
    database (its docs table, read now) with its counts (the snapshot) and its ways to read it. Kept READ_TTL_S seconds,
    or until the snapshot changes; never raises, never counts."""
    now_, snap = time.time(), _rd_counts()
    key = (str(DESK_DB), snap.get("_key"))
    job = _rd_counts_auto(snap)
    if not fresh and _RD_CACHE["res"] is not None and _RD_CACHE["key"] == key and now_ - _RD_CACHE["at"] < READ_TTL_S:
        return dict(_RD_CACHE["res"], job=job, counts=snap)
    res = {"rows": [], "at": time.strftime("%Y-%m-%d %H:%M:%S"), "secs": 0.0, "notes": [], "site_at": "", "error": None,
           "counts": snap, "job": job}
    try:
        dbp = pathlib.Path(DESK_DB)
        docs = []
        if not dbp.exists():
            res["notes"].append("the database is not here (%s)" % dbp)
        else:
            con = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
            try:
                docs = [str(r[0]) for r in con.execute("SELECT code FROM docs ORDER BY code")
                        if r[0] and not str(r[0]).endswith("-RETIRED")]
            except sqlite3.Error as ex:
                res["notes"].append("the docs table cannot be read (%s): no texts" % ex)
            finally:
                con.close()
        counts = snap.get("docs") or {}
        reg, titles, wl = _rd_register(dbp.parent), _desk_titles(), _bt_witnesses()
        wat, pages = _rd_wit_at(), _rd_changed()
        eds, ed_note = _rd_editions()
        if ed_note:
            res["notes"].append(ed_note)
        made = _rd_made(docs)
        site = _rd_site(dbp) if docs else {"codes": set(), "at": "", "note": ""}
        if site["note"]:
            res["notes"].append(site["note"])
        res["site_at"] = site["at"]
        have = set(docs)
        w_of = {w: i["scan"] for w, i in wl.items()}
        for c in docs:
            if "__w_" in c and c not in w_of:
                w_of[c] = c.rsplit("__w_", 1)[0]
        pairs = {}
        for w, s_ in w_of.items():
            pairs.setdefault(s_, []).append(w)
        for c in docs:
            wit = c in w_of
            site_ = ((wl.get(c) or {}).get("site") or (c.rsplit("__w_", 1)[1] if "__w_" in c else "")) if wit else ""
            base = w_of[c] if wit else c
            title = titles.get(c)
            if not title:
                title = ((titles.get(base) or base) + (" (the GRETIL e-text)" if site_.startswith("gretil") else
                                                       " (the e-text)")) if wit else c
            n = counts.get(c)
            cv = (n or {}).get("sc") if isinstance((n or {}).get("sc"), dict) else {}
            rec = reg.get(c) or {}
            res["rows"].append({
                "doc": c, "title": str(title), "kind": "witness" if wit else "scan", "site_label": (
                    "GRETIL e-text" if site_.startswith("gretil") else "e-text") if wit else "",
                "pair": [w_of[c]] if wit else [w for w in pairs.get(c, []) if w != c],
                "have": {p: p in have for p in ([w_of[c]] if wit else pairs.get(c, []))},
                "counted": n is not None, "mula": _rd_n((n or {}).get("mula")), "en": _rd_n((n or {}).get("en")),
                "hi": _rd_n((n or {}).get("hi")), "sc": _rd_n(cv.get("verses")), "sc_passed": _rd_n(cv.get("passed")),
                "sc_flagged": _rd_n(cv.get("flagged")),
                "state": _rd_state_of(c, wit, rec), "state_at": str(rec.get("at") or "")[:10],
                "state_why": str(rec.get("reason") or "")[:300],
                "editions": eds.get(c) or [], "made": c in made, "on_site": c in site["codes"],
                "site_say": _rd_site_say(c, site, _rd_changed_s(c, reg, wat, pages)) if c in site["codes"] else None,
                "sort": (str(titles.get(base) or base).casefold(), base, 1 if wit else 0, c)})
        res["rows"].sort(key=lambda r: r["sort"])
    except Exception as ex:   # the page is never stopped by what it reads
        res["error"] = "%s: %s" % (type(ex).__name__, str(ex)[:300])
    res["secs"] = round(time.time() - now_, 2)
    _RD_CACHE.update(at=now_, key=key, res=res)
    return res


def _rd_links_html(r: dict, e) -> str:
    """DESK_READ_2026_12_12: a row's ways to read its text."""
    q = e(_rd_q(r["doc"]))
    h = ['<a class="rdgo" href="/reader/%s" target="_blank" title="The Sanskrit, its IAST, the working English and the '
         'Hindi, verse by verse (and the scholarly English of a verse, where it has one)">Read</a>' % q]
    if r["sc"]:
        h.append('<a class="rdgo" href="/scholar/%s" target="_blank" title="The scholarly English beside the Sanskrit, '
                 'verse by verse, with its notes and doubts">Scholarly English</a> <a href="/scholar/%s/prose" '
                 'target="_blank" class="small">as prose</a>' % (q, q))
    if r["made"]:
        h.append('<a class="rdgo" href="/desk/%s/edition" target="_blank" title="The newest scholarly edition made on '
                 'its desk page (exports)">Edition</a>' % q)
    elif r["sc"]:
        h.append('<a class="small" href="/desk/%s" target="_blank" title="No edition made yet: its desk page makes it '
                 '(free)">Edition: make it</a>' % q)
    if r["on_site"]:
        lbl, tip = r.get("site_say") or ("On the site", "")
        h.append('<a class="rdgo" href="%s/corpus/%s" target="_blank" rel="noopener" title="%s">%s</a>' % (
            READ_SITE, q, e(tip), e(lbl)))
    h.append('<a class="small" href="/desk/%s" target="_blank">its desk page</a>' % q)
    return " ".join(h)


def _rd_row(r: dict, e) -> str:
    q = e(_rd_q(r["doc"]))
    pct = (100.0 * r["en"] / r["mula"]) if r["mula"] else 0.0
    if r["kind"] == "witness":
        kind = '%s witness of %s' % (e(r["site_label"]), ", ".join(
            ('<a href="/reader/%s" target="_blank">%s</a>' % (e(_rd_q(p)), e(p))) if r["have"].get(p) else
            ('%s <span class="small">(not in the database)</span>' % e(p)) for p in r["pair"]) or "-")
    else:
        kind = "scan" + (('<br><span class="small">its e-text: %s</span>' % ", ".join(
            '<a href="/reader/%s" target="_blank">%s</a>' % (e(_rd_q(p)), e(p)) for p in r["pair"]))
            if r["pair"] else "")
    eds = []
    for x in r["editions"]:
        more = ", ".join(v for v in (("pages " + x["pages"]) if x["pages"] else "",
                                      ("%d verses" % x["verses"]) if x["verses"] else "") if v)
        if x["published"]:
            eds.append('<a href="%s" target="_blank" rel="noopener">%s</a>%s%s' % (
                e(x["url"]), e(x["title"]), (' <span class="small">%s</span>' % e(more)) if more else "",
                (' <a class="small" href="%s" target="_blank" rel="noopener">as prose</a>' % e(x["prose"]))
                if x["prose"] else ""))
        else:
            eds.append('%s <span class="small">enabled in configs\\editions.json, not yet on the site (python '
                       'scripts\\publish_editions.py)</span>' % e(x["title"]))
    st = r["state"]
    stt = e(("%s%s" % (r["state_why"], (" (%s)" % r["state_at"]) if r["state_at"] else "")).strip() or _RD_STATES[st])
    hay = " ".join([r["title"], r["doc"]] + list(r["pair"]) + [x["title"] for x in r["editions"]]).lower()
    nc = "-" if r["counted"] else '<span class="small">not counted yet</span>'
    return ('<tr class="rdrow" id="rd-%s" data-kind="%s" data-en="%s" data-rel="%s" data-q="%s"><td><b>%s</b>%s</td>'
            '<td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
            '<td><span class="chip rd-%s" title="%s">%s</span></td><td>%s</td><td class="rdlinks">%s</td></tr>' % (
                e(r["doc"]), e(r["kind"]), "1" if r["en"] else "0", "1" if st == "released" else "0", e(hay),
                e(r["title"]), ('<br><span class="small">%s</span>' % e(r["doc"])) if r["title"] != r["doc"] else "",
                kind, ("{:,}".format(r["mula"])) if r["mula"] else nc,
                ("{:,} <span class=\"small\">{:.0f}%</span>".format(r["en"], pct)) if r["mula"] else nc,
                ("{:,}".format(r["hi"])) if r["hi"] else nc,
                ("{:,} <span class=\"small\">({:,} passed, {:,} flagged)</span>".format(
                    r["sc"], r["sc_passed"], r["sc_flagged"])) if r["sc"] else nc,
                e(st), stt, e(_RD_STATES[st]), "<br>".join(eds) or '<span class="small">-</span>',
                _rd_links_html(r, e)))


_RD_CSS = ("<style>/* DESK_READ_2026_12_12 */.num{text-align:right;white-space:nowrap}.rdlinks a{margin-right:6px}"
           ".rdgo{display:inline-block;padding:1px 7px;border:1px solid var(--border);border-radius:5px;"
           "margin:1px 4px 2px 0}"
           ".rdgo:hover{border-color:var(--gold)}.rd-released{background:rgba(120,200,160,.15);color:var(--green)}"
           ".rd-witness{background:rgba(120,160,200,.15);color:#a9c7e8}.rd-in_repair{background:rgba(230,194,122,.15);"
           "color:var(--amber)}.rd-withdrawn,.rd-held{background:rgba(220,90,90,.15);color:var(--red)}"
           ".rdbar{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:10px 0;font-size:12.5px}"
           ".rdbar select,.rdbar input[type=search]{background:var(--card2);color:var(--cream);border:1px solid "
           "var(--border);border-radius:6px;padding:5px 7px;font:inherit;font-size:12.5px}"
           ".rdbar input[type=search]{width:260px}.rdchips span{margin-right:14px}</style>")
_RD_JS = """<script>/* DESK_READ_2026_12_12: the filters, in the page; nothing is fetched */
function rdFilter(){
  var k = document.getElementById('rdkind').value, en = document.getElementById('rden').checked;
  var rel = document.getElementById('rdrel').checked;
  var q = (document.getElementById('rdq').value || '').toLowerCase().trim();
  var rows = document.querySelectorAll('tr.rdrow'), n = 0;
  for (var i = 0; i < rows.length; i++){
    var r = rows[i], ok = (!k || r.getAttribute('data-kind') === k) && (!en || r.getAttribute('data-en') === '1')
      && (!rel || r.getAttribute('data-rel') === '1') && (!q || (r.getAttribute('data-q') || '').indexOf(q) >= 0);
    r.style.display = ok ? '' : 'none';
    if (ok) n++;
  }
  document.getElementById('rdn').textContent = n + ' of ' + rows.length + ' shown';
}
</script>"""


def _rd_body(s: dict, e) -> str:
    rows = s.get("rows") or []
    h = [_RD_CSS, '<p class="intro">Every text of the database and the ways to read it. <b>Read</b>: the reader, the '
         'Sanskrit beside its IAST, the working English (one pass, the draft every text gets) and the Hindi, verse by '
         'verse. <b>Scholarly English</b>: the English made for study, with its notes and doubts, verse by verse or as '
         'prose. <b>Edition</b>: the newest scholarly edition made on the text\'s desk page (a file in exports). '
         '<b>Published</b>: the edition on Srangam, open to everyone (<a href="%s/editions" target="_blank" '
         'rel="noopener">its editions</a>). <b>On the site</b>: the text\'s page in the working corpus on Srangam, for '
         'signed-in readers. Read only.</p>' % READ_SITE]
    h.append(_rd_counts_html(s.get("counts") or {}, s.get("job") or "", e))
    h.append('<p class="small">The texts, the register, the witnesses and the editions as of %s (read in %.2f s; again '
             'every %d s, or <a href="/read?fresh=1">now</a>). On the site: by the mirror\'s rule and its last run%s.</p>'
             % (e(s.get("at") or "?"), float(s.get("secs") or 0), int(READ_TTL_S),
                (" (%s)" % e(str(s["site_at"]).replace("T", " ")[:20])) if s.get("site_at") else ""))
    if s.get("error"):
        h.append('<p class="warn">The page could not read everything: %s</p>' % e(s["error"]))
    for n in s.get("notes") or []:
        h.append('<p class="warn">%s</p>' % e(n))
    pub = sum(1 for r in rows for x in r["editions"] if x["published"])
    h.append('<div class="rdchips small"><span><b>%d</b> texts</span><span><b>%d</b> with English</span><span><b>%d'
             '</b> with scholarly English</span><span><b>%d</b> editions made</span><span><b>%d</b> published</span>'
             '<span><b>%d</b> on the site</span><span><b>%d</b> e-text witnesses</span></div>' % (
                 len(rows), sum(1 for r in rows if r["en"]), sum(1 for r in rows if r["sc"]),
                 sum(1 for r in rows if r["made"]), pub, sum(1 for r in rows if r["on_site"]),
                 sum(1 for r in rows if r["kind"] == "witness")))
    h.append('<div class="rdbar"><label>Kind <select id="rdkind" onchange="rdFilter()"><option value="">all</option>'
             '<option value="scan">scans</option><option value="witness">e-text witnesses</option></select></label>'
             '<label><input type="checkbox" id="rden" onchange="rdFilter()"> with English</label><label><input '
             'type="checkbox" id="rdrel" onchange="rdFilter()"> released</label><input type="search" id="rdq" '
             'placeholder="find a title or a code" oninput="rdFilter()" aria-label="find a title or a code"><span '
             'class="small" id="rdn">%d of %d shown</span></div>' % (len(rows), len(rows)))
    body = "".join(_rd_row(r, e) for r in rows)
    h.append('<div class="scroll"><table><thead><tr><th>Text</th><th>Kind</th><th class="num">Verses</th>'
             '<th class="num">English</th><th class="num">Hindi</th><th class="num">Scholarly English</th>'
             '<th>The register</th><th>Published edition</th><th>Read it</th></tr></thead><tbody>%s</tbody></table></div>' % (
                 body or '<tr><td colspan="9" class="small">No text in the database.</td></tr>'))
    return "".join(h)


@app.get("/read")
def read_page():
    """DESK_READ_2026_12_12: every text and the ways to read it (the reader, the scholarly English, the edition made,
    the published edition, the site). Read only; never fails whole (?fresh=1 reads again now)."""
    import html as _h
    e = lambda s_: _h.escape(str(s_), quote=True)
    try:
        body = _rd_body(_rd_state(fresh=request.args.get("fresh") == "1"), e)
    except Exception as ex:
        body = '<p class="warn">This page could not be drawn: %s</p>' % e("%s: %s" % (type(ex).__name__, str(ex)[:300]))
    return Response(_desk_head("Read the texts") + body + "</main>" + _RD_JS + "</body></html>", mimetype="text/html")


def _rd_status(rows: list, dbp) -> list:
    """DESK_READ_2026_12_12: each row of /api/status with "read" where there is more to read than the reader:
    {"edition": true (made), "published": [{"title", "url"}], "site": its page in the site's working corpus}; the rows
    as they were on any error. Nothing is written."""
    try:
        codes = [r.get("doc") for r in rows if isinstance(r, dict) and r.get("doc")]
        if not codes:
            return rows
        made, (eds, _n), site = _rd_made(codes), _rd_editions(), _rd_site(dbp)
        reg, wat = _rd_register(pathlib.Path(dbp).parent), _rd_wit_at()
        out = []
        for r in rows:
            c = r.get("doc") if isinstance(r, dict) else None
            x = {}
            if c in made:
                x["edition"] = True
            pub = [{"title": y["title"], "url": y["url"]} for y in eds.get(c) or [] if y["published"]]
            if pub:
                x["published"] = pub
            if c in site["codes"]:
                x["site"] = "%s/corpus/%s" % (READ_SITE, _rd_q(c))
                act = r.get("last_activity") if isinstance(r.get("last_activity"), (int, float)) else None
                lbl, tip = _rd_site_say(c, site, _rd_changed_s(c, reg, wat, {c: act} if act else {}))
                if lbl != "On the site":
                    x["site_next"] = True
                x["site_title"] = tip
            if x:
                r = dict(r)
                r["read"] = x
            out.append(r)
        return out
    except Exception:
        return rows


def _rd_pair_links(e, *pairs) -> str:
    """DESK_READ_2026_12_12: links to read a scan and its witness, on /witness-first and /batches; a text not in the
    database (_rd_known) is named, "(not in the database)", as /read does."""
    known = _rd_known()
    h = []
    for lbl, c in pairs:
        if not c:
            continue
        if known is None or c in known:
            h.append('<a href="/reader/%s" target="_blank">%s</a>' % (e(_rd_q(c)), e(lbl)))
        else:
            h.append('%s: %s <span class="muted">(not in the database)</span>' % (e(lbl), e(c)))
    return ('<div class="rdpair" style="margin-top:3px;font-size:11px">%s</div>' % " &middot; ".join(h)) if h else ""


# Write the static HTML to disk only if it doesn't already exist
# (dashboard_static.html is maintained separately; don't overwrite it on startup)
_static_html = SCRIPTS / "dashboard_static.html"
if not _static_html.exists():
    _static_html.write_text(_DASHBOARD_HTML, encoding="utf-8")


# ──────────────────────────────────────────────────────────────────────────────
# CLI entry point
# ──────────────────────────────────────────────────────────────────────────────

# IMAGES_UI_2026_10_03: the Images tab (/images) - see scripts/images_web.py.
# Guarded: if the module is missing or broken the dashboard still starts.
try:
    import images_web as _images_web
    _images_web.register(app, launch=launch, root=ROOT, py=py, script=script)
except Exception as _images_err:
    print(f"[images] Images tab not loaded: {type(_images_err).__name__}: {_images_err}")

# SHELF_2026_10_04: the Shelf (/shelf) - see scripts/library_web.py. Guarded like the Images tab.
try:
    import library_web as _library_web
    _library_web.register(app, root=ROOT, bs_pdf=_bs_pdf_path, bs_modes=BOOKSMITH_MODES)
except Exception as _shelf_err:
    print(f"[shelf] Shelf not loaded: {type(_shelf_err).__name__}: {_shelf_err}")

# STORIES_UI_2026_10_05: the Stories page (/stories) - see scripts/stories_web.py. Guarded like the Shelf.
try:
    import stories_web as _stories_web
    _stories_web.register(app, launch=launch, root=ROOT, py=py, script=script)
except Exception as _stories_err:
    print(f"[stories] Stories page not loaded: {type(_stories_err).__name__}: {_stories_err}")

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox",   default="inbox")
    ap.add_argument("--raw",     default="data/raw")
    ap.add_argument("--db",      default="data/context.db")
    ap.add_argument("--exports", default="exports")
    ap.add_argument("--host",    default="127.0.0.1")
    ap.add_argument("--port",    type=int, default=5057)
    args = ap.parse_args()

    # Ensure required dirs exist
    for d in [args.inbox, args.raw, args.exports]:
        pathlib.Path(d).mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.db).parent.mkdir(parents=True, exist_ok=True)

    print(f"\n{'─'*60}")
    print(f"  Sanskrit Automaton v2 — Dashboard")
    print(f"  URL:     http://{args.host}:{args.port}/")
    print(f"  Inbox:   {pathlib.Path(args.inbox).resolve()}")
    print(f"  DB:      {pathlib.Path(args.db).resolve()}")
    print(f"  Corpus:  {CORPUS_ROOT}")
    print(f"  Engine:  {os.environ.get('MT_ENGINE','gemini:gemini-2.5-flash')}")
    print(f"{'─'*60}\n")

    # Keep the machine awake while translation/OCR jobs run (overnight throughput).
    threading.Thread(target=_keep_awake_loop, daemon=True).start()

    # SINGLE_INSTANCE_2026_09_27. JOBS live in this process's memory, so a second
    # dashboard beside a running one splits the queue and the translate lock in
    # two (2026-09-27: pid 21432 started at 15:05 beside pid 41088). Refuse.
    import socket as _si_socket
    _si_host = "127.0.0.1" if args.host in ("", "0.0.0.0", "::") else args.host
    try:
        with _si_socket.create_connection((_si_host, args.port), timeout=1.5):
            print(f"[REFUSED] something already answers on {_si_host}:{args.port} - "
                  "not starting a second dashboard (RUNBOOK 3h). Use "
                  "scripts\\restart_dashboard.ps1 to replace it.")
            sys.exit(3)
    except OSError:
        pass
    # DASH_HIDDEN_2026_10_08. scripts\restart_dashboard.ps1 now runs this server with no window
    # and its output in a log file. The page polls several times a second, so the launcher asks
    # (SA_QUIET_REQUESTS=1) for the per-request lines to be left out. Errors still reach the log.
    if os.environ.get("SA_QUIET_REQUESTS") == "1":
        import logging as _dh_logging
        _dh_logging.getLogger("werkzeug").setLevel(_dh_logging.WARNING)
        print("[log] request lines left out (SA_QUIET_REQUESTS=1); errors are still written")
    app.run(host=args.host, port=args.port, debug=False)
