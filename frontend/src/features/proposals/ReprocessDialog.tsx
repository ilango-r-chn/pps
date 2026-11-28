import { useState } from "react";

import { Button, Dialog, DialogActions, Field, Notice, Select, useToast } from "../../components";
import { STEP_LABEL, useReprocess, type DocStep } from "../documents/api";
import { useRunExtraction } from "../extracted/api";

const OPTIONS: { step: DocStep | "extract"; help: string }[] = [
  { step: "extract", help: "Re-extract all extracted screens from the current documents (~40 min on the laptop model). Your edits are kept." },
  { step: "convert", help: "Everything again from the original files." },
  { step: "parse", help: "Re-read pages and structure, then re-split and re-index." },
  { step: "chunk", help: "Re-split passages from the saved structure (fast), then re-index." },
  { step: "index", help: "Wait for search indexing to finish again." },
  { step: "classify", help: "Re-suggest document kinds (kinds set by a user are kept)." },
];

/** Reprocess (FR-5, NFR-6): steps are idempotent; user edits are never touched. */
export function ReprocessDialog({ proposalId, open, onOpenChange }: { proposalId: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const [step, setStep] = useState<DocStep | "extract">("extract");
  const reprocess = useReprocess(proposalId);
  const extract = useRunExtraction(proposalId);
  const toast = useToast();
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Reprocess documents"
      description="Re-runs processing for all documents of this proposal from the chosen step. Your edits are kept.">
      <Field label="Start from" htmlFor="rp-step" hint={OPTIONS.find((o) => o.step === step)?.help}>
        <Select id="rp-step" value={step} onChange={(e) => setStep(e.target.value as DocStep | "extract")}>
          {OPTIONS.map((o) => <option key={o.step} value={o.step}>{o.step === "extract" ? "Extraction only" : STEP_LABEL[o.step]}</option>)}
        </Select>
      </Field>
      {(reprocess.error || extract.error) && <Notice tone="danger">{(reprocess.error ?? extract.error)?.message}</Notice>}
      <DialogActions>
        <Button onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button variant="primary" disabled={reprocess.isPending || extract.isPending} onClick={() => step === "extract"
          ? extract.mutate(undefined, { onSuccess: (r) => { toast(`Extraction queued for ${r.sections_queued.length} sections`); onOpenChange(false); } })
          : reprocess.mutate({ start_step: step }, {
            onSuccess: (r) => { toast(`Reprocessing ${r.documents_queued} document${r.documents_queued === 1 ? "" : "s"}`); onOpenChange(false); },
          })}>Reprocess</Button>
      </DialogActions>
    </Dialog>
  );
}
