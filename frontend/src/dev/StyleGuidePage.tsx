import { FolderKanban, Plus, Upload } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import {
  Badge, Button, Card, Checkbox, CitationChip, CitationList, DataTable, Dialog, DialogActions, Disclosure, Drawer,
  EmptyState, Field, FilterBar, Input, JobSteps, Loading, MetricCard, Notice, PageHeader, ProgressBar, ScoreBar,
  Select, StatusBadge, Table, Tabs, Textarea, Timeline, Tooltip, useToast, ValueField, type CitationLike,
} from "../components";
import "./styleguide.css";

/** Reads a token's computed value so the showcase always shows what tokens.css actually defines. */
function useToken(name: string): string {
  const [v, setV] = useState("");
  useEffect(() => setV(getComputedStyle(document.documentElement).getPropertyValue(name).trim()), [name]);
  return v;
}

function Swatch({ token, name, use }: { token: string; name: string; use: string }) {
  const value = useToken(token);
  return (
    <div className="sg-swatch">
      <div className="sg-swatch-chip" style={{ background: `var(${token})` }} />
      <strong>{name}</strong>
      <small className="muted">{value.toUpperCase()} · <code>{token}</code></small>
      <small className="muted">{use}</small>
    </div>
  );
}

function SpaceRow({ token }: { token: string }) {
  const value = useToken(token);
  return (
    <div className="sg-space">
      <code>{token}</code><span className="sg-space-bar" style={{ width: `var(${token})` }} /><small className="muted">{value}</small>
    </div>
  );
}

