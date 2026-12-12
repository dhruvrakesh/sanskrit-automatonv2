## Phase AX - The desk and the site: the genealogies every 2 hours, our findings counted (ADMIN_STATUS_C30C_2026_12_11, 2026-12-11)

Read on 11 Dec ("do all dashboards reflect present state"): /admin/desk-site said the genealogies are "Sent every
night", though the desk's index task sends them every 2 hours, and it did not count our findings on the vamsa page
(Phase AW), though the database holds them (corpus.index_vamsas.findings, C31).

### AX.1 - What changes
- src/pages/admin/DeskSite.tsx: the genealogies' card says "Sent every 2 hours by the desk's index task"; under its
  table, "Our findings": how many a person approved, in how many dynasties, their citations, when a row holding them
  last changed, and the count by dynasty, with a link to the vamsa page. Until C30c is pasted the answer has no
  findings and the card says they are not counted here yet; nothing else changes.
- public.corpus_admin_status() (docs/cloud/C30c_admin_status_findings_2026-12-11.sql in the automaton repo): C30b's
  function as it was (the super admin only, each table read by name, no command built at run time, the same grants),
  scheme admin-status.3, and the key "findings".
- src/__tests__/desk-site.test.tsx: the wording, the count, none yet, not counted yet.

### AX.2 - Not done, named
- The findings' text and sources stay on the vamsa page; the admin page counts them only.

### Invariants added (Phase AX)
74. The admin's status says how often the desk sends what it sends (every 2 hours for the genealogies) and counts our
    approved findings from the database, by name and read-only; what it cannot count yet it says in words.
