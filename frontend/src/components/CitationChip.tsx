import { FileText } from "lucide-react";

import { StatusBadge } from "./StatusBadge";

export interface CitationLike {
  docLabel: string;      // "D1", "CS2"
  page: number;
  quote?: string;
  verified?: boolean;
}

/**
 * Document + page chip attached to every AI-produced fact (style guide p.5 "Citation pattern").
 * Clicking opens the canonical PDF at the page with the quote highlighted. Unverified citations
 * carry a dashed border and a "Verify" badge (never colour alone).
 */
export function CitationChip({ citation, onOpen }: { citation: CitationLike; onOpen?: (c: CitationLike) => void }) {
  const { docLabel, page, quote, verified = true } = citation;
  return (
    <>
      <button type="button" className={"cite" + (verified ? "" : " cite-unverified")} title={quote ? `“${quote}”` : undefined}
        aria-label={`Open ${docLabel} page ${page}${verified ? "" : " (unverified citation)"}`} onClick={() => onOpen?.(citation)}>
        <FileText aria-hidden />{docLabel} · p. {page}
      </button>
      {!verified && <StatusBadge status="verify" />}
    </>
  );
}

export function CitationList({ citations, onOpen }: { citations: CitationLike[]; onOpen?: (c: CitationLike) => void }) {
  return <span className="badge-group">{citations.map((c, i) => <CitationChip key={i} citation={c} onOpen={onOpen} />)}</span>;
}
