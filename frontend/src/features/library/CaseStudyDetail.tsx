import { Archive, ArrowLeft, Building2, CheckCircle2, Download, Eye, FileText, Layers, Pencil, RotateCcw, ScrollText, Trophy } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import {
  Badge, Button, Card, Checkbox, Dialog, DialogActions, Disclosure, Field, Input, Loading, Notice, StatusBadge, Textarea, useToast,
} from "../../components";
import { TopBarActions } from "../../layout/AppShell";
import { useDepartments } from "../setup/api";
import { useOpenViewer } from "../viewer/ViewerContext";
import { downloadOriginal, useCaseStudy, useCaseStudyPages, useLibraryActions, type CardUpdate, type CaseStudy } from "./api";

/** Case study detail (spec §12.5, FR-41, FR-45): the card (Practice edits it), the original file and its text by page. */
export function CaseStudyDetail() {
  const { caseStudyId = "" } = useParams();
  const q = useCaseStudy(caseStudyId);
  const pages = useCaseStudyPages(caseStudyId);
  const act = useLibraryActions();
  const { can } = useAuth();
  const open = useOpenViewer();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  if (q.error) return <Notice tone="danger">{q.error.message} <Link to="/library/cases">Back to the library</Link></Notice>;
  if (!q.data) return <Loading>Loading case study…</Loading>;
  const cs = q.data;
  const card = cs.card;
  const manage = can("library.manage");
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const edited = (f: string) => cs.edited_fields.includes(f) && <Badge tone="info">Edited</Badge>;
  return (
    <>
      <TopBarActions>
        <Button size="sm" onClick={() => open({ documentId: cs.id, pdfUrl: `/api/v1/case-studies/${cs.id}/pdf`, page: 1, label: "CS", filename: cs.filename })}>
          <Eye aria-hidden /> View PDF</Button>
        <Button size="sm" onClick={() => downloadOriginal(cs).catch(onError)}><Download aria-hidden /> Original</Button>
        {manage && card && <Button size="sm" onClick={() => setEditing(true)}><Pencil aria-hidden /> Edit card</Button>}
        {manage && cs.status === "active" && <Button size="sm" onClick={() => act.archive.mutate(cs.id, { onSuccess: () => toast("Archived; it no longer appears in matching."), onError })}><Archive aria-hidden /> Archive</Button>}
        {manage && cs.status === "archived" && <Button size="sm" onClick={() => act.activate.mutate(cs.id, { onError })}><RotateCcw aria-hidden /> Restore</Button>}
      </TopBarActions>
      <p><Link to="/library/cases" className="back-link"><ArrowLeft aria-hidden /> All case studies</Link></p>
      {cs.status === "review" && (
        <Notice tone="info"><strong>Needs review.</strong> {cs.review_reason === "multiple_case_studies"
          ? "This file seems to describe more than one engagement (FR-43). Split it into separate files and re-upload, or keep it as one."
          : "Check the card before it's used."}{" "}
          {manage && <Button size="sm" variant="primary" onClick={() => act.activate.mutate(cs.id, { onSuccess: () => toast("Marked active."), onError })}><CheckCircle2 aria-hidden /> Keep as one case study</Button>}
        </Notice>
      )}
      {cs.status === "archived" && <Notice><strong>Archived.</strong> It's kept in the library but not used for matching.</Notice>}

      <div className="cs-head">
        <h1>{cs.title} {edited("title")}</h1>
        <span className="badge-group">
          <StatusBadge status={cs.status} />
          {cs.client_confidential && <Badge tone="warning">Confidential client</Badge>}
          {cs.departments.map((d) => <span key={d.id} className="badge badge-outline">{d.name}</span>)}
          {cs.departments_edited && <Badge tone="info">Practices edited</Badge>}
        </span>
        <small className="muted">{cs.filename} · {cs.page_count ?? "?"} pages{cs.batch_id && <> · <Link to={`/library/batches/${cs.batch_id}`}>upload batch</Link></>}</small>
      </div>

      {!card ? <Notice>The card isn't built yet.</Notice> : (
        <>
          <div className="grid-2">
            <Card icon={<Building2 />} title="Client and engagement">
              <dl className="cs-facts">
                <Fact label="Client">{card.client_display_name ?? "—"} {edited("client_display_name")}</Fact>
                <Fact label="Confidential">{card.client_confidential ? "Yes — don't name the client externally" : "No"} {edited("client_confidential")}</Fact>
                <Fact label="Industry">{card.industry ?? "—"} {edited("industry")}</Fact>
                <Fact label="Region / country">{[card.region, card.country].filter(Boolean).join(" · ") || "—"} {edited("region")}{edited("country")}</Fact>
                <Fact label="Year">{card.year ?? "—"} {edited("year")}</Fact>
                <Fact label="Duration">{card.duration_months ? `${card.duration_months} months` : "—"}</Fact>
                <Fact label="Team size">{card.team_size ?? "—"}</Fact>
              </dl>
            </Card>
            <Card icon={<Layers />} title="Technologies and scale">
              {card.technologies?.length ? <span className="badge-group">{card.technologies.map((t) => <Badge key={t} tone="info">{t}</Badge>)}</span> : <p className="muted">No technologies listed.</p>}
              {Object.keys(card.scale ?? {}).length > 0 && (
                <dl className="cs-facts cs-scale">
                  {Object.entries(card.scale ?? {}).map(([k, v]) => <Fact key={k} label={k}>{v}</Fact>)}
                </dl>
              )}
            </Card>
          </div>
          <Card icon={<FileText />} title="Scope" description="What was delivered">{edited("scope_summary")}<p className="cs-text">{card.scope_summary}</p></Card>
          <Card icon={<Trophy />} title="Outcomes" description="Results and benefits as stated">
            {card.outcomes?.length ? <ul className="cs-outcomes">{card.outcomes.map((o, i) => <li key={i}>{o}</li>)}</ul> : <p className="muted">No outcomes stated.</p>}
          </Card>
        </>
      )}
      <Card icon={<ScrollText />} title="Text by page" description="As read from the file (no OCR)">
        {pages.isLoading && <Loading />}
        {(pages.data ?? []).map((p) => (
          <Disclosure key={p.page_no} summary={<>Page {p.page_no} <small className="muted">· {p.text.split("\n").find((l) => l.trim())?.slice(0, 80) ?? "(no text)"}</small></>}>
            <pre className="cs-page">{p.text || "(no text on this page)"}</pre>
          </Disclosure>
        ))}
      </Card>
      {editing && card && <CardDialog cs={cs} onClose={() => setEditing(false)} />}
    </>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="vfield"><dt className="vlabel">{label}</dt><dd className="vvalue">{children}</dd></div>;
}

const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);

