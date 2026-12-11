#!/usr/bin/env python3
# -*- coding: ascii -*-
"""

patch_vamsa_findings_pin_2026_12_11.py  (2026-12-11)  VAMSA_FINDINGS_PIN_2026_12_11  (and VAMSA_FINDINGS_V3_2026_12_11)

Asked on 20 Nov: "fix the alignment errors" and the checker's rules. Before the aligner changes, each reading of our
findings keeps the generations it was read against, so a finding is never shown against generations that moved:

  scripts/vamsa_findings.py   a reading keeps "gens" (each generation's name, its standing and its texts' verses) and
                              "aligned_at"; --pin, once, keeps them for the readings of 19 Nov, only when today's
                              alignment is theirs (the pack's digest, or the alignment made before the reading); free,
                              nothing sent. A failed call never overwrites a reading that has findings.
                              v3 of the prompt: no pack, ids, alignment or generation numbers in a finding's words; the
                              checker counts a cited generation's texts as cited, and shows the desk's own words and a
                              generation's number as a warning; a reading of v2 stays read (only --again reads it again)
  scripts/index_sync.py       a finding is held back from the site when a generation it cites changed its name or its
                              standing (agree, most, differ, one) or lost a text's verse, or when a verse it cites now
                              shows in another generation; the plan prints each and the dynasties to read again. A
                              reading without its generations, older than the alignment, is held back whole. Nothing
                              held: the rows and their hashes as before
  tests/test_vamsa_findings_2026_11_19.py   the prompt's version may be v2 or v3

Reviewed by an independent reader on 11 Dec; its fixes are in (the standing, a verse's first generation, a file written
by hand, a failed call, a generation's number in the words).

Anchored edits, all or nothing; a file that already carries the marker is skipped; .bak_findingspin_<date> copies.

  python scripts\\patch_vamsa_findings_pin_2026_12_11.py --check
  python scripts\\patch_vamsa_findings_pin_2026_12_11.py
  python scripts\\vamsa_findings.py --pin
"""
from __future__ import annotations
import argparse, datetime, os, py_compile, shutil, sys, tempfile
from pathlib import Path

MARK = 'VAMSA_FINDINGS_PIN_2026_12_11'
TAG = 'findingspin'
FILES = ['scripts/vamsa_findings.py', 'scripts/index_sync.py', 'tests/test_vamsa_findings_2026_11_19.py']
NEEDS = {'scripts/vamsa_findings.py': 'VAMSA_FINDINGS_V2_2026_11_19', 'scripts/index_sync.py': 'VAMSA_FINDINGS_SITE_2026_11_19', 'tests/test_vamsa_findings_2026_11_19.py': 'VAMSA_FINDINGS_2026_11_19'}
REQUIRES = {}   # another file that must carry a marker first
E = []


def edit(f, n, old, new):
    E.append((f, n, old, new))


edit('scripts/vamsa_findings.py', 1, '\nMARK = "VAMSA_FINDINGS_2026_11_19"\nPROMPT_VERSION = "vamsa-findings-v2"   # VAMSA_FINDINGS_V2_2026_11_19: the texts\' titles, their second names, three rules\nROOT = Path(__file__).resolve().parents[1]\nsys.path.insert(0, str(ROOT / "scripts"))',
     '\nMARK = "VAMSA_FINDINGS_2026_11_19"\nPIN = "VAMSA_FINDINGS_PIN_2026_12_11"   # a reading keeps the generations it was read against (index_sync holds the rest)\nPROMPT_VERSION = "vamsa-findings-v3"   # v2 (VAMSA_FINDINGS_V2_2026_11_19): the texts\' titles, their second names, three\n# rules. VAMSA_FINDINGS_V3_2026_12_11: v3 adds one rule (write for a reader: no pack, ids or alignment in the words). A reading\n# of v2 stays read: it is read again only when asked (--again), never by a plain --yes\nDONE_VERSIONS = ("vamsa-findings-v2", PROMPT_VERSION)\n# VAMSA_FINDINGS_V3_2026_12_11: the desk\'s own words, which a reader of the site does not know; shown as a warning\nDESK_WORDS = ((r"\\bpacks?\\b", "the pack"), (r"\\bslots?\\b", "a slot"), (r"\\b(?:the )?desk\\b", "the desk"),\n              (r"\\balign(?:ment|ed|s)?\\b", "the alignment"), (r"\\bby machine\\b|\\bmachine[- ]tied\\b", "a tie by machine"),\n              (r"\\b(?:g|v|pi|r|l|a):[0-9a-z]", "an id in the words"),\n              (r"\\bgenerations? (?:no\\.? )?\\d", "a generation\'s number (the numbers change when the texts are aligned "\n                                                 "again; name the king)"))\nROOT = Path(__file__).resolve().parents[1]\nsys.path.insert(0, str(ROOT / "scripts"))')

