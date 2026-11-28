import {
  Ban, Banknote, Clock, Coins, Download, FileBarChart, FileText, Gauge, ListChecks, Percent, Receipt, Scale, ShieldAlert, Table2,
} from "lucide-react";
import { Link, useOutletContext } from "react-router";

import { Can } from "../../auth/AuthContext";
import { Badge, Button, Card, Notice, useToast } from "../../components";
import type { Proposal } from "../proposals/api";
import { exportPricing, useSection, type ItemLike } from "./api";
import { CitedField, Cites, GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt } from "./components";
import { DELIVERY, MODE, PENALTY, PHASE, RATE_UNIT } from "./labels";

const useProposal = () => useOutletContext<Proposal>();

/* ------------------------------------------------------------------ Scope (spec §12.2, section `requirements`) */

export function ScopeScreen() {
  const p = useProposal();
  const q = useSection(p.id, "requirements");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const d = q.data.data;
  return (
    <SectionProvider proposalId={p.id} section="requirements" view={q.data}>
      <RunBanner section="requirements" />
      <GroupCard group="summary" icon={<FileText />} title="Scope summary">
        <CitedField label="Summary" path="summary" group="summary" kind="textarea" />
        {(d.industry || d.region) && <p><small className="muted">{[d.industry, d.region].filter(Boolean).join(" · ")}</small></p>}
      </GroupCard>
      <GroupCard group="items" icon={<ListChecks />} description="What the bidder must deliver" title="In scope">
        <ItemTable path="items" group="items" noun="scope item" columns={[
          { label: "Scope item", render: (it) => <span className="cell-wrap">{String(it.text)}</span> },
          { label: "Service category", render: (it) => (it.service_category ? <Badge tone="info">{String(it.service_category)}</Badge> : "—") },
          { label: "Technologies", render: (it) => fmt(it.technologies) },
          { label: "Must-have", render: (it) => (it.must_have ? <Badge tone="warning">Must-have</Badge> : "—") },
        ]} fields={[
          { name: "text", label: "Scope item (≤ 40 words)", type: "textarea", required: true },
          { name: "service_category", label: "Service category" }, { name: "technologies", label: "Technologies", type: "list" },
          { name: "must_have", label: "Must-have", type: "bool" },
        ]} empty="No scope items found. Add them here; case-study matching uses this list." />
        <p><small className="muted">These items drive case-study matching on the Case Studies screen.</small></p>
      </GroupCard>
      <GroupCard group="out_of_scope" icon={<Ban />} description="Exclusions" title="Out of scope">
        <ItemTable path="out_of_scope" group="out_of_scope" noun="exclusion" columns={[
          { label: "Exclusion", render: (it) => <span className="cell-wrap">{String(it.text)}</span> },
        ]} fields={[{ name: "text", label: "Exclusion", type: "textarea", required: true }]}
          empty="No exclusions stated in the RFP." />
      </GroupCard>
    </SectionProvider>
  );
}

/* ------------------------------------------------------------------ Eligibility (spec §4.7) */

/* ------------------------------------------------------------------ Pricing (spec §12.2; reference pricing()) */

