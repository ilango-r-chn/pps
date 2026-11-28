import { BookmarkPlus, Quote, Search, Sparkles } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router";

import { Can } from "../../auth/AuthContext";
import { Badge, Button, Card, CitationChip, EmptyState, Input, Loading, Notice, Select, StatusBadge } from "../../components";
import { KIND_LABEL, type DocKind } from "../documents/api";
import { useOpenViewer } from "../viewer/ViewerContext";
import { useSearch, type AnswerOut, type CitationOut, type Passage, type SearchResponse } from "./api";
import { SaveKcDialog, type KcDraft } from "./SaveKcDialog";
import "./search.css";

// The API marks highlighted terms with \u0002…\u0003 (search/service.py), never HTML.
// eslint-disable-next-line no-control-regex
const HL = /\u0002(.*?)\u0003/g;
// eslint-disable-next-line no-control-regex
const strip = (s: string) => s.replace(/[\u0002\u0003]/g, "");

/** Highlight fragments come with \u0002…\u0003 markers (not HTML), rendered here as <mark>. */
function Highlighted({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(HL)) {
    parts.push(text.slice(last, m.index), <mark key={m.index}>{m[1]}</mark>);
    last = (m.index ?? 0) + m[0].length;
  }
  parts.push(text.slice(last));
  return <>{parts}</>;
}

const pages = (p: Passage) =>
  p.page_start == null ? "" : p.page_end && p.page_end !== p.page_start ? `pp. ${p.page_start}–${p.page_end}` : `p. ${p.page_start}`;

/**
 * Search (spec §12.2f and §12.4; reference search()): query, Search and Ask, scope and mode badges,
 * evidence-backed answer with Save as Key Consideration, then the retrieved passages.
 * Ask runs passages and answer as two requests, so passages show in ~2 s while the answer is written.
 */