edit('scripts/vamsa_findings.py', 2, 'of each scholar\'s claims, not all: never say that a scholar "only" or "never" says something. Where a text says that a\nking is also called by another name (a:WORK:REF), the two names are one person: that is not a difference between texts.\n\nReply with JSON only, no prose before or after:',
     'of each scholar\'s claims, not all: never say that a scholar "only" or "never" says something. Where a text says that a\nking is also called by another name (a:WORK:REF), the two names are one person: that is not a difference between texts.\nWrite for a reader who has never seen this pack: do not speak of the pack, its ids, its alignment or the desk, and do\nnot number the generations in your words; name the kings, and let the citations carry the ids.\n\nReply with JSON only, no prose before or after:')

edit('scripts/vamsa_findings.py', 3, '\n# --------------------------------------------------------------------------------------------- the pack\ndef entity_of_person(person: str, entity_of: dict):\n    src, _c, e = (person or "").partition(":")',
     '\n# --------------------------------------------------------------------------------------------- the pack\ndef gens_of(v: dict) -> list:\n    """VAMSA_FINDINGS_PIN_2026_12_11: the generations a reading is read against, [{"gen", "name", "status", "refs":\n    {work: verse}}], kept with it. When the alignment changes (vamsa_align.py), index_sync.py holds back a finding whose\n    generation (g:N) or verse (v:) stands elsewhere now, until the dynasty is read again; the rest go as before."""\n    return [{"gen": g.get("gen"), "name": g.get("name") or "", "status": g.get("status") or "",\n             "refs": {w: c.get("ref") for w, c in sorted((g.get("cells") or {}).items()) if c.get("ref")}}\n            for g in v.get("rows") or []]\n\n\ndef entity_of_person(person: str, entity_of: dict):\n    src, _c, e = (person or "").partition(":")')

edit('scripts/vamsa_findings.py', 4, '        ", ".join(v.get("works") or []))\n    c = v.get("counts") or {}\n    lines += [head, "The texts on its generations (the desk\'s alignment): %d agree, %d mostly agree, %d differ, %d told by "\n              "one text only." % tuple(int(c.get(k) or 0) for k in ("agree", "most", "differ", "one")), "",\n              "GENERATIONS"]',
     '        ", ".join(v.get("works") or []))\n    c = v.get("counts") or {}\n    lines += [head, "The texts on its generations: %d agree, %d mostly agree, %d differ, %d told by "\n              "one text only." % tuple(int(c.get(k) or 0) for k in ("agree", "most", "differ", "one")), "",\n              "GENERATIONS"]')

edit('scripts/vamsa_findings.py', 5, '    for gen in v.get("rows") or []:\n        gid = "g:%s" % gen.get("gen")\n        ids[gid] = {"kind": "text"}\n        pi = gen.get("pui") or {}\n        pi_txt = ""',
     '    for gen in v.get("rows") or []:\n        gid = "g:%s" % gen.get("gen")\n        ids[gid] = {"kind": "text", "works": sorted(w for w, c in (gen.get("cells") or {}).items()\n                                                    if c.get("ref"))}   # VAMSA_FINDINGS_V3_2026_12_11\n        pi = gen.get("pui") or {}\n        pi_txt = ""')

edit('scripts/vamsa_findings.py', 6, '    return {"key": v["key"], "text": text, "ids": ids,\n            "counts": {"generations": len(v.get("rows") or []), "raychaudhuri": len(rk), "law": len(lk),\n                       "chars": len(text)}}\n\n',
     '    return {"key": v["key"], "text": text, "ids": ids,\n            "counts": {"generations": len(v.get("rows") or []), "raychaudhuri": len(rk), "law": len(lk),\n                       "chars": len(text)},\n            "gens": gens_of(v), "aligned_at": v.get("aligned_at") or ""}   # VAMSA_FINDINGS_PIN_2026_12_11\n\n')

