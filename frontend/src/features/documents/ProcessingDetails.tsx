import { Button, Dialog, DialogActions, EmptyState, JobSteps } from "../../components";
import { useAuth } from "../../auth/AuthContext";
import { useRunExtraction, type SectionName } from "../extracted/api";
import { EXTRACT_STEPS, STEP_LABEL, stepsFor, useDocuments, useProposalJobs, useReprocess, type DocStep } from "./api";

/** Processing details (FR-4, style guide p.3): step status, progress, failure reason and retry per document. */
export function ProcessingDetails({ proposalId, open, onOpenChange }: { proposalId: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const jobs = useProposalJobs(proposalId);
  const docs = useDocuments(proposalId, false);
  const reprocess = useReprocess(proposalId);
  const extract = useRunExtraction(proposalId);
  const { can } = useAuth();
  const extractJobs = EXTRACT_STEPS.map(([step, section, label]) => {
    const j = jobs.data?.jobs.find((x) => x.target_id === proposalId && x.step === step);
    return j && { id: j.id, label, status: j.status, progress: j.progress, message: j.message, error: j.error, section };
  }).filter((x): x is NonNullable<typeof x> => !!x);
  return (
    <Dialog wide open={open} onOpenChange={onOpenChange} title="Processing details"
      description="Each step runs in the background and can be retried on its own. Your edits are never changed by reprocessing.">
      {!docs.data?.length && <EmptyState title="Nothing processed yet">Upload documents on the Documents tab to start.</EmptyState>}
      {docs.data?.map((d) => (
        <section key={d.id} className="proc-doc">
          <h3>{d.label} · {d.filename}</h3>
          <JobSteps steps={stepsFor(jobs.data?.jobs, d.id).map((j) => ({
            id: j.id, label: STEP_LABEL[j.step ?? ""] ?? j.step ?? "", status: j.status, progress: j.progress,
            message: j.message, error: j.error,
          }))} onRetry={can("proposal.manage") ? (s) => {
            const step = stepsFor(jobs.data?.jobs, d.id).find((j) => j.id === s.id)?.step as DocStep | undefined;
            if (step) reprocess.mutate({ start_step: step, document_ids: [d.id] });
          } : undefined} />
        </section>
      ))}
      {extractJobs.length > 0 && (
        <section className="proc-doc">
          <h3>Extraction (whole proposal)</h3>
          <JobSteps steps={extractJobs} onRetry={can("proposal.manage") ? (s) => {
            const sec = extractJobs.find((j) => j.id === s.id)?.section as SectionName | undefined;
            if (sec) extract.mutate([sec]);
          } : undefined} />
        </section>
      )}
      <DialogActions><Button onClick={() => onOpenChange(false)}>Close</Button></DialogActions>
    </Dialog>
  );
}
