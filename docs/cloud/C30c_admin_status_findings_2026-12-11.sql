-- ============================================================
-- C30c - the admin's status counts our findings (C30C_ADMIN_STATUS_FINDINGS_2026_12_11; Srangam's kit
-- ADMIN_STATUS_C30C_2026_12_11)
-- The automaton's docs/ASKS_2026-10-22.md (11 Dec: "/admin/desk-site does not count the findings and says 'Sent every
-- night' (it is every two hours)"). Lovable Cloud SQL editor. ONE BLOCK PER PASTE: B1 (read-only, before), then the
-- change (one paste, one transaction), then A1 and A2 (read-only, after). Export each result.
--
-- What it changes: public.corpus_admin_status() only (CREATE OR REPLACE): C30b's function as it is (the super admin's
-- check first, SECURITY DEFINER, search_path '', STABLE, each table read by name, no command built at run time, the same
-- grants), its scheme admin-status.3, and one key more, "findings": {approved, dynasties, citations, by_dynasty,
-- last_changed} of corpus.index_vamsas.findings (C31). Every other key is the same. Nothing else is touched; no row of
-- any table. The page (/admin/desk-site, the kit) shows the count when the key is there and says it is not counted
-- yet when it is not, so the kit and this may go in either order; this first.
-- Needs C30b and C31. Re-running it changes nothing.
-- Rollback (one paste): the change of docs/cloud/C30b_admin_status_static_2026-11-20.sql again.
-- ============================================================

-- B1 (before): C30b is there (no command built at run time), C31's column is there, C30c not yet; who may call it.
-- Expected: true, false, true, false, false, true.
SELECT to_regprocedure('public.corpus_admin_status()') IS NOT NULL AS c30,
       (SELECT position('EXECUTE' IN p.prosrc) > 0 FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS builds_commands,
       EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'corpus' AND table_name = 'index_vamsas' AND column_name = 'findings') AS c31_findings,
       (SELECT position('C30C_ADMIN_STATUS_FINDINGS_2026_12_11' IN p.prosrc) > 0 FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS c30c,
       has_function_privilege('anon', 'public.corpus_admin_status()', 'EXECUTE') AS anon_calls,
       has_function_privilege('authenticated', 'public.corpus_admin_status()', 'EXECUTE') AS signed_in_calls;

-- THE CHANGE (one paste, from BEGIN to COMMIT).
BEGIN;

DO $$
BEGIN
  IF to_regprocedure('public.corpus_admin_status()') IS NULL OR to_regclass('corpus.index_vamsas') IS NULL
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'corpus' AND table_name = 'index_vamsas' AND column_name = 'findings') THEN
    RAISE EXCEPTION 'C30c: C30b and C31 come first. Nothing was changed.';
  END IF;
END $$;

CREATE OR REPLACE FUNCTION public.corpus_admin_status()
RETURNS TABLE (result jsonb) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = '' AS $$
DECLARE
  r jsonb := jsonb_build_object('as_of', now(), 'scheme', 'admin-status.3');
  idx jsonb;