edit('scripts/vamsa_findings.py', 7, '\n\ndef warnings(f: dict) -> list:\n    """VAMSA_FINDINGS_V2_2026_11_19: what a person should look at before approving: a text the finding names whose\n    verses it does not cite. Shown, never a refusal (a god Agni or Brahma is not the Purana of that name)."""\n    if not isinstance(f.get("text"), str):\n        return []',
     '\n\ndef warnings(f: dict, ids=None) -> list:\n    """VAMSA_FINDINGS_V2_2026_11_19: what a person should look at before approving: a text the finding names whose\n    verses it does not cite. Shown, never a refusal (a god Agni or Brahma is not the Purana of that name).\n    VAMSA_FINDINGS_V3_2026_12_11: a generation cited (g:N) cites the verses of every text that has it (the pack\'s\n    ids say which: "works"); and the desk\'s own words (the pack, the alignment, an id) are shown too."""\n    if not isinstance(f.get("text"), str):\n        return []')

edit('scripts/vamsa_findings.py', 8, '    cited = {c.split(":")[1] for c in (f.get("cites") or []) if isinstance(c, str) and c.startswith(("v:", "a:"))\n             and c.count(":") >= 2}\n    return ["names the %s but cites none of its verses" % name for name, rx, works_ in TEXT_NAMES\n            if re.search(rx, t) and not cited & set(works_)]\n\n',
     '    cited = {c.split(":")[1] for c in (f.get("cites") or []) if isinstance(c, str) and c.startswith(("v:", "a:"))\n             and c.count(":") >= 2}\n    for c in f.get("cites") or []:\n        if isinstance(c, str) and c.startswith("g:"):\n            cited |= set(((ids or {}).get(c) or {}).get("works") or ())\n    out = ["names the %s but cites none of its verses" % name for name, rx, works_ in TEXT_NAMES\n           if re.search(rx, t) and not cited & set(works_)]\n    low = f["text"].lower()\n    said = [what for rx, what in DESK_WORDS if re.search(rx, low)]\n    if said:\n        out.append("speaks of the desk (%s): a reader has not seen it" % ", ".join(said))\n    return out\n\n')

edit('scripts/vamsa_findings.py', 9, '        p = problems(f, ids, law_grams)\n        x = {"n": n, "kind": f.get("kind"), "text": (f.get("text") or "").strip(), "cites": f.get("cites") or [],\n             "problems": p, "warnings": warnings(f), "status": "refused" if p else "proposed"}\n        b = kept.get(x["text"])\n        if b and not p:',
     '        p = problems(f, ids, law_grams)\n        x = {"n": n, "kind": f.get("kind"), "text": (f.get("text") or "").strip(), "cites": f.get("cites") or [],\n             "problems": p, "warnings": warnings(f, ids), "status": "refused" if p else "proposed"}\n        b = kept.get(x["text"])\n        if b and not p:')

edit('scripts/vamsa_findings.py', 10, 'def done(out_dir, key: str) -> bool:\n    d = stored(out_dir, key)\n    return d.get("prompt_version") == PROMPT_VERSION and not d.get("error")\n\n',
     'def done(out_dir, key: str) -> bool:\n    d = stored(out_dir, key)\n    return d.get("prompt_version") in DONE_VERSIONS and not d.get("error")   # VAMSA_FINDINGS_V3_2026_12_11\n\n')

edit('scripts/vamsa_findings.py', 11, '                   "effort": a.effort, "pack": dict(p["counts"], digest=hashlib.md5(p["text"].encode("utf-8")).hexdigest()),\n                   "ids": {k: v for k, v in p["ids"].items()},\n                   "at": datetime.datetime.now().isoformat(timespec="seconds")}\n            t0 = time.time()\n            try:',
     '                   "effort": a.effort, "pack": dict(p["counts"], digest=hashlib.md5(p["text"].encode("utf-8")).hexdigest()),\n                   "ids": {k: v for k, v in p["ids"].items()},\n                   "at": datetime.datetime.now().isoformat(timespec="seconds"),\n                   "gens": p.get("gens") or [], "aligned_at": p.get("aligned_at") or ""}   # VAMSA_FINDINGS_PIN_2026_12_11\n            t0 = time.time()\n            try:')