function CardDialog({ cs, onClose }: { cs: CaseStudy; onClose: () => void }) {
  const act = useLibraryActions();
  const depts = useDepartments();
  const toast = useToast();
  const c = cs.card!;
  const [v, setV] = useState({
    title: c.title, client_display_name: c.client_display_name ?? "", client_confidential: c.client_confidential, industry: c.industry ?? "",
    region: c.region ?? "", country: c.country ?? "", year: c.year ? String(c.year) : "", team_size: c.team_size ? String(c.team_size) : "",
    duration_months: c.duration_months ? String(c.duration_months) : "", technologies: (c.technologies ?? []).join("\n"), scope_summary: c.scope_summary,
    outcomes: (c.outcomes ?? []).join("\n"), scale: Object.entries(c.scale ?? {}).map(([k, x]) => `${k}: ${x}`).join("\n"),
  });
  const [deptIds, setDeptIds] = useState<string[]>(cs.departments.map((d) => d.id));
  const set = (k: keyof typeof v, x: string | boolean) => setV((s) => ({ ...s, [k]: x }));
  const num = (x: string) => (x.trim() ? Number(x) : null);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body: CardUpdate = {
      title: v.title, client_display_name: v.client_display_name || null, client_confidential: v.client_confidential, industry: v.industry || null,
      region: v.region || null, country: v.country || null, year: num(v.year), team_size: num(v.team_size), duration_months: num(v.duration_months),
      technologies: lines(v.technologies), scope_summary: v.scope_summary, outcomes: lines(v.outcomes),
      scale: Object.fromEntries(lines(v.scale).map((l) => l.split(/:\s*/, 2)).filter((p) => p.length === 2 && p[0] && p[1]).map(([k, x]) => [k, x])),
      department_ids: deptIds,
    };
    act.editCard.mutate({ id: cs.id, body }, { onSuccess: () => { toast("Card saved. Your edits are kept if the card is rebuilt."); onClose(); }, onError: (err) => toast(err.message, { tone: "danger" }) });
  };
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title="Edit case study card" description="Your edits are kept over the AI card. One item per line for lists; “name: value” for scale.">
      <form onSubmit={submit} className="item-form">
        <Field label="Title" htmlFor="c-title"><Input id="c-title" value={v.title} onChange={(e) => set("title", e.target.value)} required /></Field>
        <Field label="Client (as it may be shown)" htmlFor="c-client"><Input id="c-client" value={v.client_display_name} onChange={(e) => set("client_display_name", e.target.value)} /></Field>
        <Checkbox label="Confidential client (don't name externally)" checked={v.client_confidential} onChange={(e) => set("client_confidential", e.target.checked)} />
        <Field label="Industry" htmlFor="c-ind"><Input id="c-ind" value={v.industry} onChange={(e) => set("industry", e.target.value)} /></Field>
        <Field label="Region" htmlFor="c-reg"><Input id="c-reg" value={v.region} onChange={(e) => set("region", e.target.value)} /></Field>
        <Field label="Country" htmlFor="c-cty"><Input id="c-cty" value={v.country} onChange={(e) => set("country", e.target.value)} /></Field>
        <Field label="Year" htmlFor="c-year"><Input id="c-year" type="number" value={v.year} onChange={(e) => set("year", e.target.value)} /></Field>
        <Field label="Duration (months)" htmlFor="c-dur"><Input id="c-dur" type="number" value={v.duration_months} onChange={(e) => set("duration_months", e.target.value)} /></Field>
        <Field label="Team size" htmlFor="c-team"><Input id="c-team" type="number" value={v.team_size} onChange={(e) => set("team_size", e.target.value)} /></Field>
        <fieldset className="cs-depts">
          <legend>Practices</legend>
          {(depts.data ?? []).filter((d) => d.type === "practice" && (d.active || deptIds.includes(d.id))).map((d) => (
            <Checkbox key={d.id} label={d.name} checked={deptIds.includes(d.id)}
              onChange={(e) => setDeptIds((s) => (e.target.checked ? [...s, d.id] : s.filter((x) => x !== d.id)))} />
          ))}
        </fieldset>
        <Field label="Technologies" htmlFor="c-tech" hint="One per line."><Textarea id="c-tech" value={v.technologies} onChange={(e) => set("technologies", e.target.value)} /></Field>
        <Field label="Scale" htmlFor="c-scale" hint="e.g. users: 25,000"><Textarea id="c-scale" value={v.scale} onChange={(e) => set("scale", e.target.value)} /></Field>
        <Field label="Scope summary" htmlFor="c-scope"><Textarea id="c-scope" value={v.scope_summary} onChange={(e) => set("scope_summary", e.target.value)} required /></Field>
        <Field label="Outcomes" htmlFor="c-out" hint="One per line."><Textarea id="c-out" value={v.outcomes} onChange={(e) => set("outcomes", e.target.value)} /></Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={act.editCard.isPending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