export function PricingScreen() {
  const p = useProposal();
  const q = useSection(p.id, "pricing");
  const toast = useToast();
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const totals = Object.entries(q.data.computed ?? {}).filter(([k]) => k.startsWith("payment_total:"));
  return (
    <SectionProvider proposalId={p.id} section="pricing" view={q.data}>
      <div className="row between">
        <RunBanner section="pricing" />
        <Can permission="pricing.edit">
          <Button onClick={() => exportPricing(p.id).catch((e: Error) => toast(e.message, { tone: "danger" }))}>
            <Download aria-hidden /> Export to Excel
          </Button>
        </Can>
      </div>
      <p className="muted">Extracted commercial requirements · not a costing tool.</p>
      <GroupCard group="rate_cards" icon={<Coins />} description="Roles and items to quote a rate for" title="Rate cards requested">
        <CitedField label="Rate cards requested" path="rate_cards_requested" group="rate_cards" kind="bool" />
        <ItemTable path="rate_card_items" group="rate_cards" noun="rate card line" columns={[
          { label: "Role", render: (it) => <strong>{String(it.role)}</strong> },
          { label: "Experience", render: (it) => fmt(it.experience_band) },
          { label: "Delivery", render: (it) => fmt(it.delivery_model, DELIVERY) },
          { label: "Location", render: (it) => fmt(it.location) },
          { label: "Unit", render: (it) => fmt(it.unit, RATE_UNIT) },
          { label: "Period", render: (it) => fmt(it.period) },
          { label: "Qty", render: (it) => fmt(it.quantity), className: "num" },
        ]} fields={[
          { name: "role", label: "Role / skill", required: true }, { name: "experience_band", label: "Experience" },
          { name: "delivery_model", label: "Delivery model", type: "select", options: DELIVERY },
          { name: "location", label: "Location" }, { name: "unit", label: "Unit", type: "select", options: RATE_UNIT },
          { name: "period", label: "Period" }, { name: "quantity", label: "Quantity", type: "number" },
          { name: "notes", label: "Notes", type: "textarea" },
        ]} />
      </GroupCard>
      <GroupCard group="payment_milestones" icon={<Banknote />} description="When the client pays, and how much" title="Payment milestones">
        {totals.map(([k, v]) => Math.abs(v - 100) > 0.01 && (
          <Notice key={k}><strong>{PHASE[k.split(":")[1]] ?? k.split(":")[1]} total: {fmt(v)}%</strong> · does not sum to 100%. Review the source.</Notice>
        ))}
        <ItemTable path="payment_milestones" group="payment_milestones" noun="payment milestone" columns={[
          { label: "Milestone", render: (it) => <strong>{String(it.name)}</strong> },
          { label: "Phase", render: (it) => fmt(it.phase, PHASE) },
          { label: "Trigger", render: (it) => <span className="cell-wrap">{fmt(it.trigger)}</span> },
          { label: "%", render: (it) => (it.percentage === null || it.percentage === undefined ? "—" : `${fmt(it.percentage)}%`), className: "num" },
          { label: "Due", render: (it) => fmt(it.due) },
        ]} fields={[
          { name: "name", label: "Milestone", required: true },
          { name: "phase", label: "Phase", type: "select", options: { implementation: "Implementation", om: "O&M", other: "Other" }, required: true },
          { name: "percentage", label: "Percentage", type: "number" }, { name: "due", label: "Due" },
          { name: "trigger", label: "Trigger / deliverable", type: "textarea" },
        ]} />
        {totals.length > 0 && (
          <p className="totals"><small className="muted">Totals: {totals.map(([k, v]) => `${PHASE[k.split(":")[1]] ?? k.split(":")[1]} ${fmt(v)}%`).join(" · ")}</small></p>
        )}
      </GroupCard>
      <GroupCard group="pricing_templates" icon={<Table2 />} description="Price formats to fill in, from the RFP" title="Pricing templates">
        <ItemTable path="pricing_templates" group="pricing_templates" noun="template" columns={[
          { label: "Template", render: (it) => <strong>{String(it.title)}</strong> },
          { label: "Pages", render: (it) => (it.page_start ? `${it.page_start}${it.page_end !== it.page_start ? `–${it.page_end}` : ""}` : "—") },
          { label: "Instructions", render: (it) => <span className="cell-wrap">{fmt(it.instructions)}</span> },
          { label: "Tables", render: (it) => fmt((it.table_chunk_ids as string[] | undefined)?.length ?? 0), className: "num" },
        ]} fields={[
          { name: "title", label: "Title", required: true }, { name: "instructions", label: "Filling instructions", type: "textarea" },
          { name: "page_start", label: "First page", type: "int" }, { name: "page_end", label: "Last page", type: "int" },
        ]} empty="No pricing templates found." />
        <p><small className="muted">Templates are copied from the RFP tables, not regenerated. Open the source chip for the original; Export to Excel reproduces each table on its own sheet.</small></p>
      </GroupCard>
      <GroupCard group="commercial_terms" icon={<Receipt />} description="Currency, validity, taxes, escalation" title="Commercial terms">
        <div className="grid-2">
          <div>
            <CitedField label="Currency" path="commercial_terms.currency" group="commercial_terms" />
            <CitedField label="Price validity" path="commercial_terms.price_validity" group="commercial_terms" />
            <CitedField label="Taxes" path="commercial_terms.taxes" group="commercial_terms" kind="textarea" />
          </div>
          <div>
            <CitedField label="Price escalation" path="commercial_terms.escalation" group="commercial_terms" kind="textarea" />
            <CitedField label="Payment terms" path="commercial_terms.payment_terms" group="commercial_terms" kind="textarea" />
          </div>
        </div>
      </GroupCard>
    </SectionProvider>
  );
}

/* ------------------------------------------------------------------ Penalties (spec §4.8) */