edit('scripts/vamsa_findings.py', 12, '            except Exception as e:\n                rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:300])\n                store(a.out, p["key"], rec)\n                print("  [%d/%d] %s: the API did not answer (%s)" % (i, len(todo), p["key"], rec["error"][:120]))\n                break',
     '            except Exception as e:\n                rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:300])\n                if not before:   # VAMSA_FINDINGS_PIN_2026_12_11: a failed call never overwrites a reading with findings\n                    store(a.out, p["key"], rec)\n                print("  [%d/%d] %s: the API did not answer (%s)" % (i, len(todo), p["key"], rec["error"][:120]))\n                break')

edit('scripts/vamsa_findings.py', 13, '        if own is not None:\n            own.close()\n\n',
     '        if own is not None:\n            own.close()\n\n\ndef do_pin(a, packs: list) -> int:\n    """VAMSA_FINDINGS_PIN_2026_12_11: once, for the readings made before a reading kept its generations (19 Nov): the\n    generations of today\'s alignment, only when it is the one they were read against: the pack is the one sent (its\n    digest), or the alignment was made before the reading. Run it before vamsa_align.py writes a new alignment. Free:\n    nothing is sent, and only the readings\' files change (a field "gens")."""\n    pinned, kept, refused = [], 0, []\n    now = datetime.datetime.now().isoformat(timespec="seconds")\n    for p in packs:\n        d = stored(a.out, p["key"])\n        if not d or d.get("error") or not d.get("findings"):\n            continue\n        if d.get("gens"):\n            kept += 1\n            continue\n        same = (d.get("pack") or {}).get("digest") == hashlib.md5(p["text"].encode("utf-8")).hexdigest()\n        older = bool(p.get("aligned_at") and d.get("at") and p["aligned_at"] < d["at"])\n        if not (same or older):\n            refused.append(p["key"])\n            print("  %-8s not pinned: read %s, the alignment is of %s and the pack differs from the one read"\n                  % (p["key"], d.get("at") or "?", p.get("aligned_at") or "?"))\n            continue\n        d["gens"], d["aligned_at"] = p.get("gens") or [], p.get("aligned_at") or ""\n        d["pinned"] = {"at": now, "by": "the pack\'s digest" if same else "the alignment before the reading"}\n        store(a.out, p["key"], d)\n        pinned.append(p["key"])\n        print("  %-8s pinned: %d generations (%s)" % (p["key"], len(d["gens"]), d["pinned"]["by"]))\n    if refused:\n        say("%d reading(s) pinned, %d pinned already, %d not: %s (the alignment changed after the reading: read "\n            "them again)" % (len(pinned), kept, len(refused), ", ".join(refused)),\n            "python scripts\\\\vamsa_findings.py --dynasty %s --again --yes" % ",".join(refused))\n        return 1\n    say("%d reading(s) pinned to the generations they were read against, %d pinned already (free)" % (len(pinned), kept),\n        "python scripts\\\\vamsa_align.py   (then python scripts\\\\index_sync.py --dynasty-works every: the plan)")\n    return 0\n\n')

edit('scripts/vamsa_findings.py', 14, '    ap.add_argument("--report", action="store_true")\n    ap.add_argument("--reparse", action="store_true")\n    ap.add_argument("--approve", default="")\n    ap.add_argument("--drop", default="")',
     '    ap.add_argument("--report", action="store_true")\n    ap.add_argument("--reparse", action="store_true")\n    ap.add_argument("--pin", action="store_true", help="VAMSA_FINDINGS_PIN_2026_12_11: once, before a new alignment: "\n                                                       "keep with each reading the generations it was read against (free)")\n    ap.add_argument("--approve", default="")\n    ap.add_argument("--drop", default="")')

