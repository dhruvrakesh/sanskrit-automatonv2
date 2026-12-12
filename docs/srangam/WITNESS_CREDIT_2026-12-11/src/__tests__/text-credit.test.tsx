/**
 * WITNESS_RELEASE_2026_12_11 - an e-text witness shows its credit and a "GRETIL e-text" badge (C32). The credit is
 * read through src/lib only (loadMirrorCredits, textCredit.ts); a text that is not a witness is not asked; before
 * C32 the call fails and the reader is as before.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { HelmetProvider } from 'react-helmet-async';

type RpcAnswer = { data: unknown; error: { code?: string; message: string } | null };
type Call = { fn?: string; args?: Record<string, unknown> };
const sb = vi.hoisted(() => ({ byFn: {} as Record<string, RpcAnswer>, calls: [] as Call[] }));
vi.mock('@/integrations/supabase/client', () => ({
  supabase: {
    rpc: (fn: string, args: Record<string, unknown>) => { sb.calls.push({ fn, args }); return Promise.resolve(sb.byFn[fn] ?? { data: [], error: null }); },
    functions: { invoke: () => Promise.resolve({ data: { results: [] }, error: null }) },
  },
}));
vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => ({ user: { id: 'u1' }, isLoading: false }) }));

import { loadMirrorCredits } from '@/lib/corpusMirror';
import { creditsByDoc, isShareAlike, isWitnessCode, parseCredit, safeHttps } from '@/lib/textCredit';
import TextCreditLine from '@/components/corpus/TextCredit';
import CorpusDoc from '@/pages/corpus/CorpusDoc';

const CREDIT = {
  kind: 'etext-witness', label: 'GRETIL e-text', of: 'Astadhyayi', site: 'gretil',
  source: 'GRETIL (Göttingen Register of Electronic Texts in Indian Languages, SUB Göttingen), file sa_pANini-aSTAdhyAyI.htm',
  url: 'https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_pANini-aSTAdhyAyI.htm',
  licence: 'CC BY-NC-SA 4.0', licence_url: 'https://creativecommons.org/licenses/by-nc-sa/4.0/',
};
const DOC = {
  doc_code: 'Astadhyayi__w_gretil', title: 'Astadhyayi (GRETIL)', category: null, passages: 2, english: 2, hindi: 0,
  vectors: 0, stories: 0, published: false, synced_at: null,
};
const row = (ord: number) => ({
  ord, page_no: 1, idx: ord, verse_ref: `1.1.${ord}`, chapter: '1', text_type: 'mula', sanskrit: 'वृद्धिरादैच्',
  iast: null, translation: `Sutra ${ord}. //`, hindi: null, quality_score: null, translation_qa: null, engine: 'claude',
  translated_at: '2026-12-01',
});

function mount(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <HelmetProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/corpus/:docCode" element={<CorpusDoc />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </HelmetProvider>,
  );
}

describe('the credit, as data', () => {
  it('a witness is known by its code', () => {
    expect(isWitnessCode('Astadhyayi__w_gretil')).toBe(true);
    expect(isWitnessCode('jyotish_surya_siddhanta__w_etext')).toBe(true);
    expect(isWitnessCode('Astadhyayi')).toBe(false);
    expect(isWitnessCode(null)).toBe(false);
  });

  it('only a credit with a source and a licence is kept; an address is a link only when it is https', () => {
    expect(parseCredit(CREDIT)?.label).toBe('GRETIL e-text');
    expect(parseCredit(JSON.stringify(CREDIT))?.licence).toBe('CC BY-NC-SA 4.0');
    expect(parseCredit({ source: 'x' })).toBeNull();
    expect(parseCredit('not json')).toBeNull();
    expect(parseCredit([CREDIT])).toBeNull();
    expect(parseCredit({ source: 'Some site', licence: 'CC BY 4.0' })?.label).toBe('E-text');
    expect(safeHttps('javascript:alert(1)')).toBeNull();
    expect(safeHttps('http://gretil.sub.uni-goettingen.de/')).toBeNull();
    expect(safeHttps(CREDIT.url)).toBe(CREDIT.url);
    expect(isShareAlike('CC BY-NC-SA 4.0')).toBe(true);
    expect(isShareAlike('CC BY 4.0')).toBe(false);
  });

  it('rows become a map; a row without a credit is left out', () => {
    const m = creditsByDoc([{ doc_code: 'Astadhyayi__w_gretil', credit: CREDIT }, { doc_code: 'x', credit: null }]);
    expect([...m.keys()]).toEqual(['Astadhyayi__w_gretil']);
  });

  it('one call asks for one text, or for every text', async () => {
    sb.calls = [];
    await loadMirrorCredits('Astadhyayi__w_gretil');
    await loadMirrorCredits(null);
    expect(sb.calls).toEqual([
      { fn: 'corpus_reader_credits', args: { p_doc: 'Astadhyayi__w_gretil' } },
      { fn: 'corpus_reader_credits', args: {} },
    ]);
  });
});

describe('the credit line', () => {
  it('links the source and the licence, and says the English goes on the same terms', () => {
    render(<TextCreditLine credit={parseCredit(CREDIT)!} />);
    expect(screen.getByText('GRETIL e-text')).toBeTruthy();
    expect(screen.getByRole('link', { name: CREDIT.source }).getAttribute('href')).toBe(CREDIT.url);
    const lic = screen.getByRole('link', { name: 'CC BY-NC-SA 4.0' });
    expect(lic.getAttribute('href')).toBe(CREDIT.licence_url);
    expect(lic.getAttribute('rel')).toContain('license');
    expect(screen.getByText(/shared on the same terms \(CC BY-NC-SA 4.0\)/)).toBeTruthy();
  });
});

describe('/corpus/:docCode', () => {
  beforeEach(() => {
    sb.calls = [];
    sb.byFn = {
      corpus_reader_docs: { data: [DOC], error: null },
      corpus_reader_page: { data: [row(1), row(2)], error: null },
    };
    window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
    Element.prototype.scrollIntoView = vi.fn();
  });

  it('a witness shows its credit once C32 is there', async () => {
    sb.byFn.corpus_reader_credits = { data: [{ doc_code: 'Astadhyayi__w_gretil', credit: CREDIT }], error: null };
    mount('/corpus/Astadhyayi__w_gretil');
    expect(await screen.findByText('GRETIL e-text')).toBeTruthy();
    expect(sb.calls.filter((c) => c.fn === 'corpus_reader_credits')).toEqual([
      { fn: 'corpus_reader_credits', args: { p_doc: 'Astadhyayi__w_gretil' } },
    ]);
  });

  it('before C32 the reader is as before', async () => {
    sb.byFn.corpus_reader_credits = { data: null, error: { code: 'PGRST202', message: 'Could not find the function public.corpus_reader_credits' } };
    mount('/corpus/Astadhyayi__w_gretil');
    expect(await screen.findByText('Sutra 2.')).toBeTruthy();
    await waitFor(() => expect(sb.calls.some((c) => c.fn === 'corpus_reader_credits')).toBe(true));
    expect(screen.queryByText('GRETIL e-text')).toBeNull();
  });

  it('a text that is not a witness is not asked', async () => {
    sb.byFn.corpus_reader_docs = { data: [{ ...DOC, doc_code: 'Astadhyayi' }], error: null };
    mount('/corpus/Astadhyayi');
    expect(await screen.findByText('Sutra 1.')).toBeTruthy();
    expect(sb.calls.some((c) => c.fn === 'corpus_reader_credits')).toBe(false);
  });
});
