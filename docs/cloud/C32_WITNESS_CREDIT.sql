-- ============================================================
-- C32 - a text's credit on the site: the e-text witnesses (WITNESS_RELEASE_2026_12_11)
--
-- Why. On 11 Dec 2026 the owner decided that the GRETIL e-text witnesses (<scan>__w_<site>) go on the site,
-- released on their English alone. GRETIL's texts are CC BY-NC-SA 4.0: wherever one is shown, its credit (the source,
-- its address, the licence and the licence's address) must be shown too. corpus.docs has no place for it, and
-- corpus_ingest() keeps only the columns it names, so the site cannot show a credit today. scripts/corpus_sync.py
-- (WITNESS_RELEASE_2026_12_11) sends a witness only once the mirror says it keeps the credit; until then a witness
-- the site has is left as it is and a new one waits.
--
-- What it changes, and nothing else:
--   1. corpus.docs gets one column, credit jsonb (NULL for every text that is not an e-text witness):
--      {"kind": "etext-witness", "label": "GRETIL e-text", "of": <scan>, "site", "source", "url", "credit",
--       "licence", "licence_url", "note"}.
--   2. public.corpus_ingest(): its docs branch reads and stores "credit" (only a JSON object; anything else is NULL).
--      Every other branch, the index (C4b), the lock and the grants are as C4b made them: the function below is
--      C4b's, with three lines changed in the docs branch (marked C32). Block 2 goes on only when the live body's
--      md5 is C4b's or C32's own (R2 shows both fingerprints), so a function changed since is never overwritten.
--   3. public.corpus_manifest(): adds "_features": {"doc_credit": true} beside "_scheme"; nothing else changes.
--      corpus_sync.py reads it; the edge function corpus-ingest passes the manifest through as it is.
--   4. public.corpus_reader_credits(p_doc text DEFAULT NULL) -> (doc_code, credit): the credit of one text (or of
--      every text that has one), for the reader; signed-in readers only (corpus._reader_gate(), as C17).
-- No row is changed here: the credits arrive with the desk's next run (python scripts\corpus_sync.py --apply),
-- which re-sends each witness's docs row (one row a witness) with its credit.
-- Never touches supabase_migrations.schema_migrations or spatial_ref_sys.
--
-- HOW TO APPLY (Lovable Cloud SQL editor), one block per paste, in order:
--   Block 1 (read-only checks R1-R6), one query at a time.
--   Block 2 (the change): paste it whole and run it once; it is one transaction, and running it again changes nothing.
--   Block 3 (read-only checks K1-K4 after), one query at a time. Then, on the desk: python scripts\corpus_sync.py
--   (the plan: "to send with its credit"), then python scripts\corpus_sync.py --apply, then K5.
-- Rollback (one paste, in this order): DROP FUNCTION IF EXISTS public.corpus_reader_credits(text);
--   then paste C4b_mirror_digests_2026-10-08.sql again (its corpus_ingest and corpus_manifest replace these; it is
--   safe to run again); then ALTER TABLE corpus.docs DROP COLUMN IF EXISTS credit;
--   corpus_sync.py then sees no "_features" and keeps the witnesses the site has as they are.
-- ============================================================


-- ==================== Block 1: read-only checks before (one query per paste) ====================

-- R1 the columns of corpus.docs (expect no "credit" yet)
SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = 'corpus' AND table_name = 'docs' ORDER BY ordinal_position;

-- R2 corpus_ingest's fingerprint: md5 of its body (line ends read as LF), against C4b's and C32's
--    (expect is_c4b = true before Block 2; is_c32 = true once it is pasted; both false: stop, send pg_get_functiondef)
SELECT md5(replace(p.prosrc, E'\r\n', E'\n')) AS live_md5,
       '414e7ad5d66f97f6569e43a70f72c164' AS c4b_md5, 'bc1e98a6b5e8d1953f8eab64b79d0da3' AS c32_md5,
       md5(replace(p.prosrc, E'\r\n', E'\n')) = '414e7ad5d66f97f6569e43a70f72c164' AS is_c4b,
       md5(replace(p.prosrc, E'\r\n', E'\n')) = 'bc1e98a6b5e8d1953f8eab64b79d0da3' AS is_c32
