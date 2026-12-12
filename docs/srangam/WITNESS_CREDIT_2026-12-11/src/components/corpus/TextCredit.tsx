/**
 * A text's credit and its badge - WITNESS_RELEASE_2026_12_11. Wherever an e-text witness (a GRETIL text) is read, a
 * "GRETIL e-text" badge and one line: the Sanskrit's source with its address, the data entry's credit, the licence
 * with its address, what was changed, and the terms of the English made from it. The credit comes from src/lib
 * (textCredit.ts, corpusMirror.loadMirrorCredits); this component only shows it.
 */
import type { ReactNode } from 'react';
import { FileText } from 'lucide-react';
import { isShareAlike, safeHttps, type TextCredit } from '@/lib/textCredit';

const LINK = 'text-burgundy hover:underline';

function Linked({ href, licence = false, children }: { href?: string; licence?: boolean; children: ReactNode }) {
  const u = safeHttps(href);
  if (!u) return <>{children}</>;
  return (
    <a href={u} className={LINK} target="_blank" rel={licence ? 'license noopener noreferrer' : 'noopener noreferrer'}>
      {children}
    </a>
  );
}

export function EtextBadge({ credit }: { credit: TextCredit }) {
  return (
    <span
      className="inline-flex items-center gap-1 rounded border border-burgundy/40 px-1.5 py-0.5 text-[11px] font-medium leading-none text-burgundy"
      title={`${credit.source}; ${credit.licence}`}
      data-badge="etext"
    >
      <FileText className="h-3 w-3" aria-hidden="true" />
      {credit.label}
    </span>
  );
}

export default function TextCreditLine({ credit }: { credit: TextCredit }) {
  return (
    <p className="mt-1.5 flex flex-wrap items-start gap-2 text-xs text-muted-foreground" data-credit="text">
      <EtextBadge credit={credit} />
      <span>
        The Sanskrit: <Linked href={credit.url}>{credit.source}</Linked>
        {credit.credit ? `; ${credit.credit}` : ''}. Licence:{' '}
        <Linked href={credit.licence_url} licence>{credit.licence}</Linked>.
        {credit.note ? ` ${credit.note}.` : ''} Its lines are grouped into passages here
        {isShareAlike(credit.licence)
          ? `; the English made from it is shared on the same terms (${credit.licence}).`
          : '.'}
      </span>
    </p>
  );
}
