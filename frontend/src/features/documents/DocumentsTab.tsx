import { Download, Eye, FileText, Files, RotateCcw, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { useOutletContext } from "react-router";

import { fetchFile } from "../../api/client";
import { Can, useAuth } from "../../auth/AuthContext";
import {
  Badge, Button, Card, Dialog, DialogActions, EmptyState, Loading, Notice, ProgressBar, Select, StatusBadge, Table, Tooltip,
  useToast,
} from "../../components";
import type { Proposal } from "../proposals/api";
import { useOpenViewer } from "../viewer/ViewerContext";
import {
  KIND_LABEL, stepsFor, summarize, useDeleteDocument, useDocuments, useProposalJobs, useReprocess, useSetKind,
  type DocKind, type RfpDocument,
} from "./api";
import "./documents.css";
import { UploadDialog } from "./UploadDialog";

const KINDS = Object.keys(KIND_LABEL) as DocKind[];

/** Documents tab (spec §12.2e; reference docs()): kind, pages, text and parse status, upload, re-classify, viewer. */
export function DocumentsTab() {
  const proposal = useOutletContext<Proposal>();
  const pid = proposal.id;
  const { can, users } = useAuth();
  const nameOf = (id: string) => users.find((u) => u.id === id)?.name ?? id;
  const toast = useToast();
  const openViewer = useOpenViewer();
  const jobs = useProposalJobs(pid);
  const processing = !!jobs.data?.jobs.some((j) => j.status === "queued" || j.status === "running");
  const docs = useDocuments(pid, processing);
  const setKind = useSetKind(pid);
  const del = useDeleteDocument(pid);
  const reprocess = useReprocess(pid);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [toDelete, setToDelete] = useState<RfpDocument | null>(null);

  const failed = docs.data?.filter((d) => d.parse_status === "failed") ?? [];

  return (
    <>
      {failed.map((d) => (
        <Notice key={d.id} tone="danger"><strong>{d.label} couldn't be read:</strong> {d.parse_error}</Notice>
      ))}
      <Card icon={<Files />} description="Uploaded files and their processing status" title="RFP documents" actions={<Can permission="proposal.manage">
        <Button variant="primary" onClick={() => setUploadOpen(true)}><Upload aria-hidden /> Upload documents</Button>
      </Can>}>
        {docs.isLoading && <Loading>Loading documents…</Loading>}
        {docs.error && <Notice tone="danger">Couldn't load documents: {docs.error.message}</Notice>}
        {docs.data?.length === 0 && (
          <EmptyState icon={<FileText />} title="No documents yet"
            action={can("proposal.manage") ? <Button variant="primary" onClick={() => setUploadOpen(true)}>Upload the RFP</Button> : undefined}>
            {can("proposal.manage")
              ? "Upload the main RFP and any annexures, pricing formats, contract or addenda — or one combined PDF."
              : "A Bid Team member uploads the RFP documents; they appear here with their processing status."}
          </EmptyState>
        )}
        {!!docs.data?.length && (
          <Table head={["Document", "Kind", "Pages", "Text", "Processing", ""]}>
            {docs.data.map((d) => {
              const steps = stepsFor(jobs.data?.jobs, d.id);
              const sum = summarize(steps);
              return (
                <tr key={d.id}>
                  <td><strong>{d.label} · {d.filename}</strong>
                    <small className="muted">Uploaded by {nameOf(d.uploaded_by)} · {new Date(d.created_at).toLocaleString()}</small></td>
                  <td>
                    {can("proposal.manage") ? (
                      <Select aria-label={`Kind of ${d.label}`} value={d.kind} disabled={setKind.isPending}
                        onChange={(e) => setKind.mutate({ id: d.id, kind: e.target.value as DocKind },
                          { onSuccess: () => toast(`${d.label} marked as ${KIND_LABEL[e.target.value as DocKind]}`) })}>
                        {KINDS.map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
                      </Select>
                    ) : KIND_LABEL[d.kind]}
                    <br /><small className="muted">{d.kind_source === "ai" ? "Suggested automatically" : "Set by a user"}</small>
                  </td>
                  <td>{d.page_count ?? "—"}</td>
                  <td>{d.text_status ? <StatusBadge status={d.text_status} /> : <Badge>Pending</Badge>}</td>
                  <td className="doc-progress">
                    <StatusBadge status={sum.status} label={sum.status === "done" ? "Searchable" : undefined} />
                    {sum.status !== "done" && <><br /><small className="muted">{sum.label}</small></>}
                    {sum.progress !== null && <ProgressBar value={sum.progress} label={`${d.label} processing`} />}
                  </td>
                  <td>
                    <div className="doc-actions">
                      <Tooltip content="Open in viewer"><Button size="sm" disabled={!d.has_pdf} aria-label={`View ${d.label}`}
                        onClick={() => openViewer({ documentId: d.id, page: 1, label: d.label, filename: d.filename })}><Eye aria-hidden /></Button></Tooltip>
                      <Tooltip content="Download original"><Button size="sm" aria-label={`Download ${d.label}`}
                        onClick={() => fetchFile(`/api/v1/documents/${d.id}/original`, { filename: d.filename }).catch((e) => toast(e.message, { tone: "danger" }))}><Download aria-hidden /></Button></Tooltip>
                      <Can permission="proposal.manage">
                        {sum.status === "failed" && (
                          <Tooltip content="Retry the failed step"><Button size="sm" aria-label={`Retry ${d.label}`}
                            onClick={() => {
                              const f = steps.find((s) => s.status === "failed");
                              if (f?.step) reprocess.mutate({ start_step: f.step as never, document_ids: [d.id] }, { onSuccess: () => toast("Retry queued") });
                            }}><RotateCcw aria-hidden /></Button></Tooltip>
                        )}
                        <Tooltip content="Remove document"><Button size="sm" variant="danger" aria-label={`Remove ${d.label}`}
                          onClick={() => setToDelete(d)}><Trash2 aria-hidden /></Button></Tooltip>
                      </Can>
                    </div>
                  </td>
                </tr>
              );
            })}
          </Table>
        )}
        <p className="muted">Document kind is a label and a hint for extraction, not a separation: all documents are searched together,
          so one combined PDF works as well as separate files. Addenda take precedence over earlier documents.</p>
      </Card>
      <UploadDialog proposalId={pid} open={uploadOpen} onOpenChange={setUploadOpen} />
      <Dialog open={!!toDelete} onOpenChange={(o) => !o && setToDelete(null)} title={`Remove ${toDelete?.label ?? ""}?`}
        description="The file, its pages and its search entries are deleted. Extracted values from other documents and your edits are kept.">
        <p><strong>{toDelete?.filename}</strong></p>
        {del.error && <Notice tone="danger">{del.error.message}</Notice>}
        <DialogActions>
          <Button onClick={() => setToDelete(null)}>Cancel</Button>
          <Button variant="primary" disabled={del.isPending}
            onClick={() => toDelete && del.mutate(toDelete.id, { onSuccess: () => { toast(`${toDelete.label} removed`); setToDelete(null); } })}>
            Remove document
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