export function SearchPanel({ proposalId, proposalName }: { proposalId?: string; proposalName?: string }) {
  const global = !proposalId;
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [kind, setKind] = useState<DocKind | "">((params.get("kind") as DocKind) ?? "");
  const [mode, setMode] = useState<"passages" | "ask">("passages");
  const passages = useSearch();
  const ask = useSearch();
  const [draft, setDraft] = useState<KcDraft | null>(null);
  const openViewer = useOpenViewer();
  const ran = useRef(false);

  const run = (m: "passages" | "ask", q = query) => {
    const text = q.trim();
    if (text.length < 2) return;
    setMode(m);
    setParams((p) => { p.set("q", text); if (kind) p.set("kind", kind); else p.delete("kind"); return p; }, { replace: true });
    const body = { query: text, scope: global ? "all" : "proposal", proposal_id: proposalId ?? null,
                   filters: { document_kinds: kind ? [kind] : [] } } as const;
    passages.mutate({ ...body, mode: "passages" });
    if (m === "ask") ask.mutate({ ...body, mode: "ask" });
    else ask.reset();
  };

  // Re-run the passages search for a query in the URL (back navigation, shared links). Ask stays a click.
  useEffect(() => {
    if (!ran.current && query.trim().length >= 2) run("passages");
    ran.current = true;
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const onSubmit = (e: FormEvent) => { e.preventDefault(); run("passages"); };
  const openCitation = (c: CitationOut) =>
    openViewer({ documentId: c.document_id, page: c.page, quote: c.quote, label: c.document_label, filename: c.filename });
  const openPassage = (p: Passage) =>
    openViewer({ documentId: p.document_id, page: p.page_start ?? 1, label: p.document_label, filename: p.filename,
                 quote: strip(p.highlights[0] ?? p.text.slice(0, 160)) });

  const saveAnswer = (r: SearchResponse) => setDraft({
    query: r.query, answer: r.answer!.answer, citations: r.answer!.citations,
    proposalNames: Object.fromEntries(r.passages.map((p) => [p.proposal_id, p.proposal_name])),
  });

  return (
    <>
      <Card icon={<Search />} title={global ? "Search all proposals" : "Search this proposal"}>
        <form className="toolbar" onSubmit={onSubmit} role="search">
          <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search query"
            placeholder={global ? "e.g. service desk support hours" : "e.g. penalty for delay in go-live"} />
          <Select value={kind} onChange={(e) => setKind(e.target.value as DocKind | "")} aria-label="Document kind">
            <option value="">All document kinds</option>
            {(Object.keys(KIND_LABEL) as DocKind[]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
          </Select>
          <Button type="submit" disabled={query.trim().length < 2}><Search aria-hidden /> Search</Button>
          <Button variant="primary" onClick={() => run("ask")} disabled={query.trim().length < 2 || ask.isPending}>
            <Sparkles aria-hidden /> Ask
          </Button>
        </form>
        <div className="row">
          <Badge tone="info">{global ? "All proposals" : proposalName ?? "Current proposal"}</Badge>
          <Badge>{mode === "ask" ? "Ask mode" : "Passages"}</Badge>
          {passages.data && <small className="muted">{passages.data.passages.length} passages · {(passages.data.took_ms / 1000).toFixed(1)} s</small>}
        </div>
      </Card>

      {mode === "ask" && (ask.isPending || ask.data || ask.error) && (
        <Card icon={<Sparkles />} description="Answered only from the documents, with citations" title="Evidence-backed answer" actions={ask.data?.answer && ask.data.answer.status !== "not_found" && (
          <Can permission="kc.add">
            <Button variant="primary" onClick={() => saveAnswer(ask.data!)}>
              <BookmarkPlus aria-hidden /> Save as Key Consideration
            </Button>
          </Can>)}>
          {ask.isPending && <Loading>Reading the top passages and writing an answer — about 15–30 seconds on the laptop model…</Loading>}
          {ask.error && <Notice tone="danger">{ask.error.message}</Notice>}
          {ask.data?.answer && <AnswerBody answer={ask.data.answer} onOpen={openCitation} />}
        </Card>
      )}

      <Card icon={<Quote />} title="Retrieved passages">
        {passages.isPending && <Loading>Searching…</Loading>}
        {passages.error && <Notice tone="danger">{passages.error.message}</Notice>}
        {!passages.isPending && !passages.data && !passages.error && (
          <EmptyState icon={<Search />} title="Search the RFP documents">
            Type a question or keywords. <strong>Search</strong> lists matching passages; <strong>Ask</strong> also writes
            an answer from them with page citations, which you can save as a Key Consideration.
          </EmptyState>
        )}
        {passages.data && <PassageList data={passages.data} global={global} onOpen={openPassage} />}
      </Card>

      <SaveKcDialog draft={draft} fixedProposal={proposalId ? { id: proposalId, name: proposalName ?? "" } : undefined}
        onOpenChange={(o) => !o && setDraft(null)} />
    </>
  );
}

function AnswerBody({ answer, onOpen }: { answer: AnswerOut; onOpen: (c: CitationOut) => void }) {
  if (answer.status === "not_found") {
    return <p className="muted"><StatusBadge status="not_found" /> The retrieved passages don't answer this. Try other
      words, or check the passages below.</p>;
  }
  return (
    <>
      {answer.status === "partial" && <p><StatusBadge status="partial" /></p>}
      <p className="answer-text">{answer.answer}</p>
      <div className="badge-group">
        {answer.citations.map((c, i) => (
          <CitationChip key={i} citation={{ docLabel: c.document_label, page: c.page, quote: c.quote, verified: c.verified }}
            onOpen={() => onOpen(c)} />
        ))}
      </div>
      {answer.citations.length === 0 && <Notice>No citation could be attached to this answer — verify it in the passages.</Notice>}
      <small className="muted">Generated by {answer.model_id} from the passages below.</small>
    </>
  );
}

function PassageList({ data, global, onOpen }: { data: SearchResponse; global: boolean; onOpen: (p: Passage) => void }) {
  if (data.passages.length === 0) {
    return <EmptyState icon={<Search />} title="No matching passages">Try different words or remove the document kind filter.</EmptyState>;
  }
  return (
    <ol className="passages">
      {data.passages.map((p) => (
        <li key={p.chunk_id} className="passage">
          <div className="passage-head">
            <h3>{p.heading.split(" > ").slice(-1)[0] || p.filename}</h3>
            <CitationChip citation={{ docLabel: p.document_label, page: p.page_start ?? 1 }} onOpen={() => onOpen(p)} />
          </div>
          <p className="passage-text">
            {p.highlights.length ? p.highlights.map((h, i) => <span key={i}><Highlighted text={h} />{" … "}</span>) : p.text}
          </p>
          <small className="muted">
            {global && <><Link to={`/proposals/${p.proposal_id}/overview`}>{p.proposal_name}</Link> · </>}
            {p.filename} · {KIND_LABEL[p.document_kind]} · {pages(p)}
            {p.heading && p.heading.includes(" > ") && <> · {p.heading.split(" > ").slice(0, -1).join(" › ")}</>}
          </small>
        </li>
      ))}
    </ol>
  );
}
