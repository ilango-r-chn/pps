import { Award, BookOpen, Check, ListChecks, Pencil, RotateCcw, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { Link, useOutletContext } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import {
  Badge, Button, Card, Checkbox, CitationChip, Dialog, DialogActions, EmptyState, Loading, Meter, Notice, ProgressBar, Segmented,
  StatusBadge, useToast,
} from "../../components";
import { useSection, useSectionActions, type ItemLike } from "../extracted/api";
import type { Proposal } from "../proposals/api";
import { relativeTime } from "../proposals/format";
import { useOpenViewer } from "../viewer/ViewerContext";
import { useMatchActions, useMatches, type Match } from "./api";
import "./matching.css";

type View = "suggested" | "mapped" | "dismissed" | "all";
const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Case Studies (spec §12.2, FR-46 to FR-49): the Scope screen's in-scope items with their coverage, and the ranked
 *  case studies with covered requirements, evidence, rationale and card facts; Map / Dismiss persist across re-runs. */
export function CaseStudiesScreen() {
  const p = useOutletContext<Proposal>();
  const q = useMatches(p.id);
  const act = useMatchActions(p.id);
  const { can } = useAuth();
  const toast = useToast();
  const [view, setView] = useState<View>("suggested");
  const [req, setReq] = useState<string | null>(null);
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  if (q.error) return <Notice tone="danger">{q.error.message}</Notice>;
  if (!q.data) return <Loading>Loading matches…</Loading>;
  const d = q.data;
  const running = d.run?.status === "queued" || d.run?.status === "running";
  const counts = { suggested: d.matches.filter((m) => m.status === "suggested").length, mapped: d.matches.filter((m) => m.status === "mapped").length,
                   dismissed: d.matches.filter((m) => m.status === "dismissed").length };
  const shown = d.matches.filter((m) => (view === "all" || m.status === view) && (!req || m.requirements.some((r) => r.requirement_key === req && r.covered)));
  const reqText = d.requirements.find((r) => r.key === req)?.text;
  return (
    <>
      <div className="match-bar">
        <div>
          {running ? <><strong>Matching…</strong> <span className="muted">{d.run?.message ?? "Searching the library"}</span><ProgressBar value={d.run?.progress ?? 0} label="Matching progress" /></>
            : d.matched_at ? <span className="muted">Matched {relativeTime(d.matched_at)} against {d.library_size} active case stud{d.library_size === 1 ? "y" : "ies"}.</span>
            : <span className="muted">Not matched yet.</span>}
          {d.run?.status === "failed" && <div className="text-danger">Last run failed: {d.run.error}</div>}
        </div>
        {can("matches.manage") && <Button size="sm" variant="primary" disabled={running || act.run.isPending}
          onClick={() => act.run.mutate(undefined, { onSuccess: () => toast("Matching started."), onError })}><RotateCcw aria-hidden /> Re-run matching</Button>}
      </div>
      <div className="match-layout">
        <RequirementsPanel proposalId={p.id} requirements={d.requirements} selected={req} onSelect={(k) => setReq(k === req ? null : k)} />
        <div>
          <Card icon={<Award />} title="Relevant case studies" description={reqText ? `Covering: ${reqText}` : "Ranked by requirement coverage, evidence strength and fit"} flush
            actions={req && <Button size="sm" onClick={() => setReq(null)}><X aria-hidden /> Clear requirement</Button>}>
            <div className="list-toolbar">
              <Segmented<View> label="Show" value={view} onChange={setView} options={[
                { value: "suggested", label: "Suggested", count: counts.suggested }, { value: "mapped", label: "Mapped", count: counts.mapped },
                { value: "dismissed", label: "Dismissed", count: counts.dismissed }, { value: "all", label: "All", count: d.matches.length },
              ]} />
            </div>
            {d.library_size === 0 ? (
              <EmptyState icon={<BookOpen />} title="The library is empty">Practice uploads case studies in the <Link to="/library/cases">case study library</Link>; then run matching.</EmptyState>
            ) : !d.requirements.length ? (
              <EmptyState icon={<ListChecks />} title="No in-scope items">Matching uses the Scope screen's in-scope items. <Link to={`/proposals/${p.id}/scope`}>Open Scope</Link>.</EmptyState>
            ) : shown.length === 0 ? (
              <EmptyState icon={<Award />} title={d.matches.length ? "Nothing here" : "No matches yet"}>{d.matches.length ? "Try another filter." : "Run matching to rank the library against this RFP's scope."}</EmptyState>
            ) : <div className="match-list">{shown.map((m) => <MatchCard key={m.id} m={m} proposalId={p.id} highlight={req} />)}</div>}
          </Card>
        </div>
      </div>
    </>
  );
}

function RequirementsPanel({ proposalId, requirements, selected, onSelect }: {
  proposalId: string; requirements: { key: string; text: string; must_have: boolean; covering: number; best: number }[];
  selected: string | null; onSelect: (k: string) => void;
}) {
  const scope = useSection(proposalId, "requirements");
  const actions = useSectionActions(proposalId, "requirements");
  const { can } = useAuth();
  const toast = useToast();
  const items = (scope.data?.data.items ?? []) as ItemLike[];
  const toggle = (key: string, on: boolean) => {
    const it = items.find((x) => x.item_key === key);
    if (!it) return;
    // A scope item's content fields (spec §4.4); keys, citations and alternatives are managed by the server.
    const item = { text: it.text, technologies: it.technologies ?? [], must_have: on };
    actions.saveItem.mutate({ listPath: "items", itemKey: key, item }, {
      onSuccess: () => toast(on ? "Marked must-have; re-run matching to update the ranking." : "No longer must-have."),
      onError: (e) => toast(e.message, { tone: "danger" }),
    });
  };
  const covered = requirements.filter((r) => r.covering > 0).length;
  return (
    <Card icon={<ListChecks />} title="Scope requirements" description={`${covered} of ${requirements.length} covered by a case study`} flush
      actions={<Link className="btn btn-sm" to={`/proposals/${proposalId}/scope`}><Pencil aria-hidden /> Edit on Scope</Link>}>
      <ul className="req-list">
        {requirements.map((r) => (
          <li key={r.key} className={"req-item" + (selected === r.key ? " is-selected" : "")}>
            <button type="button" className="req-main" onClick={() => onSelect(r.key)} aria-pressed={selected === r.key}>
              <span className="req-text">{r.text}</span>
              <span className="badge-group">
                {r.covering > 0 ? <StatusBadge status="ok" label={`${r.covering} case stud${r.covering === 1 ? "y" : "ies"} · best ${pct(r.best)}`} />
                  : <StatusBadge status="attention" label="Not covered" />}
              </span>
            </button>
            <Checkbox label="Must-have" checked={r.must_have} disabled={!can("requirements.edit") || actions.saveItem.isPending}
              onChange={(e) => toggle(r.key, e.target.checked)} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

function MatchCard({ m, proposalId, highlight }: { m: Match; proposalId: string; highlight: string | null }) {
  const act = useMatchActions(proposalId);
  const { can } = useAuth();
  const open = useOpenViewer();
  const toast = useToast();
  const [mapping, setMapping] = useState(false);
  const covered = m.requirements.filter((r) => r.covered);
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const evidence = covered.filter((r) => !highlight || r.requirement_key === highlight).slice(0, 3);
  return (
    <article className={`match-card is-${m.status}`}>
      <div className="match-head">
        <div className="match-title">
          <Link to={`/library/cases/${m.case_study_id}`} className="proposal-name">{m.title}</Link>
          <span className="badge-group">
            {m.is_new && <Badge tone="info">New</Badge>}
            {m.status === "mapped" && <StatusBadge status="mapped" label={`Mapped${m.status_by_name ? ` by ${m.status_by_name}` : ""}`} />}
            {m.status === "dismissed" && <StatusBadge status="dismissed" />}
            {m.client_confidential && <Badge tone="warning">Confidential client</Badge>}
          </span>
          <small className="muted">{[m.client_confidential ? null : m.client_display_name, m.industry, m.country ?? m.region, m.year].filter(Boolean).join(" · ") || m.filename}</small>
        </div>
        <div className="match-score">
          <strong>{pct(m.score)}</strong><small className="muted">relevance</small>
          <Meter value={m.score} max={1} label={`Relevance ${pct(m.score)}`} tone={m.score >= 0.5 ? "ok" : "accent"} />
        </div>
      </div>
      <div className="match-facts">
        <span>Coverage <strong>{pct(m.coverage)}</strong></span><span>Evidence strength <strong>{pct(m.strength)}</strong></span><span>Fit <strong>{pct(m.metadata_boost)}</strong></span>
      </div>
      {m.rationale && <p className="match-rationale"><Sparkles aria-hidden /> {m.rationale}</p>}
      {covered.length > 0 ? (
        <div className="match-covers">
          <small className="muted">Covers {covered.length} requirement{covered.length === 1 ? "" : "s"}:</small>
          <span className="badge-group">{covered.map((r) => (
            <span key={r.requirement_key} className={"badge badge-outline cover-chip" + (r.requirement_key === highlight ? " is-hl" : "") +
              (m.mapped_requirement_keys.includes(r.requirement_key) ? " is-mapped" : "")} title={r.requirement_text}>
              {r.requirement_text.length > 60 ? r.requirement_text.slice(0, 58) + "…" : r.requirement_text} · {pct(r.score)}</span>
          ))}</span>
        </div>
      ) : <p className="muted">No requirement clearly covered{m.status !== "suggested" ? " in this run" : ""}.</p>}
      {evidence.length > 0 && (
        <ul className="match-evidence">
          {evidence.map((r) => r.evidence.slice(0, 1).map((e) => (
            <li key={`${r.requirement_key}-${e.chunk_id}`}>
              <q>{e.snippet.length > 260 ? e.snippet.slice(0, 258) + "…" : e.snippet}</q>
              {e.page && <CitationChip citation={{ docLabel: "CS", page: e.page, quote: e.snippet.slice(0, 120), verified: true }}
                onOpen={() => open({ documentId: m.case_study_id, pdfUrl: `/api/v1/case-studies/${m.case_study_id}/pdf`, page: e.page ?? 1, label: "CS", filename: m.filename })} />}
              {e.element_type === "card" && <Badge>From the card</Badge>}
            </li>
          )))}
        </ul>
      )}
      {m.technologies.length > 0 && <small className="muted match-tech">{m.technologies.slice(0, 8).join(" · ")}</small>}
      {can("matches.manage") && (
        <div className="row match-actions">
          {m.status !== "mapped" && <Button size="sm" variant="primary" onClick={() => setMapping(true)}><Check aria-hidden /> Map</Button>}
          {m.status === "mapped" && <Button size="sm" onClick={() => setMapping(true)}><Pencil aria-hidden /> Mapped requirements</Button>}
          {m.status !== "dismissed" && <Button size="sm" onClick={() => act.update.mutate({ id: m.id, body: { status: "dismissed" } }, { onError })}><X aria-hidden /> Dismiss</Button>}
          {m.status !== "suggested" && <Button size="sm" variant="ghost" onClick={() => act.update.mutate({ id: m.id, body: { status: "suggested" } }, { onError })}>Undo</Button>}
        </div>
      )}
      {mapping && <MapDialog m={m} onClose={() => setMapping(false)} onSave={(keys) => act.update.mutate(
        { id: m.id, body: { status: "mapped", mapped_requirement_keys: keys } },
        { onSuccess: () => { toast("Mapped to the proposal."); setMapping(false); }, onError })} pending={act.update.isPending} />}
    </article>
  );
}

function MapDialog({ m, onSave, onClose, pending }: { m: Match; onSave: (keys: string[]) => void; onClose: () => void; pending: boolean }) {
  const [keys, setKeys] = useState<string[]>(m.mapped_requirement_keys.length ? m.mapped_requirement_keys : m.requirements.filter((r) => r.covered).map((r) => r.requirement_key));
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title={`Map “${m.title}”`}
      description="Use this case study in the proposal. Optionally tick the requirements it supports (covered ones are pre-ticked).">
      <ul className="map-list">
        {m.requirements.map((r) => (
          <li key={r.requirement_key}>
            <Checkbox label={<>{r.requirement_text} <small className="muted">· {pct(r.score)}</small></>} checked={keys.includes(r.requirement_key)}
              onChange={(e) => setKeys((s) => (e.target.checked ? [...s, r.requirement_key] : s.filter((x) => x !== r.requirement_key)))} />
          </li>
        ))}
        {m.requirements.length === 0 && <li className="muted">No requirement evidence in this run; it's mapped to the proposal as a whole.</li>}
      </ul>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={pending} onClick={() => onSave(keys)}><Check aria-hidden /> Map</Button>
      </DialogActions>
    </Dialog>
  );
}
