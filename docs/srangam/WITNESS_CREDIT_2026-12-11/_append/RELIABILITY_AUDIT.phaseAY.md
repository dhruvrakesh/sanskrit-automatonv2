## Phase AY - An e-text witness and its credit (WITNESS_RELEASE_2026_12_11, 2026-12-11)

Decided on 11 Dec: an e-text witness (a text code <scan>__w_<site>, for GRETIL's e-texts under CC BY-NC-SA 4.0) may
be released to the working corpus on its English, and the site must then say whose e-text it is and under what
licence. The desk sends such a witness only when the site can show its credit (the automaton's C32).

### AY.1 - What changes
- src/lib/textCredit.ts (new): the credit's type, isWitnessCode, creditsByDoc; src/components/corpus/TextCredit.tsx
  (new): the "GRETIL e-text" badge and the credit line (the source, the licence, a link).
- src/lib/corpusMirror.ts: loadMirrorCredits (corpus_reader_credits, docs/cloud/C32_WITNESS_CREDIT.sql in the
  automaton repo); the pages read credits only through it.
- src/pages/corpus/CorpusDoc.tsx and CorpusProse.tsx: a witness shows its credit line, asked once a text; the reader's
  note says "the Sanskrit as the e-text gives it" for a witness. src/components/corpus/LibraryShelves.tsx: the badge
  on a witness's shelf entry.
- src/__tests__/text-credit.test.tsx: new.
- Until C32 is pasted the credit call fails and every page shows what it showed before.

### AY.2 - Not done, named
- The offline app answers credits from its own store (the automaton's docs/FRONTEND_ONE_2026-12-11.md), later.

### Invariants added (Phase AY)
75. A text taken from another's e-text names its source and licence wherever it is read; until the credit can be read
    nothing new is shown and nothing else changes.