FROM pg_proc p WHERE p.oid = 'public.corpus_ingest(text, jsonb, uuid)'::regprocedure;

-- R3 the manifest says no feature yet (expect features = null, scheme = sum64.1)
SELECT public.corpus_manifest(ARRAY['docs']) -> '_features' AS features,
       public.corpus_manifest(ARRAY['docs']) ->> '_scheme' AS scheme;

-- R4 the witnesses the site has now, with their passages (expect markandeya_purana__w_gretil, nirukta__w_gretil,
--    jyotish_surya_siddhanta__w_etext)
SELECT d.doc_code, d.retired_at IS NULL AS live, d.synced_at,
       coalesce((SELECT g.n FROM corpus.group_digest g WHERE g.tbl = 'passages' AND g.grp = d.doc_code), 0) AS passages
FROM corpus.docs d WHERE d.doc_code LIKE '%\_\_w\_%' ORDER BY d.doc_code;

-- R5 the helpers C32 needs are there (expect two non-null values) and corpus_reader_credits is not (expect null)
SELECT to_regprocedure('corpus._reader_gate()') AS reader_gate,
       to_regprocedure('corpus._index_apply(text, jsonb)') AS index_apply,
       to_regprocedure('public.corpus_reader_credits(text)') AS credits_fn;