export function PenaltiesScreen() {
  const p = useProposal();
  const q = useSection(p.id, "penalties");
  const slas = useSection(p.id, "slas");
  const credits = ((slas.data?.data.service_levels ?? []) as ItemLike[]).filter((s) => s.penalty);
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  return (
    <SectionProvider proposalId={p.id} section="penalties" view={q.data}>
      <RunBanner section="penalties" />
      <GroupCard group="caps" icon={<ShieldAlert />} title="Caps and termination">
        <div className="grid-2">
          <CitedField label="Overall cap" path="overall_cap" group="caps" kind="textarea" />
          <CitedField label="Termination threshold" path="termination_threshold" group="caps" kind="textarea" />
        </div>
      </GroupCard>
      <GroupCard group="items" icon={<Scale />} title="Penalties, liquidated damages and SLA credits">
        <ItemTable path="items" group="items" noun="penalty" columns={[
          { label: "Type", render: (it) => <Badge tone={it.type === "liquidated_damages" ? "warning" : "info"}>{fmt(it.type, PENALTY)}</Badge> },
          { label: "Penalty", render: (it) => <><strong>{String(it.name)}</strong><small className="muted cell-wrap">{fmt(it.trigger)}</small></> },
          { label: "Amount / rate", render: (it) => <span className="cell-wrap">{fmt(it.amount)}</span> },
          { label: "Cap", render: (it) => <span className="cell-wrap">{fmt(it.cap)}</span> },
          { label: "Phase", render: (it) => fmt(it.phase, PHASE) },
        ]} fields={[
          { name: "type", label: "Type", type: "select", options: PENALTY, required: true }, { name: "name", label: "Penalty", required: true },
          { name: "amount", label: "Amount / rate (as written)" }, { name: "cap", label: "Cap" },
          { name: "phase", label: "Phase", type: "select", options: { implementation: "Implementation", om: "O&M", both: "Both" } },
          { name: "trigger", label: "Trigger", type: "textarea" },
        ]} />
      </GroupCard>
      {slas.data && (
        <Card icon={<Percent />} description="From the SLAs screen, read-only" title={`SLA credits and deductions${credits.length ? ` · ${credits.length}` : ""}`}
          actions={<Link className="btn btn-sm" to={`/proposals/${p.id}/slas`}>Open SLAs</Link>}>
          {credits.length === 0 ? <p className="muted">No SLA-linked deductions found{slas.data.run.extracted_at ? "" : " yet (SLAs not extracted)"}.</p> : (
            <SectionProvider proposalId={p.id} section="slas" view={slas.data}>
              <div className="table-scroll">
                <table className="table">
                  <thead><tr><th>Service level</th><th>Target</th><th>Deduction (as written)</th><th>Source</th></tr></thead>
                  <tbody>{credits.map((s) => (
                    <tr key={s.item_key}>
                      <td><strong>{fmt(s.metric)}</strong>{s.service ? <small className="muted">{String(s.service)}</small> : null}</td>
                      <td>{fmt(s.target)}</td><td className="cell-wrap">{fmt(s.penalty)}</td><td><Cites citations={s.citations} /></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <p><small className="muted">Read-only here: edit them on the SLAs screen, where they are extracted with each service level.</small></p>
            </SectionProvider>
          )}
        </Card>
      )}
    </SectionProvider>
  );
}

/* ------------------------------------------------------------------ SLAs (spec §4.9) */

export function SlasScreen() {
  const p = useProposal();
  const q = useSection(p.id, "slas");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const levels = [...((q.data.data.service_levels ?? []) as ItemLike[])];
  return (
    <SectionProvider proposalId={p.id} section="slas" view={q.data}>
      <RunBanner section="slas" />
      <GroupCard group="service_levels" icon={<Gauge />} title={`Service levels${levels.length ? ` · ${levels.length}` : ""}`}>
        <ItemTable path="service_levels" group="service_levels" noun="service level" columns={[
          { label: "Service", render: (it) => <strong>{fmt(it.service)}</strong> },
          { label: "Metric", render: (it) => fmt(it.metric) },
          { label: "Priority", render: (it) => fmt(it.priority) },
          { label: "Target", render: (it) => <span className="cell-wrap">{fmt(it.target)}</span> },
          { label: "Window", render: (it) => fmt(it.measurement_window) },
          { label: "Linked penalty", render: (it) => <span className="cell-wrap">{fmt(it.penalty)}</span> },
        ]} fields={[
          { name: "service", label: "Service / area" }, { name: "metric", label: "Metric", required: true },
          { name: "priority", label: "Priority / severity" }, { name: "target", label: "Target (as written)", required: true },
          { name: "measurement_window", label: "Measurement window" }, { name: "penalty", label: "Linked penalty", type: "textarea" },
        ]} />
      </GroupCard>
      <div className="grid-2">
        <GroupCard group="support_coverage" icon={<Clock />} title="Support hours">
          <ItemTable path="support_coverage" group="support_coverage" noun="support line" columns={[
            { label: "Service", render: (it) => <strong>{String(it.service)}</strong> },
            { label: "Hours", render: (it) => fmt(it.hours) },
            { label: "Mode", render: (it) => fmt(it.mode, MODE) },
            { label: "Holidays", render: (it) => fmt(it.holidays) },
          ]} fields={[
            { name: "service", label: "Service", required: true }, { name: "hours", label: "Hours", required: true },
            { name: "mode", label: "Mode", type: "select", options: MODE }, { name: "holidays", label: "Holidays" },
          ]} />
        </GroupCard>
        <GroupCard group="reporting" icon={<FileBarChart />} title="SLA reporting">
          <CitedField label="Reporting" path="reporting" group="reporting" kind="textarea" />
        </GroupCard>
      </div>
    </SectionProvider>
  );
}

export { Cites };
