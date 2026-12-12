/**
 * A text's credit - WITNESS_RELEASE_2026_12_11 (the desk's docs/cloud/C32_WITNESS_CREDIT.sql).
 *
 * An e-text witness (a GRETIL text, coded <scan>__w_<site>) is shown on the site with its credit: the Sanskrit's
 * source and its address, the data entry's credit, the licence and the licence's address (GRETIL: CC BY-NC-SA 4.0).
 * The desk sends it as the text's `credit` (corpus.docs.credit); the pages read it only through src/lib
 * (corpusMirror.loadMirrorCredits), so the offline app can give the same rows from its own store and share the
 * components. Pure functions: nothing here fetches.
 */
export interface TextCredit {
  kind: string;
  label: string;
  of?: string;
  site?: string;
  source: string;
  url?: string;
  credit?: string;
  licence: string;
  licence_url?: string;
  note?: string;
}

/** A row of corpus_reader_credits (or of the offline store): the credit as stored, checked by parseCredit. */
export interface CreditRow {
  doc_code: string;
  credit: unknown;
}

const FIELDS = ['kind', 'label', 'of', 'site', 'source', 'url', 'credit', 'licence', 'licence_url', 'note'] as const;
const MAX_CHARS = 600;

/** A witness's code: <scan>__w_<site>. */
export function isWitnessCode(code: string | null | undefined): boolean {
  return /__w_[a-z0-9]+$/i.test(code ?? '');
}

/** An https address safe for an href, else null (the text is then shown without a link). */
export function safeHttps(u: string | null | undefined): string | null {
  return u && /^https:\/\/[^\s"'<>]+$/.test(u) ? u : null;
}

/** The stored credit, checked: an object with a source and a licence (strings, trimmed, bounded); else null. */
export function parseCredit(raw: unknown): TextCredit | null {
  let o: unknown = raw;
  if (typeof raw === 'string') {
    try {
      o = JSON.parse(raw);
    } catch {
      return null;
    }
  }
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  const out: Record<string, string> = {};
  for (const k of FIELDS) {
    const v = (o as Record<string, unknown>)[k];
    if (typeof v === 'string' && v.trim()) out[k] = v.trim().slice(0, MAX_CHARS);
  }
  if (!out.source || !out.licence) return null;
  out.kind = out.kind || 'etext-witness';
  out.label = out.label || (/gretil/i.test(`${out.source} ${out.url ?? ''}`) ? 'GRETIL e-text' : 'E-text');
  return out as unknown as TextCredit;
}

/** doc_code -> its credit, from the rows of corpus_reader_credits; a row without a usable credit is left out. */
export function creditsByDoc(rows: CreditRow[] | null | undefined): Map<string, TextCredit> {
  const m = new Map<string, TextCredit>();
  for (const r of rows ?? []) {
    const c = r && typeof r.doc_code === 'string' ? parseCredit(r.credit) : null;
    if (c) m.set(r.doc_code, c);
  }
  return m;
}

/** A share-alike licence (CC BY-SA, BY-NC-SA): the English made from the text goes out on the same terms. */
export function isShareAlike(licence: string | null | undefined): boolean {
  return /\bBY(?:-NC)?-SA\b/i.test(licence ?? '');
}