BEGIN
  PERFORM rbac._require_super();   -- C30_ADMIN_STATUS_2026_11_19: the super admin only
  r := r || jsonb_build_object('mirror', jsonb_build_object(
    'texts', (SELECT count(*) FROM corpus.docs d WHERE d.retired_at IS NULL),
    'retired', (SELECT count(*) FROM corpus.docs d WHERE d.retired_at IS NOT NULL),
    'last_text_synced', (SELECT max(d.synced_at) FROM corpus.docs d),
    'passages_about', (SELECT greatest(c.reltuples, 0)::bigint FROM pg_catalog.pg_class c
                       WHERE c.oid = to_regclass('corpus.passages')),
    'translations_about', (SELECT greatest(c.reltuples, 0)::bigint FROM pg_catalog.pg_class c
                           WHERE c.oid = to_regclass('corpus.translations')),
    'last_run', (SELECT jsonb_build_object('started_at', s.started_at, 'finished_at', s.finished_at)
                 FROM corpus.sync_runs s ORDER BY s.started_at DESC LIMIT 1)));
  -- C30B_ADMIN_STATUS_STATIC_2026_11_20: each index table read by name, no command built at run time
  idx := jsonb_build_object(
    'texts', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_texts x),
    'persons', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_persons x),
    'steps', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_steps x),
    'statements', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_statements x),
    'claims', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_claims x),
    'lines', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_lines x),
    'verses', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_verses x),
    'dynasties', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_dynasties x),
    'vamsas', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_vamsas x),
    'meta', (SELECT jsonb_build_object('rows', count(*), 'last_changed', max(x.synced_at)) FROM corpus.index_meta x));
  r := r || jsonb_build_object('index', idx,
                               'index_run', (SELECT m.value FROM corpus.index_meta m WHERE m.key = 'run'));
  -- C30C_ADMIN_STATUS_FINDINGS_2026_12_11: our findings on the vamsa page (C31: corpus.index_vamsas.findings, each
  -- approved by a person on the desk): how many, in how many dynasties, their citations, by dynasty, and when a row that
  -- holds them last changed. Read by name; no command built at run time; a value not an array counts as none.
  r := r || jsonb_build_object('findings', (
    SELECT jsonb_build_object(
             'approved', coalesce(sum(v.n), 0),
             'dynasties', count(*),
             'citations', coalesce(sum((SELECT count(*) FROM jsonb_array_elements(v.findings) f,
                                        jsonb_array_elements(CASE WHEN jsonb_typeof(f -> 'cites') = 'array'
                                                                  THEN f -> 'cites' ELSE '[]'::jsonb END) c)), 0),
             'by_dynasty', coalesce(jsonb_object_agg(v.key, v.n), '{}'::jsonb),
             'last_changed', max(v.synced_at))
    FROM (SELECT x.key, x.synced_at, x.findings,
                 CASE WHEN jsonb_typeof(x.findings) = 'array' THEN jsonb_array_length(x.findings) ELSE 0 END AS n
          FROM corpus.index_vamsas x) v
    WHERE v.n > 0));
  r := r || jsonb_build_object('desk', jsonb_build_object(
    'last_seen', (SELECT w.last_seen FROM corner.worker w WHERE w.id = 1),
    'queued', (SELECT count(*) FROM corner.requests q WHERE q.status = 'approved'),
    'running', (SELECT count(*) FROM corner.requests q WHERE q.status IN ('claimed', 'running')),
    'pending', (SELECT count(*) FROM corner.requests q WHERE q.status = 'pending')));
  r := r || jsonb_build_object('access', jsonb_build_object(
    'mode', coalesce((SELECT a.mode FROM corpus.reader_access a WHERE a.id), 'admins'),
    'since', (SELECT a.updated_at FROM corpus.reader_access a WHERE a.id),
    'readers_listed', (SELECT count(*) FROM corpus.readers),
    'roles', coalesce((SELECT jsonb_object_agg(x.role, x.n) FROM (
        SELECT ur.role::text AS role, count(*) AS n FROM public.user_roles ur GROUP BY ur.role::text) x), '{}'::jsonb)));
  IF to_regclass('public.srangam_ai_usage') IS NOT NULL THEN
    r := r || jsonb_build_object(
      'ai_7d', coalesce((SELECT jsonb_agg(jsonb_build_object('provider', x.provider, 'model', x.model, 'ok', x.ok,
                                                             'calls', x.calls, 'last_call', x.last_call)
                                          ORDER BY x.calls DESC, x.provider, x.model)
                         FROM (SELECT u.provider, u.model, u.ok, count(*) AS calls, max(u.created_at) AS last_call
                               FROM public.srangam_ai_usage u WHERE u.created_at > now() - interval '7 days'
                               GROUP BY u.provider, u.model, u.ok) x), '[]'::jsonb),
      'ai_functions_7d', coalesce((SELECT jsonb_object_agg(x.function_name, x.calls)
                                   FROM (SELECT u.function_name, count(*) AS calls FROM public.srangam_ai_usage u
                                         WHERE u.created_at > now() - interval '7 days' GROUP BY u.function_name) x),
                                  '{}'::jsonb));
  END IF;
  RETURN QUERY SELECT r;
END $$;

COMMENT ON FUNCTION public.corpus_admin_status() IS
  'C30_ADMIN_STATUS_2026_11_19, C30B_ADMIN_STATUS_STATIC_2026_11_20, C30C_ADMIN_STATUS_FINDINGS_2026_12_11: the desk and the site at a glance (the mirror, the indexes, our findings, the desk worker, who may read, the AI calls); read-only; the super admin only.';

DO $$
DECLARE f text := 'public.corpus_admin_status()';
BEGIN
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', f);
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN EXECUTE format('REVOKE ALL ON FUNCTION %s FROM anon', f); END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM authenticated', f);
    EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO authenticated', f);
  END IF;
END $$;

COMMIT;

-- A1 (after): C30c in place, still no command built at run time, the super admin's check first, the same grants.
-- Expected: true, false, true, true, true, false, true.
SELECT to_regprocedure('public.corpus_admin_status()') IS NOT NULL AS c30,
       (SELECT position('EXECUTE' IN p.prosrc) > 0 FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS builds_commands,
       (SELECT position('PERFORM rbac._require_super();' IN p.prosrc) BETWEEN 1 AND 400 FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS super_admin_first,
       (SELECT position('C30C_ADMIN_STATUS_FINDINGS_2026_12_11' IN p.prosrc) > 0 FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS c30c,
       (SELECT p.prosecdef AND p.provolatile = 's' FROM pg_catalog.pg_proc p
        WHERE p.oid = to_regprocedure('public.corpus_admin_status()')) AS definer_and_stable,
       has_function_privilege('anon', 'public.corpus_admin_status()', 'EXECUTE') AS anon_calls,
       has_function_privilege('authenticated', 'public.corpus_admin_status()', 'EXECUTE') AS signed_in_calls;

-- A2 (after; read-only): what /admin/desk-site will show under "Our findings", counted here as the function counts
-- them (the editor is not the super admin, so the function itself refuses it here: 42501). The same numbers as C31's
-- A2 summed: approved = its findings, citations = its citations, dynasties = its rows with findings.
SELECT coalesce(sum(v.n), 0) AS approved, count(*) AS dynasties,
       coalesce(sum((SELECT count(*) FROM jsonb_array_elements(v.findings) f,
                     jsonb_array_elements(CASE WHEN jsonb_typeof(f -> 'cites') = 'array'
                                               THEN f -> 'cites' ELSE '[]'::jsonb END) c)), 0) AS citations,
       coalesce(jsonb_object_agg(v.key, v.n), '{}'::jsonb) AS by_dynasty, max(v.synced_at) AS last_changed
FROM (SELECT x.key, x.synced_at, x.findings,
             CASE WHEN jsonb_typeof(x.findings) = 'array' THEN jsonb_array_length(x.findings) ELSE 0 END AS n
      FROM corpus.index_vamsas x) v
WHERE v.n > 0;