edit('scripts/vamsa_findings.py', 15, '            "python scripts\\\\vamsa_findings.py --dynasty %s --yes" % packs[0]["key"] if packs else "")\n        return 0\n    law_grams = grams(law_pages(a.claims_db, a.immutable))\n    if a.reparse:',
     '            "python scripts\\\\vamsa_findings.py --dynasty %s --yes" % packs[0]["key"] if packs else "")\n        return 0\n    if a.pin:   # VAMSA_FINDINGS_PIN_2026_12_11\n        return do_pin(a, packs)\n    law_grams = grams(law_pages(a.claims_db, a.immutable))\n    if a.reparse:')

edit('scripts/index_sync.py', 1, 'manifest says it takes them ({"features": {"vamsa_findings": true}}: docs\\\\cloud\\\\C31_vamsa_findings_2026-11-19.sql);\nuntil then the rows go without it, their hashes as before.\n"""\nfrom __future__ import annotations',
     'manifest says it takes them ({"features": {"vamsa_findings": true}}: docs\\\\cloud\\\\C31_vamsa_findings_2026-11-19.sql);\nuntil then the rows go without it, their hashes as before.\n\nVAMSA_FINDINGS_PIN_2026_12_11: a finding is shown only against the generations it was read against. A reading keeps\nthem ("gens": vamsa_findings.py, and --pin once for the readings of 19 Nov); when the alignment changes (vamsa_align.py),\na finding whose generation (g:N: its name or its verses) or verse (v:) stands elsewhere now is held back, and the plan\nsays which and why (read that dynasty again); a reading without them, older than the alignment, is held back whole.\n"""\nfrom __future__ import annotations')

edit('scripts/index_sync.py', 2, 'RAY_SHOWN = 3   # VAMSA_WAYIN_2026_11_18: a generation\'s claims of Raychaudhuri carried, at most (the count says how many)\nFINDINGS_FEATURE = "vamsa_findings"   # VAMSA_FINDINGS_SITE_2026_11_19: the manifest\'s word that the site takes them (C31)\nMAX_ROWS, MAX_BYTES, MAX_KEYS = 1000, 3 * 1024 * 1024, 5000\nINDEX_RIGHTS = ("the relations derived from the index, with the entry\'s own words: Cologne Digital Sanskrit "',
     'RAY_SHOWN = 3   # VAMSA_WAYIN_2026_11_18: a generation\'s claims of Raychaudhuri carried, at most (the count says how many)\nFINDINGS_FEATURE = "vamsa_findings"   # VAMSA_FINDINGS_SITE_2026_11_19: the manifest\'s word that the site takes them (C31)\nHELD = []   # VAMSA_FINDINGS_PIN_2026_12_11: the findings held back by the last vamsa_rows: (dynasty, n, why)\nMAX_ROWS, MAX_BYTES, MAX_KEYS = 1000, 3 * 1024 * 1024, 5000\nINDEX_RIGHTS = ("the relations derived from the index, with the entry\'s own words: Cologne Digital Sanskrit "')

edit('scripts/index_sync.py', 3, '    "canonical"). [] when G6c has not been run (no aligned.json)."""\n    import vamsa_align as VA\n    p = Path(vamsa_read_dir) / "aligned.json"\n    if not p.exists():',
     '    "canonical"). [] when G6c has not been run (no aligned.json)."""\n    import vamsa_align as VA\n    del HELD[:]   # VAMSA_FINDINGS_PIN_2026_12_11\n    p = Path(vamsa_read_dir) / "aligned.json"\n    if not p.exists():')

edit('scripts/index_sync.py', 4, '               "counts": dy.get("counts") or {}, "rows": gens, "names": sorted(names),\n               "aligned_at": al.get("at") or ""}\n        found = findings_for(findings_dir, slug, gens, claim_of, vamsa_read_dir)   # VAMSA_FINDINGS_SITE_2026_11_19\n        if found:\n            row["findings"] = found',
     '               "counts": dy.get("counts") or {}, "rows": gens, "names": sorted(names),\n               "aligned_at": al.get("at") or ""}\n        found = findings_for(findings_dir, slug, gens, claim_of, vamsa_read_dir,\n                             al.get("at") or "")   # VAMSA_FINDINGS_SITE_2026_11_19; _PIN_2026_12_11: the alignment\'s time\n        if found:\n            row["findings"] = found')

