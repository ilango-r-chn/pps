import { Building2, Gauge, Send, ShieldCheck, Target } from "lucide-react";
import { Link, useOutletContext } from "react-router";

import { StatusBadge, Tracker } from "../../components";
import type { Proposal } from "../proposals/api";
import { pqCounts, usePqMet, useSection, type ItemLike } from "./api";
import { CitedField, GroupCard, RunBanner, SectionProvider, SectionState } from "./components";
import { ProposalDepartmentsCard } from "../proposals/ProposalDepartments";
import { ScoreSummary } from "./EvaluationScreen";
import { KeyDates } from "./KeyDates";

/**
 * Overview (spec §12.2; reference overview()): the key facts at a glance. A full-width key dates bar on top, then
 * client, score card, submission and POC/demo, bid security, departments and team.
 * Evaluation, Timelines and Key Considerations have their own screens.
 */
export function OverviewScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "overview");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  return (
    <SectionProvider proposalId={p.id} section="overview" view={q.data}>
      <RunBanner section="overview" />
      <KeyDates />
      <div className="grid-2">
        <GroupCard group="client" icon={<Building2 />} description="Who is buying" title="Client">
          <CitedField label="Client name" path="client.name" group="client" />
          <CitedField label="Issuing authority" path="client.authority" group="client" />
          <CitedField label="Industry" path="client.industry" group="client" />
          <CitedField label="Country" path="client.country" group="client" />
        </GroupCard>
        <GroupCard group="evaluation" icon={<Gauge />} description="Technical score and qualification" title="Score"
          actions={<Link className="btn btn-sm" to={`/proposals/${p.id}/evaluation`}>Estimate score</Link>}>
          <ScoreSummary proposalId={p.id} data={q.data.data} />
          <QualificationSummary proposalId={p.id} />
        </GroupCard>
      </div>

      <div className="grid-2">
        <GroupCard group="submission_mode" icon={<Send />} description="How to bid, and what to show" title="Submission">
          <CitedField label="Mode of submission" path="submission_mode" group="submission_mode" kind="textarea" />
          <CitedField label="POC or demo required" path="poc_demo.required" group="poc_demo" kind="bool" />
          <CitedField label="POC or demo details" path="poc_demo.details" group="poc_demo" kind="textarea" />
        </GroupCard>
        <GroupCard group="bid_security" icon={<ShieldCheck />} description="EMD and performance guarantee" title="Bid security">
          <CitedField label="EMD amount" path="bid_security.emd_amount" group="bid_security" />
          <CitedField label="EMD form" path="bid_security.emd_form" group="bid_security" />
          <CitedField label="EMD exemption" path="bid_security.emd_exemption" group="bid_security" />
          <CitedField label="Performance guarantee" path="bid_security.performance_guarantee" group="bid_security" />
          <CitedField label="Performance guarantee validity" path="bid_security.performance_guarantee_validity" group="bid_security" />
        </GroupCard>
      </div>

      <ProposalDepartmentsCard proposalId={p.id} />
    </SectionProvider>
  );
}

/** Pre-qualification on the score card: criteria marked met on the Eligibility screen (by hand). */
function QualificationSummary({ proposalId }: { proposalId: string }) {
  const el = useSection(proposalId, "eligibility");
  const pq = usePqMet(proposalId);
  const criteria = (el.data?.data.criteria ?? []) as ItemLike[];
  const met = pq.data?.met ?? {};
  const n = pqCounts(criteria, met);
  return (
    <div className="score-qual">
      <div className="row between"><strong className="score-qual-title"><Target aria-hidden /> Qualification criteria</strong>
        <Link to={`/proposals/${proposalId}/eligibility`}><small>Mark criteria met</small></Link></div>
      {!el.data?.run.extracted_at ? <p><small className="muted">Appears after eligibility extraction.</small></p> : (
        <>
          <div className="score-qual-counts">
            <span><strong>{n.mandatoryMet}</strong> of {n.mandatory} mandatory met</span>
            <span><strong>{n.met}</strong> of {n.total} met</span>
            {n.mandatory > 0 && <StatusBadge status={n.mandatoryMet === n.mandatory ? "ok" : "attention"}
              label={n.mandatoryMet === n.mandatory ? "All mandatory met" : `${n.mandatory - n.mandatoryMet} not yet met`} />}
          </div>
          <Tracker label={`${n.met} of ${n.total} criteria met`} items={criteria.map((c) => {
            const on = !!met[String(c.item_key)];
            return { key: String(c.item_key), state: on ? "on" : c.mandatory !== false ? "todo" : "off",
              title: `${on ? "Met" : "Not met"}${c.mandatory === false ? " (optional)" : ""}: ${String(c.criterion).slice(0, 90)}` };
          })} />
        </>
      )}
    </div>
  );
}
