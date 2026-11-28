import { Activity, FileText, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Link, Outlet, useOutletContext, useParams } from "react-router";

import { Can } from "../../auth/AuthContext";
import { Button, Card, EmptyState, Loading, Notice, StatusBadge } from "../../components";
import { TopBarActions } from "../../layout/AppShell";
import { useDocuments, useProposalJobs } from "../documents/api";
import { ProcessingDetails } from "../documents/ProcessingDetails";
import { ReprocessDialog } from "./ReprocessDialog";
import { useProposal, type Proposal } from "./api";

export function ProposalWorkspace() {
  const { proposalId = "" } = useParams();
  const jobs = useProposalJobs(proposalId);
  const running = !!jobs.data?.jobs.some((j) => j.status === "queued" || j.status === "running");
  const q = useProposal(proposalId, running);
  const docs = useDocuments(proposalId, running);
  const [details, setDetails] = useState(false);
  const [reprocess, setReprocess] = useState(false);
  if (q.error) return <Notice tone="danger">Couldn't open this proposal: {q.error.message} <Link to="/proposals">Back to proposals</Link></Notice>;
  if (!q.data) return <Loading>Loading proposal…</Loading>;
  const p = q.data;
  const active = jobs.data?.jobs.filter((j) => j.status === "running") ?? [];
  const noText = docs.data?.filter((d) => d.text_status === "no_text") ?? [];
  return (
    <>
      <TopBarActions>
        <StatusBadge status={p.status} />
        <Button size="sm" onClick={() => setDetails(true)}><Activity aria-hidden /> Processing details</Button>
        <Can permission="proposal.manage">
          <Button size="sm" onClick={() => setReprocess(true)} disabled={!docs.data?.length}><RefreshCw aria-hidden /> Reprocess</Button>
        </Can>
      </TopBarActions>
      {running && (
        <Notice tone="info"><strong>Processing in the background.</strong> {active.length ? `${active.length} step${active.length === 1 ? "" : "s"} running` : "Steps queued"} — you can keep working.{" "}
          <Button variant="link" onClick={() => setDetails(true)}>See progress</Button></Notice>
      )}
      {noText.map((d) => (
        <Notice key={d.id}><strong>{d.label} has no extractable text</strong> (possibly scanned). OCR is not supported;
          the other documents continue processing. Upload a text-based copy if you have one.</Notice>
      ))}
      <Outlet context={p} />
      <ProcessingDetails proposalId={p.id} open={details} onOpenChange={setDetails} />
      <ReprocessDialog proposalId={p.id} open={reprocess} onOpenChange={setReprocess} />
    </>
  );
}

const PHASE: Record<string, string> = {
  qa: "Q&A arrives in phase 7.",
  "case-studies": "Case study matching arrives in phase 9.",
};

export function WorkspaceTabPlaceholder({ tab }: { tab: keyof typeof PHASE }) {
  const p = useOutletContext<Proposal>();
  return (
    <Card>
      <EmptyState icon={<FileText />} title="Not built yet">
        {PHASE[tab]} Proposal “{p.name}” is saved and ready for documents.
      </EmptyState>
    </Card>
  );
}