edit('scripts/index_sync.py', 5, '\n\ndef findings_for(findings_dir: str, slug: str, gens: list, claim_of: dict, vamsa_read_dir: str = "") -> list:\n    """VAMSA_FINDINGS_SITE_2026_11_19: a dynasty\'s findings a person approved (R1: <findings_dir>\\\\<slug>.json) as the\n    site shows them: the finding in our own words, and each citation resolved from what the site carries already:',
     '\n\ndef findings_for(findings_dir: str, slug: str, gens: list, claim_of: dict, vamsa_read_dir: str = "",\n                 aligned_at: str = "") -> list:\n    """VAMSA_FINDINGS_SITE_2026_11_19: a dynasty\'s findings a person approved (R1: <findings_dir>\\\\<slug>.json) as the\n    site shows them: the finding in our own words, and each citation resolved from what the site carries already:')

edit('scripts/index_sync.py', 6, '        if person:\n            pui.setdefault(person.split(":")[-1], x["pui"])\n    out = []\n    for f in d.get("findings") or []:\n        if f.get("status") != "approved" or f.get("problems") or not isinstance(f.get("text"), str):\n            continue\n        cites = []',
     '        if person:\n            pui.setdefault(person.split(":")[-1], x["pui"])\n    # VAMSA_FINDINGS_PIN_2026_12_11: against the generations the reading saw (HELD says what is held back and why)\n    pinned = d.get("gens") if isinstance(d.get("gens"), list) else None\n    stale = ""\n    if pinned is None and aligned_at and d.get("at") and aligned_at > d["at"]:\n        stale = "read %s, before the alignment of %s, its generations not kept" % (d["at"], aligned_at)\n    out = []\n    for f in d.get("findings") or []:\n        if f.get("status") != "approved" or f.get("problems") or not isinstance(f.get("text"), str):\n            continue\n        why = [stale] if stale else moved(f, pinned, gens) if pinned is not None else []\n        if why:\n            HELD.append((slug, f.get("n"), "; ".join(why)))\n            continue\n        cites = []')

edit('scripts/index_sync.py', 7, '                    "model": d.get("model") or "", "prompt": d.get("prompt_version") or "",\n                    "read_at": d.get("at") or "", "approved_at": f.get("reviewed_at") or ""})\n    return out\n',
     '                    "model": d.get("model") or "", "prompt": d.get("prompt_version") or "",\n                    "read_at": d.get("at") or "", "approved_at": f.get("reviewed_at") or ""})\n    return out\n\n\ndef moved(f: dict, pinned: list, gens: list) -> list:\n    """VAMSA_FINDINGS_PIN_2026_12_11: what a finding cites that stands elsewhere now than when it was read: a\n    generation (g:N) whose name or standing (agree, most, differ, one) differs, or a verse it had that is gone or\n    another; a verse (v:) whose first generation (the one the site shows) differs or is gone. A text that joins a\n    generation is not a move unless the name or the standing changes. [] when nothing."""\n    import vamsa_align as VA\n\n    def refs_of(g):\n        r = g.get("refs") if isinstance(g, dict) else None\n        return r if isinstance(r, dict) else {}\n    by_gen = {x.get("gen"): x for x in gens if isinstance(x, dict)}\n    was_g = {g.get("gen"): g for g in pinned if isinstance(g, dict)}\n    was_v, now_v = {}, {}\n    for g in pinned:\n        for w, r in refs_of(g).items():\n            was_v.setdefault((w, r), set()).add(g.get("gen"))\n    for x in by_gen.values():\n        for w, c in (x.get("cells") or {}).items():\n            if isinstance(c, dict) and c.get("ref"):\n                now_v.setdefault((w, c["ref"]), set()).add(x.get("gen"))\n    out = []\n    for cid in f.get("cites") or []:\n        if not isinstance(cid, str):\n            continue\n        kind, _c, rest = cid.partition(":")\n        if kind == "g" and rest.lstrip("-").isdigit():\n            w, x = was_g.get(int(rest)), by_gen.get(int(rest))\n            if not w or not x:\n                out.append("%s: %s" % (cid, "not in the alignment now" if w else "not in the reading\'s generations"))\n                continue\n            now = {wk: c.get("ref") for wk, c in sorted((x.get("cells") or {}).items()) if isinstance(c, dict)\n                   and c.get("ref")}\n            if VA.nkey(w.get("name")) != VA.nkey(x.get("name")):\n                out.append("%s was %s, now %s" % (cid, w.get("name") or "-", x.get("name") or "-"))\n            elif w.get("status") and w.get("status") != x.get("status"):\n                out.append("%s (%s) was %s, now %s" % (cid, x.get("name") or "-", w["status"], x.get("status") or "-"))\n            elif any(now.get(wk) != r for wk, r in refs_of(w).items()):\n                out.append("%s (%s): a text\'s name there is gone or another" % (cid, x.get("name") or "-"))\n        elif kind == "v":\n            wk, _c, ref = rest.partition(":")\n            g0, g1 = was_v.get((wk, ref), set()), now_v.get((wk, ref), set())\n            if min(g0, default=None) != min(g1, default=None):\n                out.append("%s was in generation %s, now %s" % (cid, ", ".join(str(n) for n in sorted(g0)) or "none",\n                                                                  ", ".join(str(n) for n in sorted(g1)) or "none"))\n    return out\n')