function Section({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) {
  return <Card title={title}>{note && <p className="muted">{note}</p>}{children}</Card>;
}

type RateRow = { role: string; experience: string; delivery: string; unit: string; period: string };
const RATE_ROWS: RateRow[] = [
  { role: "Project Manager", experience: "10+ years", delivery: "Onsite", unit: "Month", period: "Years 1–3" },
  { role: "Cloud Engineer", experience: "5+ years", delivery: "Offshore", unit: "Month", period: "Years 1–3" },
  { role: "Service Desk Analyst", experience: "2+ years", delivery: "Offshore", unit: "Month", period: "Years 1–5" },
];

export function StyleGuidePage() {
  const toast = useToast();
  const [dialog, setDialog] = useState(false);
  const [drawer, setDrawer] = useState<CitationLike | null>(null);
  const [q, setQ] = useState("");
  const open = (c: CitationLike) => setDrawer(c);

  return (
    <>
      <PageHeader title="Style guide"
        description="Tokens and base components, for review against style-guide.pdf and the reference screens. Source: style-guide/STYLE_NOTES.md." />

      <Section title="Colour tokens" note="Style guide p.1. Brand blue is for emphasis and progress, never for small white text; action blue is for buttons and links.">
        <div className="sg-grid-3">
          <Swatch token="--color-brand-500" name="Brand blue" use="Accent, selection, progress" />
          <Swatch token="--color-ink-900" name="Near black" use="Navigation, main text" />
          <Swatch token="--color-action-600" name="Action blue" use="Buttons and links" />
          <Swatch token="--color-canvas-50" name="Canvas" use="Page background" />
          <Swatch token="--color-tint-50" name="Blue tint" use="Citation and selection" />
          <Swatch token="--color-border-200" name="Border" use="Dividers and outlines" />
        </div>
        <h3>Supporting and status colours</h3>
        <div className="sg-grid-4">
          <Swatch token="--color-slate-600" name="Muted text" use="Secondary text, labels" />
          <Swatch token="--color-slate-450" name="Control border" use="Inputs and selects (3:1)" />
          <Swatch token="--color-success-700" name="Success" use="Confirmed, ready" />
          <Swatch token="--color-warning-700" name="Warning" use="Verify, attention" />
          <Swatch token="--color-danger-700" name="Danger" use="Failed" />
          <Swatch token="--color-nav-800" name="Nav active" use="Navigation hover/active" />
          <Swatch token="--color-warning-400" name="Notice rule" use="Notice left border" />
          <Swatch token="--color-yellow-200" name="Highlight" use="Quoted text in viewer" />
        </div>
      </Section>

      <Section title="Typography" note="Style guide p.2, compacted per STYLE_NOTES D17: titles start at 20 px. Only dashboard metric cards are larger (30 px). Inter with system sans-serif fallback.">
        <div className="sg-type">
          <small className="muted">Page title 20/26</small><h1>Proposal workspace</h1>
          <small className="muted">Section 16/22</small><h2>Key dates</h2>
          <small className="muted">Card title 14/20</small><h3>Mandatory roles</h3>
          <small className="muted">Body 13/20</small><p>Evidence-backed answers.</p>
          <small className="muted">Metadata 12/16</small><small>D1 / Page 28</small>
        </div>
      </Section>

      <div className="grid-2">
        <Section title="Spacing" note="Style guide p.2: 4, 8, 12, 16, 24, 32, 48 px.">
          {["--space-1", "--space-2", "--space-3", "--space-4", "--space-6", "--space-8", "--space-12"].map((t) => <SpaceRow key={t} token={t} />)}
        </Section>
        <Section title="Layout and shape" note="Navigation 56 px collapsed / 232 px expanded · top bar 40 px · controls 30 px · card padding 16 px · page padding 16 px · card radius 8 px · input radius 7 px · 3 px focus outlines.">
          <div className="sg-shapes">
            <div className="sg-shape sg-r-sm">Badge 4</div>
            <div className="sg-shape sg-r-input">Input 7</div>
            <div className="sg-shape sg-r-md">Card 8</div>
            <div className="sg-shape sg-r-lg">Dialog 12</div>
          </div>
          <p className="muted">Press Tab to see the 3 px brand-blue focus outline:</p>
          <div className="row"><Button>Focusable</Button><Input aria-label="Focusable input" placeholder="Focusable input" /></div>
        </Section>
      </div>

      <Section title="Buttons and citations" note="Style guide p.3: primary, secondary, disabled, citation chip.">
        <div className="toolbar">
          <Button variant="primary">Primary action</Button>
          <Button>Secondary action</Button>
          <Button disabled>Disabled</Button>
          <Button variant="primary"><Plus aria-hidden /> With icon</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="link">Link button</Button>
          <Button variant="danger">Delete</Button>
          <Button size="sm">Small</Button>
        </div>
        <div className="row">
          <CitationChip citation={{ docLabel: "D1", page: 28, quote: "Level 2 and Level 3 services may be delivered offshore" }} onOpen={open} />
          <CitationChip citation={{ docLabel: "D3", page: 2, verified: false }} onOpen={open} />
          <CitationList citations={[{ docLabel: "D1", page: 45 }, { docLabel: "D2", page: 4 }]} onOpen={open} />
        </div>
      </Section>

      <Section title="Status vocabulary" note="Style guide p.3. Colour is always paired with text.">
        <Table head={["Badge", "Meaning"]}>
          {([
            ["confirmed", "Human-reviewed data; ready or successful state."],
            ["verify", "Low confidence, unverified citation or conflict."],
            ["failed", "Processing error; provide reason and retry."],
            ["ai", "Machine-extracted data awaiting human review."],
            ["edited", "Human override; preserve on reprocessing."],
          ] as const).map(([s, m]) => <tr key={s}><td><StatusBadge status={s} /></td><td>{m}</td></tr>)}
        </Table>
        <p className="muted">Other states use the same five tones:</p>
        <div className="badge-group">
          {["draft", "processing", "ready", "attention", "queued", "running", "done", "not_found", "ai_changed", "superseded",
            "answered", "partial", "low_text", "no_text", "duplicate", "version_conflict", "mapped", "dismissed", "new", "confidential"]
            .map((s) => <StatusBadge key={s} status={s} />)}
          <Badge tone="info">IMS</Badge><Badge tone="info">Cloud infrastructure</Badge>
        </div>
      </Section>

      <Section title="Evidence patterns" note="Style guide p.5: citations, human override, addendum precedence, missing values.">
        <div className="grid-2">
          <div>
            <ValueField label="Client name" value="National Digital Authority" citations={<CitationChip citation={{ docLabel: "D1", page: 1 }} onOpen={open} />} />
            <ValueField label="Submission deadline" value="15 Dec 2026" status="confirmed" superseded="10 Dec 2026" supersededBy="addendum D3"
              citations={<CitationChip citation={{ docLabel: "D3", page: 2 }} onOpen={open} />} />
            <ValueField label="Cloud Architect count" value="2" status="edited" aiChanged="1"
              citations={<CitationChip citation={{ docLabel: "D1", page: 46, verified: false }} onOpen={open} />} />
            <ValueField label="Extension option" value={null} />
          </div>
          <div>
            <h3>Key dates</h3>
            <Timeline items={[{ label: "Issued", value: "01 Nov" }, { label: "Pre-bid", value: "20 Nov" },
              { label: "Submission", value: "15 Dec", emphasis: true }, { label: "Award", value: "Not found", missing: true }]} />
            <Notice><strong>Addendum applied.</strong> Submission deadline changed from 10 Dec to 15 Dec 2026.{" "}
              <CitationChip citation={{ docLabel: "D3", page: 2 }} onOpen={open} /> <span className="muted">Original value retained.</span></Notice>
            <Notice tone="danger">D4 has no extractable text (OCR is not supported). Other documents continue processing.</Notice>
            <Notice tone="info">Search is temporarily unavailable. Your edits are saved; results return automatically.</Notice>
            <ScoreBar score={0.88} />
          </div>
        </div>
      </Section>

      <div className="metrics">
        <MetricCard value={4} label="Active proposals" sub="Metric card" />
        <MetricCard value={1} label="Ready" sub="Extraction complete" />
        <MetricCard value={1} label="Processing" sub="Background jobs" />
        <MetricCard value={1} label="Needs attention" sub="Review required" />
      </div>

      <Section title="Tables and filters" note="Reference: proposals list, pricing tables. Sortable headers via TanStack Table.">
        <FilterBar search={q} onSearch={setQ} searchLabel="Search roles" onClear={() => setQ("")}
          actions={<Button>Export to Excel</Button>}>
          <Select aria-label="Delivery model"><option>All delivery models</option><option>Onsite</option><option>Offshore</option></Select>
        </FilterBar>
        <DataTable<RateRow>
          data={RATE_ROWS.filter((r) => r.role.toLowerCase().includes(q.toLowerCase()))}
          initialSort={[{ id: "role", desc: false }]}
          columns={[
            { accessorKey: "role", header: "Role" },
            { accessorKey: "experience", header: "Experience" },
            { accessorKey: "delivery", header: "Delivery" },
            { accessorKey: "unit", header: "Unit" },
            { accessorKey: "period", header: "Period" },
            { id: "source", header: "Source", enableSorting: false, cell: () => <CitationChip citation={{ docLabel: "D2", page: 4 }} onOpen={open} /> },
          ]}
          empty={<EmptyState title="No roles match">Clear the search to see all rate card rows.</EmptyState>}
        />
      </Section>

      <div className="grid-2">
        <Section title="Forms" note="Visible labels, 1 px borders, 7 px corners, errors in plain language.">
          <Field label="Proposal name" htmlFor="sg-name" hint="Shown in the proposals list."><Input id="sg-name" placeholder="e.g. National infrastructure services" /></Field>
          <Field label="Client name" htmlFor="sg-client" error="Enter the client name or leave it empty."><Input id="sg-client" aria-invalid /></Field>
          <Field label="Kind" htmlFor="sg-kind"><Select id="sg-kind"><option>Main RFP</option><option>Annexure</option><option>Addendum / Corrigendum</option></Select></Field>
          <Field label="Answer" htmlFor="sg-answer"><Textarea id="sg-answer" defaultValue="L2 and L3 support may be delivered offshore." /></Field>
          <Checkbox label="Must-have requirement" defaultChecked />
        </Section>
        <Section title="Progress and processing" note="Long-running work shows step status and progress (style guide p.3).">
          <JobSteps onRetry={() => toast("Retry queued")} steps={[
            { id: "1", label: "Convert", status: "done", progress: 100 },
            { id: "2", label: "Parse", status: "running", progress: 62, message: "Page 62 of 100" },
            { id: "3", label: "Extract overview", status: "queued", progress: 0 },
            { id: "4", label: "Extract pricing", status: "failed", progress: 40, error: "The model returned invalid JSON twice. Retry, or check Setup → AI models." },
          ]} />
          <ProgressBar label="Indeterminate" />
          <Loading>Loading proposals…</Loading>
        </Section>
      </div>

      <div className="grid-2">
        <Section title="Overlays" note="Dialog, citation drawer, toast, tooltip.">
          <div className="toolbar">
            <Button variant="primary" onClick={() => setDialog(true)}>Open dialog</Button>
            <Button onClick={() => open({ docLabel: "D1", page: 28, quote: "Level 2 and Level 3 services may be delivered from an approved offshore delivery centre." })}>Open citation drawer</Button>
            <Button onClick={() => toast("Group confirmed")}>Show toast</Button>
            <Button onClick={() => toast("Couldn't save: the server is unavailable. Your change was not lost; try again.", { tone: "danger" })}>Error toast</Button>
            <Tooltip content="Re-runs only the affected steps; your edits are kept."><Button>Hover for tooltip</Button></Tooltip>
          </div>
          <Disclosure summary="1 duplicate removed">Similar intent to the common question “Is offshore delivery allowed?” (similarity 0.91).</Disclosure>
        </Section>
        <Section title="Tabs and empty states">
          <Tabs label="Demo tabs" tabs={[
            { value: "a", label: "Library", content: <EmptyState icon={<FolderKanban />} title="No case studies yet" action={<Button variant="primary"><Upload aria-hidden /> Upload ZIP</Button>}>Practice uploads a zip of case studies; cards are built automatically.</EmptyState> },
            { value: "b", label: "Batches", content: <EmptyState title="No uploads yet">Upload batches and their per-file status appear here.</EmptyState> },
          ]} />
        </Section>
      </div>

      <Dialog open={dialog} onOpenChange={setDialog} title="Edit mandatory role" description="Your edit is kept when extraction re-runs.">
        <Field label="Cloud Architect count" htmlFor="sg-count"><Input id="sg-count" type="number" defaultValue={2} min={1} /></Field>
        <DialogActions><Button onClick={() => setDialog(false)}>Cancel</Button><Button variant="primary" onClick={() => { setDialog(false); toast("Role updated"); }}>Save</Button></DialogActions>
      </Dialog>
      <Drawer open={!!drawer} onOpenChange={(o) => !o && setDrawer(null)} title="Source evidence"
        subtitle={drawer ? `${drawer.docLabel} · Page ${drawer.page}` : undefined}>
        <StatusBadge status={drawer?.verified === false ? "verify" : "confirmed"} label={drawer?.verified === false ? "Unverified quote" : "Verified quote"} />
        <div className="paper">
          <small className="muted">Canonical PDF view (phase 4)</small>
          <h2>Page {drawer?.page}</h2>
          <p>Surrounding page text appears here.</p>
          <p><mark>{drawer?.quote ?? "The quoted text is highlighted."}</mark></p>
        </div>
      </Drawer>
    </>
  );
}
