import { ChevronLeft, ChevronRight, ExternalLink, Minus, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import "react-pdf/dist/esm/Page/AnnotationLayer.css";
import "react-pdf/dist/esm/Page/TextLayer.css";

import { useAuth } from "../../auth/AuthContext";
import { Button, Input, Loading, Notice, StatusBadge } from "../../components";
import { escapeHtml, matchQuote, type QuoteMatch } from "./quoteMatch";
import "./viewer.css";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

export interface ViewerTarget {
  documentId: string;
  page?: number;
  quote?: string | null;
  label?: string;       // D1
  filename?: string;
  pdfUrl?: string;      // another PDF endpoint (e.g. a case study); default: the proposal document's canonical PDF
}

/** Canonical PDF with page navigation and quote highlighting (FR-7, FR-9). */
export function PdfViewer({ target, fullPage = false, onOpenFullPage }: {
  target: ViewerTarget; fullPage?: boolean; onOpenFullPage?: () => void;
}) {
  const [numPages, setNumPages] = useState<number>(0);
  const [page, setPage] = useState(target.page ?? 1);
  const [pageInput, setPageInput] = useState(String(target.page ?? 1));
  const [zoom, setZoom] = useState(1);
  const [width, setWidth] = useState(0);
  const [match, setMatch] = useState<QuoteMatch | null | undefined>(undefined);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => { setPage(target.page ?? 1); setPageInput(String(target.page ?? 1)); }, [target.documentId, target.page]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Wait for the dev identity: on a deep link the first render can precede the user switcher's choice.
  const { userId } = useAuth();
  const file = useMemo(() => (userId ? {
    url: target.pdfUrl ?? `/api/v1/documents/${target.documentId}/pdf`,
    httpHeaders: { "X-User-Id": userId },
  } : null), [target.documentId, target.pdfUrl, userId]);

  const quoteForPage = page === (target.page ?? 1) ? target.quote : null;

  const go = (p: number) => {
    const n = Math.max(1, Math.min(numPages || p, p));
    setPage(n);
    setPageInput(String(n));
    setMatch(undefined);
  };

  const renderText = useCallback(
    ({ str, itemIndex }: { str: string; itemIndex: number }) =>
      match?.items.has(itemIndex) ? `<mark>${escapeHtml(str)}</mark>` : escapeHtml(str),
    [match],
  );

  // Scroll the first highlight into view once the text layer has rendered.
  useEffect(() => {
    if (!match?.items.size) return;
    const t = window.setTimeout(() => box.current?.querySelector("mark")?.scrollIntoView({ block: "center" }), 150);
    return () => window.clearTimeout(t);
  }, [match]);

  return (
    <div className="pdfv">
      <div className="pdfv-toolbar" role="toolbar" aria-label="Document navigation">
        <Button size="sm" onClick={() => go(page - 1)} disabled={page <= 1} aria-label="Previous page"><ChevronLeft aria-hidden /></Button>
        <label className="sr-only" htmlFor="pdfv-page">Page</label>
        <Input id="pdfv-page" value={pageInput} inputMode="numeric"
          onChange={(e) => setPageInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && go(Number(pageInput) || 1)} onBlur={() => go(Number(pageInput) || page)} />
        <span className="muted">of {numPages || "…"}</span>
        <Button size="sm" onClick={() => go(page + 1)} disabled={!!numPages && page >= numPages} aria-label="Next page"><ChevronRight aria-hidden /></Button>
        <Button size="sm" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))} aria-label="Zoom out"><Minus aria-hidden /></Button>
        <span className="muted">{Math.round(zoom * 100)}%</span>
        <Button size="sm" onClick={() => setZoom((z) => Math.min(3, z + 0.25))} aria-label="Zoom in"><Plus aria-hidden /></Button>
        {onOpenFullPage && <Button size="sm" variant="ghost" onClick={onOpenFullPage}><ExternalLink aria-hidden /> Full page</Button>}
      </div>
      {quoteForPage && (
        <div className="pdfv-meta">
          {match === undefined ? <small className="muted">Finding the quoted text…</small>
            : match ? <StatusBadge status={match.exact ? "confirmed" : "verify"} label={match.exact ? "Quote found on this page" : "Partial quote match"} />
              : <StatusBadge status="verify" label="Quote not found on this page" />}
          <small className="muted">“{quoteForPage}”</small>
        </div>
      )}
      <div ref={box} className={"pdfv-canvas" + (fullPage ? " fullpage" : "")}>
        {!file ? <Loading>Loading PDF…</Loading> : <Document file={file} onLoadSuccess={(d) => setNumPages(d.numPages)}
          loading={<Loading>Loading PDF…</Loading>}
          error={<Notice tone="danger">The PDF couldn't be loaded. It may still be converting; try again in a moment.</Notice>}>
          {width > 0 && (
            <Page pageNumber={page} width={Math.max(200, (width - 24) * zoom)} renderAnnotationLayer={false}
              customTextRenderer={renderText}
              onGetTextSuccess={(tc) => setMatch(quoteForPage
                ? matchQuote(tc.items.map((it) => ("str" in it ? it.str : "")), quoteForPage) : null)}
              loading={<Loading>Rendering page {page}…</Loading>} />
          )}
        </Document>}
      </div>
    </div>
  );
}