-- R6 who may call the mirror's functions now (expect service_role only for ingest and manifest)
SELECT p.proname, r.rolname, has_function_privilege(r.rolname, p.oid, 'EXECUTE') AS can_execute
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
CROSS JOIN (SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role')) r
WHERE n.nspname = 'public' AND p.proname IN ('corpus_ingest', 'corpus_manifest')
ORDER BY 1, 2;


-- ==================== Block 2: the change (paste whole, run once) ====================

BEGIN;

DO $$
DECLARE h text;
BEGIN
  IF to_regprocedure('corpus._reader_gate()') IS NULL OR to_regprocedure('corpus._index_apply(text, jsonb)') IS NULL THEN
    RAISE EXCEPTION 'C32: C5 and C4b come first (corpus._reader_gate, corpus._index_apply). Nothing was changed.';
  END IF;
  -- the body of corpus_ingest must be C4b's (414e7ad5d66f97f6569e43a70f72c164) or this file's own (bc1e98a6b5e8d1953f8eab64b79d0da3, pasted before)
  SELECT md5(replace(p.prosrc, E'\r\n', E'\n')) INTO h
  FROM pg_proc p WHERE p.oid = 'public.corpus_ingest(text, jsonb, uuid)'::regprocedure;
  IF h IS NULL OR h NOT IN ('414e7ad5d66f97f6569e43a70f72c164', 'bc1e98a6b5e8d1953f8eab64b79d0da3') THEN
    RAISE EXCEPTION 'C32: public.corpus_ingest is neither C4b''s nor C32''s (md5 %), read R2. Nothing was changed.', h;
  END IF;
END $$;

ALTER TABLE corpus.docs ADD COLUMN IF NOT EXISTS credit jsonb;
COMMENT ON COLUMN corpus.docs.credit IS
  'C32 (WITNESS_RELEASE_2026_12_11): an e-text witness''s credit, as corpus_sync.py sends it: kind, label, of, site, source, url, credit, licence, licence_url, note. NULL for any other text.';

-- C4b's corpus_ingest, its docs branch reading and storing the credit (the three lines marked C32)
CREATE OR REPLACE FUNCTION public.corpus_ingest(p_table text, p_rows jsonb, p_run uuid DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE n_in integer; n_changed integer := 0; ch jsonb;
BEGIN
  -- C4B: one writer at a time, so a digest never misses a concurrent change
  PERFORM pg_advisory_xact_lock(4242001);
  IF p_rows IS NULL OR jsonb_typeof(p_rows) <> 'array' THEN
    RAISE EXCEPTION 'corpus_ingest: p_rows must be a JSON array';
  END IF;
  n_in := jsonb_array_length(p_rows);
  IF n_in > 2000 THEN RAISE EXCEPTION 'corpus_ingest: % rows; at most 2000 per call', n_in; END IF;
  IF EXISTS (SELECT 1 FROM jsonb_array_elements(p_rows) e
             WHERE jsonb_typeof(e) <> 'object' OR coalesce(e->>'row_hash', '') = '') THEN
    RAISE EXCEPTION 'corpus_ingest: every row needs a row_hash';
  END IF;
  -- C4B: the batch's keys as the index writes them; a batch must not name a key twice
  ch := corpus._batch_keys(p_table, p_rows);
  IF EXISTS (SELECT 1 FROM jsonb_array_elements(ch) x WHERE x->>1 IS NULL OR x->>0 IS NULL) THEN
    RAISE EXCEPTION 'corpus_ingest: unknown table % or a row without its key', p_table;
  END IF;
  IF (SELECT count(DISTINCT (x->>0, x->>1)) FROM jsonb_array_elements(ch) x) <> n_in THEN
    RAISE EXCEPTION 'corpus_ingest: the batch names a key twice';
  END IF;

  IF p_table = 'docs' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, local_id integer, title text, category text, src_name text, glossary text,
        created_at_local text, credit jsonb, row_hash text) ORDER BY x.doc_code),   -- C32: credit
    u AS (
      INSERT INTO corpus.docs AS t (doc_code, local_id, title, category, src_name, glossary,
                                    created_at_local, credit, row_hash)
      SELECT doc_code, local_id, title, category, src_name, glossary, created_at_local,
             CASE WHEN jsonb_typeof(credit) = 'object' THEN credit END, row_hash FROM r
      ON CONFLICT (doc_code) DO UPDATE SET
        local_id = EXCLUDED.local_id, title = EXCLUDED.title, category = EXCLUDED.category,
        src_name = EXCLUDED.src_name, glossary = EXCLUDED.glossary,
        created_at_local = EXCLUDED.created_at_local, credit = EXCLUDED.credit, row_hash = EXCLUDED.row_hash,
        synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'entities' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.canonical) x.* FROM jsonb_to_recordset(p_rows) AS x(
        canonical text, local_id integer, kind text, notes text, variants text[],
        created_at_local text, row_hash text) ORDER BY x.canonical),
    u AS (
      INSERT INTO corpus.entities AS t (canonical, local_id, kind, notes, variants, created_at_local, row_hash)
      SELECT canonical, local_id, kind, notes, variants, created_at_local, row_hash FROM r
      ON CONFLICT (canonical) DO UPDATE SET
        local_id = EXCLUDED.local_id, kind = EXCLUDED.kind, notes = EXCLUDED.notes,
        variants = EXCLUDED.variants, created_at_local = EXCLUDED.created_at_local,
        row_hash = EXCLUDED.row_hash, synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'passages' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.page_no, x.idx) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, page_no integer, idx integer, local_id bigint, text text, iast text,
        translation text, verse_ref text, chapter text, text_type text, chandas text, padas integer,
        quality_score double precision, translation_score double precision,
        translation_qa double precision, engine text, mt_prompt_version text, translated_at text,
        ocr_engine text, sandhi text, morph text, source text, row_hash text)
      ORDER BY x.doc_code, x.page_no, x.idx),
    u AS (
      INSERT INTO corpus.passages AS t (doc_code, page_no, idx, local_id, text, iast, translation,
        verse_ref, chapter, text_type, chandas, padas, quality_score, translation_score,
        translation_qa, engine, mt_prompt_version, translated_at, ocr_engine, sandhi, morph, source,
        row_hash)
      SELECT doc_code, page_no, idx, local_id, text, iast, translation, verse_ref, chapter,
        text_type, chandas, padas, quality_score, translation_score, translation_qa, engine,
        mt_prompt_version, translated_at, ocr_engine, sandhi, morph, source, row_hash FROM r
      ON CONFLICT (doc_code, page_no, idx) DO UPDATE SET
        local_id = EXCLUDED.local_id, text = EXCLUDED.text, iast = EXCLUDED.iast,
        translation = EXCLUDED.translation, verse_ref = EXCLUDED.verse_ref,
        chapter = EXCLUDED.chapter, text_type = EXCLUDED.text_type, chandas = EXCLUDED.chandas,
        padas = EXCLUDED.padas, quality_score = EXCLUDED.quality_score,
        translation_score = EXCLUDED.translation_score, translation_qa = EXCLUDED.translation_qa,
        engine = EXCLUDED.engine, mt_prompt_version = EXCLUDED.mt_prompt_version,
        translated_at = EXCLUDED.translated_at, ocr_engine = EXCLUDED.ocr_engine,
        sandhi = EXCLUDED.sandhi, morph = EXCLUDED.morph, source = EXCLUDED.source,
        row_hash = EXCLUDED.row_hash, synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'translations' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.page_no, x.idx, x.lang) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, page_no integer, idx integer, lang text, translation text, engine text,
        mt_prompt_version text, translation_score double precision, translation_qa double precision,
        translated_at text, row_hash text)
      ORDER BY x.doc_code, x.page_no, x.idx, x.lang),
    u AS (
      INSERT INTO corpus.translations AS t (doc_code, page_no, idx, lang, translation, engine,
        mt_prompt_version, translation_score, translation_qa, translated_at, row_hash)
      SELECT doc_code, page_no, idx, lang, translation, engine, mt_prompt_version,
        translation_score, translation_qa, translated_at, row_hash FROM r
      ON CONFLICT (doc_code, page_no, idx, lang) DO UPDATE SET
        translation = EXCLUDED.translation, engine = EXCLUDED.engine,
        mt_prompt_version = EXCLUDED.mt_prompt_version,
        translation_score = EXCLUDED.translation_score, translation_qa = EXCLUDED.translation_qa,
        translated_at = EXCLUDED.translated_at, row_hash = EXCLUDED.row_hash,
        synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'mentions' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.page_no, x.idx, x.canonical) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, page_no integer, idx integer, canonical text, surface text, row_hash text)
      ORDER BY x.doc_code, x.page_no, x.idx, x.canonical),
    u AS (
      INSERT INTO corpus.mentions AS t (doc_code, page_no, idx, canonical, surface, row_hash)
      SELECT doc_code, page_no, idx, canonical, surface, row_hash FROM r
      ON CONFLICT (doc_code, page_no, idx, canonical) DO UPDATE SET
        surface = EXCLUDED.surface, row_hash = EXCLUDED.row_hash, synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'stories' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.story_id) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, story_id integer, image_id integer, status text, title text, title_hi text,
        why text, from_page integer, from_idx integer, to_page integer, to_idx integer,
        story_en text, story_hi text, quote_sa text, quote_ref text, notes text, cites text,
        verify text, model text, provenance text, created_at_local text, updated_at_local text,
        approved_at_local text, row_hash text)
      ORDER BY x.doc_code, x.story_id),
    u AS (
      INSERT INTO corpus.stories AS t (doc_code, story_id, image_id, status, title, title_hi, why,
        from_page, from_idx, to_page, to_idx, story_en, story_hi, quote_sa, quote_ref, notes, cites,
        verify, model, provenance, created_at_local, updated_at_local, approved_at_local, row_hash)
      SELECT doc_code, story_id, image_id, status, title, title_hi, why, from_page, from_idx,
        to_page, to_idx, story_en, story_hi, quote_sa, quote_ref, notes, cites, verify, model,
        provenance, created_at_local, updated_at_local, approved_at_local, row_hash FROM r
      ON CONFLICT (doc_code, story_id) DO UPDATE SET
        image_id = EXCLUDED.image_id, status = EXCLUDED.status, title = EXCLUDED.title,
        title_hi = EXCLUDED.title_hi, why = EXCLUDED.why, from_page = EXCLUDED.from_page,
        from_idx = EXCLUDED.from_idx, to_page = EXCLUDED.to_page, to_idx = EXCLUDED.to_idx,
        story_en = EXCLUDED.story_en, story_hi = EXCLUDED.story_hi, quote_sa = EXCLUDED.quote_sa,
        quote_ref = EXCLUDED.quote_ref, notes = EXCLUDED.notes, cites = EXCLUDED.cites,
        verify = EXCLUDED.verify, model = EXCLUDED.model, provenance = EXCLUDED.provenance,
        created_at_local = EXCLUDED.created_at_local, updated_at_local = EXCLUDED.updated_at_local,
        approved_at_local = EXCLUDED.approved_at_local, row_hash = EXCLUDED.row_hash,
        synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'stages' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.stage) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, stage text, status text, reason text, attempts integer, measured text,
        updated_at_local text, row_hash text)
      ORDER BY x.doc_code, x.stage),
    u AS (
      INSERT INTO corpus.stages AS t (doc_code, stage, status, reason, attempts, measured,
                                      updated_at_local, row_hash)
      SELECT doc_code, stage, status, reason, attempts, measured, updated_at_local, row_hash FROM r
      ON CONFLICT (doc_code, stage) DO UPDATE SET
        status = EXCLUDED.status, reason = EXCLUDED.reason, attempts = EXCLUDED.attempts,
        measured = EXCLUDED.measured, updated_at_local = EXCLUDED.updated_at_local,
        row_hash = EXCLUDED.row_hash, synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSIF p_table = 'vectors' THEN
    WITH r AS (
      SELECT DISTINCT ON (x.doc_code, x.page_no, x.idx) x.* FROM jsonb_to_recordset(p_rows) AS x(
        doc_code text, page_no integer, idx integer, model text, source_dim integer,
        embedding text, row_hash text)
      ORDER BY x.doc_code, x.page_no, x.idx),
    u AS (
      INSERT INTO corpus.passage_vectors AS t (doc_code, page_no, idx, model, source_dim, embedding, row_hash)
      SELECT doc_code, page_no, idx, model, source_dim, embedding::public.halfvec(1536), row_hash FROM r
      ON CONFLICT (doc_code, page_no, idx) DO UPDATE SET
        model = EXCLUDED.model, source_dim = EXCLUDED.source_dim, embedding = EXCLUDED.embedding,
        row_hash = EXCLUDED.row_hash, synced_at = now(), retired_at = NULL
      WHERE t.row_hash IS DISTINCT FROM EXCLUDED.row_hash OR t.retired_at IS NOT NULL
      RETURNING 1)
    SELECT count(*) INTO n_changed FROM u;

  ELSE
    RAISE EXCEPTION 'corpus_ingest: unknown table %', p_table;
  END IF;

  -- C4B: every row of the batch is now in the table with this hash; the index follows, and an
  -- unchanged row that the index lacked is added (so a re-send heals a missing index entry)
  PERFORM corpus._index_apply(p_table, ch);
  RETURN jsonb_build_object('table', p_table, 'received', n_in, 'changed', n_changed);
END $$;

-- C4b's corpus_manifest, with "_features" beside "_scheme"
CREATE OR REPLACE FUNCTION public.corpus_manifest(p_tables text[] DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $$
DECLARE t text; part jsonb; result jsonb := jsonb_build_object('_scheme', 'sum64.1',
  '_features', jsonb_build_object('doc_credit', true));   -- C32: the site keeps a text's credit
BEGIN
  FOREACH t IN ARRAY coalesce(p_tables,
      ARRAY['docs','entities','passages','translations','mentions','stories','stages','vectors']) LOOP
    IF (SELECT rel FROM corpus._spec(t)) IS NULL THEN RAISE EXCEPTION 'corpus_manifest: unknown table %', t; END IF;
    SELECT coalesce(jsonb_object_agg(g.grp, jsonb_build_array(g.n, corpus._digest(g.n, g.s1, g.s2))), '{}'::jsonb)
      INTO part FROM corpus.group_digest g WHERE g.tbl = t AND g.n > 0;
    result := result || jsonb_build_object(t, part);
  END LOOP;
  RETURN result;
END $$;

CREATE OR REPLACE FUNCTION public.corpus_reader_credits(p_doc text DEFAULT NULL)
RETURNS TABLE (doc_code text, credit jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $$
#variable_conflict use_column
BEGIN
  PERFORM corpus._reader_gate();   -- C32: signed-in readers only, as the other reader functions
  RETURN QUERY
  SELECT d.doc_code, d.credit
  FROM corpus.docs d
  WHERE d.retired_at IS NULL AND d.credit IS NOT NULL AND (p_doc IS NULL OR d.doc_code = p_doc)
  ORDER BY d.doc_code;
END $$;

COMMENT ON FUNCTION public.corpus_reader_credits(text) IS
  'C32 (WITNESS_RELEASE_2026_12_11): the credit of one text (or of every text that has one), for the reader (signed-in readers only).';

DO $$
DECLARE f text;
BEGIN
  -- the mirror's entry points keep the C4/C4b grants (service_role only)
  FOREACH f IN ARRAY ARRAY['public.corpus_manifest(text[])', 'public.corpus_ingest(text, jsonb, uuid)'] LOOP
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f);
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
      EXECUTE format('REVOKE ALL ON FUNCTION %s FROM anon', f); END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
      EXECUTE format('REVOKE ALL ON FUNCTION %s FROM authenticated', f); END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
      EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO service_role', f); END IF;
  END LOOP;
  -- the reader function: signed-in readers (as C17)
  REVOKE ALL ON FUNCTION public.corpus_reader_credits(text) FROM PUBLIC;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
    REVOKE ALL ON FUNCTION public.corpus_reader_credits(text) FROM anon;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    REVOKE ALL ON FUNCTION public.corpus_reader_credits(text) FROM authenticated;
    GRANT EXECUTE ON FUNCTION public.corpus_reader_credits(text) TO authenticated;
  END IF;
END $$;

COMMIT;


-- ==================== Block 3: read-only checks after (one query per paste) ====================

-- K1 the column is there (expect one row: credit, jsonb)
SELECT column_name, data_type FROM information_schema.columns
WHERE table_schema = 'corpus' AND table_name = 'docs' AND column_name = 'credit';

-- K2 the manifest says so (expect {"doc_credit": true} and sum64.1)
SELECT public.corpus_manifest(ARRAY['docs']) -> '_features' AS features,
       public.corpus_manifest(ARRAY['docs']) ->> '_scheme' AS scheme;

-- K3 corpus_ingest is now C32's, exactly (expect is_c32 = true)
SELECT md5(replace(p.prosrc, E'\r\n', E'\n')) = 'bc1e98a6b5e8d1953f8eab64b79d0da3' AS is_c32
FROM pg_proc p WHERE p.oid = 'public.corpus_ingest(text, jsonb, uuid)'::regprocedure;

-- K4 who may call what (expect: corpus_ingest and corpus_manifest service_role only; corpus_reader_credits
--    authenticated only, never anon)
SELECT p.proname, r.rolname, has_function_privilege(r.rolname, p.oid, 'EXECUTE') AS can_execute
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
CROSS JOIN (SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role')) r
WHERE n.nspname = 'public' AND p.proname IN ('corpus_ingest', 'corpus_manifest', 'corpus_reader_credits')
ORDER BY 1, 2;

-- K5 after the desk's next run (python scripts\corpus_sync.py --apply): every live witness has its credit
--    (expect one row a witness, licence CC BY-NC-SA 4.0, label GRETIL e-text, no row with a null credit)
SELECT d.doc_code, d.credit ->> 'label' AS label, d.credit ->> 'licence' AS licence, d.credit ->> 'source' AS source,
       d.credit ->> 'url' AS url, d.synced_at
FROM corpus.docs d WHERE d.retired_at IS NULL AND d.doc_code LIKE '%\_\_w\_%' ORDER BY d.doc_code;
