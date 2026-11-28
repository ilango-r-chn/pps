import {
  Award, Briefcase, CircleCheck, ClipboardCheck, FileCheck2, Handshake, Landmark, Search, Users, Wallet,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { useOutletContext } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import { Badge, Card, Meter, Segmented, StatusBadge, useToast } from "../../components";
import type { Proposal } from "../proposals/api";
import { pqCounts, usePqMet, useSavePqMet, useSection, type ItemLike } from "./api";
import { CitedField, GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt } from "./components";
import { APPLIES, ELIG } from "./labels";

const CATEGORY_ICON: Record<string, ReactNode> = {
  legal: <Landmark aria-hidden />, financial: <Wallet aria-hidden />, experience: <Briefcase aria-hidden />,
  certification: <Award aria-hidden />, personnel: <Users aria-hidden />, other: <FileCheck2 aria-hidden />,
};
type Filter = "all" | "mandatory" | "open" | "met";

/** Eligibility (spec §12.2; D19): met counts, consortium, then the criteria with Met ticks, filters and search. */
export function EligibilityScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "eligibility");
  const pq = usePqMet(p.id);
  const save = useSavePqMet(p.id);
  const { can } = useAuth();
  const toast = useToast();
  const [view, setView] = useState<Filter>("all");
  const [text, setText] = useState("");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const met = pq.data?.met ?? {};
  const criteria = (q.data.data.criteria ?? []) as ItemLike[];
  const n = pqCounts(criteria, met);
  const editable = can("eligibility.edit");
  const isMet = (c: ItemLike) => !!met[String(c.item_key)];
  const needle = text.trim().toLowerCase();
  const filter = (c: ItemLike) =>
    (view === "all" || (view === "mandatory" && c.mandatory !== false) || (view === "open" && !isMet(c)) || (view === "met" && isMet(c)))
    && (!needle || [c.criterion, c.threshold, ...((c.evidence as string[]) ?? [])].join(" ").toLowerCase().includes(needle));
  const toggle = (key: string, on: boolean) => save.mutate({ [key]: on }, { onError: (e) => toast(e.message, { tone: "danger" }) });
  const allMandatory = n.mandatory > 0 && n.mandatoryMet === n.mandatory;

  return (
    <SectionProvider proposalId={p.id} section="eligibility" view={q.data}>
      <RunBanner section="eligibility" />
      <div className="elig-top">
        <Card icon={<ClipboardCheck />} title="Mandatory criteria met">
          <div className="kpi"><strong>{n.mandatoryMet}</strong><span> of {n.mandatory}</span></div>
          <Meter label="Mandatory criteria met" value={n.mandatoryMet} max={n.mandatory} tone={allMandatory ? "ok" : "warn"} />
          <small className="muted">{allMandatory ? "All mandatory criteria met" : `${n.mandatory - n.mandatoryMet} still to meet`}</small>
        </Card>
        <Card icon={<CircleCheck />} title="All criteria met">
          <div className="kpi"><strong>{n.met}</strong><span> of {n.total}</span></div>
          <Meter label="All criteria met" value={n.met} max={n.total} />
          <small className="muted">{n.total - n.mandatory} optional</small>
        </Card>
        <GroupCard group="consortium" icon={<Handshake />} title="Consortium">
          <CitedField label="Allowed" path="consortium_allowed" group="consortium" kind="bool" />
          <CitedField label="Conditions" path="consortium_conditions" group="consortium" kind="textarea" />
        </GroupCard>
      </div>

      <GroupCard group="criteria" icon={<ClipboardCheck />} title="Eligibility and pre-qualification criteria"
        description="Tick Met for each criterion the bidder meets. Your team's assessment; it feeds the Overview score card.">
        <div className="toolbar">
          <Segmented<Filter> label="Show criteria" value={view} onChange={setView} options={[
            { value: "all", label: "All", count: n.total },
            { value: "mandatory", label: "Mandatory", count: n.mandatory },
            { value: "open", label: "Not met", count: n.total - n.met },
            { value: "met", label: "Met", count: n.met },
          ]} />
          <span className="spacer" />
          <label className="search-box"><Search aria-hidden />
            <input type="search" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search criteria"
              placeholder="Search criteria, thresholds, evidence" />
          </label>
        </div>
        <ItemTable path="criteria" group="criteria" noun="criterion" filter={filter}
          rowClass={(c) => (isMet(c) ? "is-selected" : undefined)} columns={[
          { label: "Met", inSummary: false, render: (it) => (
            <input type="checkbox" className="met-check" checked={isMet(it)} disabled={!editable}
              aria-label={`Met: ${String(it.criterion).slice(0, 80)}`}
              onChange={(e) => toggle(String(it.item_key), e.target.checked)} />
          ) },
          { label: "Criterion", render: (it) => (
            <div className="crit">
              <span className="badge-group">
                <Badge tone="info">{CATEGORY_ICON[String(it.category)] ?? CATEGORY_ICON.other}{fmt(it.category, ELIG)}</Badge>
                {it.mandatory === false ? <span className="badge badge-outline">Optional</span> : <Badge>Mandatory</Badge>}
                {isMet(it) && <StatusBadge status="ok" label="Met" />}
              </span>
              <span className="cell-wrap">{String(it.criterion)}</span>
              {it.threshold ? <span className="crit-threshold"><strong>Threshold: </strong>{String(it.threshold)}</span> : null}
            </div>
          ) },
          { label: "Evidence to submit", render: (it) => <Evidence items={(it.evidence as string[]) ?? []} /> },
          { label: "Applies to", render: (it) => fmt(it.applies_to, APPLIES) },
        ]} fields={[
          { name: "category", label: "Category", type: "select", options: ELIG, required: true },
          { name: "applies_to", label: "Applies to", type: "select", options: APPLIES },
          { name: "criterion", label: "Criterion", type: "textarea", required: true },
          { name: "threshold", label: "Threshold" }, { name: "evidence", label: "Evidence to submit", type: "list" },
          { name: "mandatory", label: "Mandatory", type: "bool" },
        ]} />
      </GroupCard>
    </SectionProvider>
  );
}

function Evidence({ items }: { items: string[] }) {
  const [all, setAll] = useState(false);
  if (!items.length) return <span className="muted">—</span>;
  return (
    <ul className="evidence">
      {(all ? items : items.slice(0, 2)).map((e, i) => <li key={i}><FileCheck2 aria-hidden /><span>{e}</span></li>)}
      {items.length > 2 && (
        <li><button type="button" className="btn btn-link" onClick={() => setAll(!all)}>{all ? "Show less" : `+${items.length - 2} more`}</button></li>
      )}
    </ul>
  );
}