edit('scripts/index_sync.py', 8, '    rows = build(db, kin, vam, immutable=a.immutable, claims_db=clm, vamsa_read_dir=vrd,\n                 dynasty_works=a.dynasty_works, findings_dir=fnd)\n    sizes = {t: sum(len(json.dumps(r, ensure_ascii=False)) for r in rows[t]) for t in TABLES}\n    print("built in %.1f s: %s" % (time.time() - t0, ", ".join("%s %d (%.1f MB)" % (t, len(rows[t]), sizes[t] / 1e6)',
     '    rows = build(db, kin, vam, immutable=a.immutable, claims_db=clm, vamsa_read_dir=vrd,\n                 dynasty_works=a.dynasty_works, findings_dir=fnd)\n    for h in HELD:   # VAMSA_FINDINGS_PIN_2026_12_11\n        print("  held back: %s finding %s: %s" % h)\n    sizes = {t: sum(len(json.dumps(r, ensure_ascii=False)) for r in rows[t]) for t in TABLES}\n    print("built in %.1f s: %s" % (time.time() - t0, ", ".join("%s %d (%.1f MB)" % (t, len(rows[t]), sizes[t] / 1e6)')

edit('scripts/index_sync.py', 9, '                    "change, A1), then python scripts\\\\index_sync.py --dynasty-works every --apply"\n                    % sum(len(r.get("findings") or []) for r in rows.get("vamsas", [])))\n    if "aliases" in got.get("features_waiting", []):   # GENEALOGY_HEAL_2026_11_10\n        wait.append("the epithets wait (Kaunteya = Arjuna): paste docs\\\\cloud\\\\C26_index_aliases_2026-11-10.sql in one "',
     '                    "change, A1), then python scripts\\\\index_sync.py --dynasty-works every --apply"\n                    % sum(len(r.get("findings") or []) for r in rows.get("vamsas", [])))\n    if HELD:   # VAMSA_FINDINGS_PIN_2026_12_11\n        ks = sorted({h[0] for h in HELD})\n        wait.append("%d of our findings are held back (%s): what they cite stands elsewhere in the alignment now; read "\n                    "those dynasties again: python scripts\\\\vamsa_findings.py --dynasty %s --again --yes, then --report "\n                    "and --approve / --drop" % (len(HELD), ", ".join(ks), ",".join(ks)))\n    if "aliases" in got.get("features_waiting", []):   # GENEALOGY_HEAL_2026_11_10\n        wait.append("the epithets wait (Kaunteya = Arjuna): paste docs\\\\cloud\\\\C26_index_aliases_2026-11-10.sql in one "')

edit('tests/test_vamsa_findings_2026_11_19.py', 1, '\n    def test_the_rules(self):\n        self.assertEqual(F.PROMPT_VERSION, "vamsa-findings-v2")\n        for k in ("only when you cite at least one of its verses", \'never say that a scholar "only" or "never"\',\n                  "the two names are one person"):',
     '\n    def test_the_rules(self):\n        self.assertIn(F.PROMPT_VERSION, ("vamsa-findings-v2", "vamsa-findings-v3"))   # VAMSA_FINDINGS_PIN_2026_12_11: v3\n        for k in ("only when you cite at least one of its verses", \'never say that a scholar "only" or "never"\',\n                  "the two names are one person"):')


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

