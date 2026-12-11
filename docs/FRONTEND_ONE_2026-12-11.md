# One frontend, online and offline (FRONTEND_ONE_2026-12-11)

The owner, 11 Dec: the GRETIL texts go on the site, and "common frontend online and offline apps and plan well".
Read on 11 Dec, read only, by an agent: both repositories (srangam-42267 and sanskrit-automatonv2). Nothing was
changed by this plan. File and line numbers are as read on 11 Dec.

## What is there today

- The site (srangam-42267) reads its corpus through one function: rpc() in src/lib/corpusMirror.ts (80-95), which
  calls supabase.rpc and returns {ok, rows, error, refused}; callMirror (259) is reused by corpusLibrary.ts,
  indexSite.ts, scholarSite.ts, corpusMedia.ts and corner.ts: 29 corpus_reader_* functions in all.
- Six other ways in: corpusTexts.ts (srangam_texts and srangam_text_passages, for /texts), corpusSearch.ts (the
  search-texts edge function) and corpusMirror.ts 187 (search-corpus; both embed the query with the owner's own Gemini
  key), editions.ts (the static /scholarly/index.json), corpusMedia.ts (the corpus-media edge function), and the
  writes of corner.ts, learn.ts and cornerMail.ts; sign-in in AuthContext.tsx and corpusAccess.ts.
- The desk (dashboard.py, 127.0.0.1:5057) has 71 routes, its own /reader, /scholar, /library and /vamsa pages and
  JSON such as /api/passages. It has no sign-in, about 25 routes take a database path, and some POST routes spend
  money: it must never be opened to a network and is not the offline app's server.
- Nothing offline exists yet: no service worker, no PWA plugin, no Electron or Tauri; only a web manifest.
- Volume (STATE): about 100,000 passages, 13,145 names, 40,054 mentions and 53,628 genealogy rows on the site; an
  offline pack of the text is about 0.2-0.3 GB (an estimate), about 0.3 GB more with the search vectors.

## The choice

| Option | Effort | Risk |
|---|---|---|
| (a) The same React app built twice: online it reads Supabase (as now), offline a small read-only local server | reading pages about 1 week; all 29 functions 2-3 weeks | medium: the local copies of the functions can drift from the SQL; parity tests catch it. The online build is unchanged |
| (a2) As (a), with a local PostgreSQL | little code, a heavy install | PostgreSQL 16 with pgvector on every laptop |
| (b) A PWA cache | 2-4 days | high: the reads are POSTs a service worker will not cache; a stale cache outlives a Publish; private texts in browser storage; only pages already opened work |
| (c) Static pages (publish_editions.py, extended) | 2-3 days | low, but a second interface with no search or genealogies: not one frontend |
| (d) A Tauri or Electron wrapper round (a) | (a) plus 1-2 weeks | packaging, signing, updates; a browser shortcut does most of it |

Chosen: (a), in phases.

## The phases

0. The reader pack. corpus_sync.py and index_sync.py gain a "sqlite" sink that writes data\reader_pack.db with the
   same row builders and the same rules (held, withdrawn, witnesses, licences, B. C. Law never), so the offline copy
   holds exactly what the site holds and nothing more.
1. scripts\reader_api.py: 127.0.0.1:5058, the pack opened read-only, no database-path parameter, no model, no
   writes; a fixed list of functions at /rpc/<fn>; it also serves the offline build and public\scholarly. First the
   reading functions (docs, page, outline, sources, scholar, scholar_count, search by SQLite FTS5, scholar_docs,
   scholar_prose) and the /texts data. Parity tests compare its JSON with the site's answers.
2. The site: a new src/lib/dataSource.ts; corpusMirror.ts, corpusTexts.ts, corpusSearch.ts, corpusAccess.ts,
   CorpusGate.tsx, AuthContext.tsx and corpusMedia.ts go through it. The Corner, Learn, mail and meaning search say
   "online only" offline. "build:offline": "vite build --mode offline" with an .env.offline that holds no secret.
3. The library, index and vamsa functions (about 20 more); the pack refreshed after each 2-hourly sync.

Unchanged: dashboard.py and its pages, publish_editions.py and /editions, every Supabase function and edge function,
Lovable's online build.

## Guardrails

- Online, corpus_reader_allowed() decides who reads. Offline, the pack's contents are the gate: the reader server
  stays on loopback (a token if it is ever opened to a network); port 5057 is never exposed; laptops that carry the
  pack should have disk encryption (the owner's call).
- Every GRETIL text shows its CC BY-NC-SA 4.0 credit (WITNESS_RELEASE_2026_12_11 and C32 carry it online; the pack
  carries the same field). The Mahabharata e-text's Sanskrit is never shown. B. C. Law's book is never in the pack.
- No model offline. Online meaning search uses the owner's own Gemini key; none of the edge functions uses the Lovable
  AI gateway.

## Not verified

Today's row counts per table; which texts srangam_texts holds now; the SQL of all 29 functions (only C5's page,
search and allowed were read); whether node or bun is on the PC (a dist\ of 19 Nov exists); what the laptops run; how
Lovable handles a service worker.
