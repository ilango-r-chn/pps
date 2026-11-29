import { ArrowLeft, CheckCircle2, ChevronRight, Copy, FileWarning, GitCompare, Loader, Package, RotateCcw, SkipForward, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import { Button, Card, Dialog, DialogActions, EmptyState, Field, Input, Loading, MetricCard, Notice, StatusBadge, Table, useToast } from "../../components";
import { relativeTime } from "../proposals/format";
import { useBatch, useBatches, useLibraryActions, type Batch } from "./api";

const n = (b: Batch, s: string) => b.counts[s] ?? 0;

/** Upload batches (spec §12.5, FR-39/40): one row per zip with its file counts. */
export function BatchesList() {
  const q = useBatches();
  const navigate = useNavigate();
  if (q.error) return <Notice tone="danger">{q.error.message}</Notice>;
  if (!q.data) return <Loading />;
  return (
    <Card icon={<Package />} title="Upload batches" description="Each zip with per-file results" flush>
      {q.data.length === 0 ? <EmptyState icon={<Package />} title="No uploads yet">Practice uploads a zip of case studies with Upload ZIP (top right).</EmptyState> : (
        <Table head={["Zip", "Uploaded", "Status", "Files", ""]}>
          {q.data.map((b) => (
            <tr key={b.id} className="row-link" onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) navigate(`/library/batches/${b.id}`); }}>
              <td><Link to={`/library/batches/${b.id}`} className="proposal-name">{b.filename}</Link>{b.error && <small className="text-danger">{b.error}</small>}</td>
              <td>{b.uploaded_by_name}<small className="muted">{relativeTime(b.created_at)}</small></td>
              <td><StatusBadge status={b.status === "processing" || b.status === "unpacking" || b.status === "uploaded" ? "running" : b.status} label={b.status === "done" ? "Done" : undefined} /></td>
              <td>
                <span className="badge-group">
                  {n(b, "ready") > 0 && <StatusBadge status="ready" label={`${n(b, "ready")} ready`} />}
                  {n(b, "duplicate") > 0 && <StatusBadge status="duplicate" label={`${n(b, "duplicate")} duplicate`} />}
                  {n(b, "version_conflict") > 0 && <StatusBadge status="version_conflict" label={`${n(b, "version_conflict")} to resolve`} />}
                  {n(b, "failed") > 0 && <StatusBadge status="failed" label={`${n(b, "failed")} failed`} />}
                  {n(b, "skipped") > 0 && <StatusBadge status="skipped" label={`${n(b, "skipped")} skipped`} />}
                  {n(b, "queued") + n(b, "processing") > 0 && <StatusBadge status="running" label={`${n(b, "queued") + n(b, "processing")} in progress`} />}
                </span>
              </td>
              <td className="row-chevron"><ChevronRight aria-hidden /></td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}

const FILE_STATUS: Record<string, string> = {
  queued: "Queued", processing: "Processing", ready: "Ready", duplicate: "Duplicate", version_conflict: "New version?", failed: "Failed", skipped: "Skipped",
};

/** One batch (FR-40, FR-42): per-file status with reasons; retry failed files; resolve version conflicts. */
export function BatchDetail() {
  const { batchId = "" } = useParams();
  const q = useBatch(batchId);
  const act = useLibraryActions();
  const { can } = useAuth();
  const toast = useToast();
  if (q.error) return <Notice tone="danger">{q.error.message} <Link to="/library/batches">Back to batches</Link></Notice>;
  if (!q.data) return <Loading />;
  const b = q.data;
  const manage = can("library.manage");
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const running = n(b, "queued") + n(b, "processing");
  return (
    <>
      <p><Link to="/library/batches" className="back-link"><ArrowLeft aria-hidden /> All batches</Link></p>
      <h1 className="batch-title">{b.filename}</h1>
      <p className="muted">Uploaded by {b.uploaded_by_name} {relativeTime(b.created_at)} · {b.total_files} files</p>
      {b.status === "failed" && <Notice tone="danger"><strong>The zip couldn't be read.</strong> {b.error}</Notice>}
      {running > 0 && <Notice tone="info"><strong>Processing {running} file{running === 1 ? "" : "s"}…</strong> Converting, reading and building cards takes a minute or two per file on the laptop.</Notice>}
      <div className="metrics batch-metrics">
        <MetricCard icon={<CheckCircle2 />} tone="success" value={n(b, "ready")} label="Ready" sub="In the library" />
        <MetricCard icon={<Copy />} tone="neutral" value={n(b, "duplicate")} label="Duplicates" sub="Same content, skipped" />
        <MetricCard icon={<GitCompare />} tone="warning" value={n(b, "version_conflict")} label="New versions?" sub="Replace or keep both" />
        <MetricCard icon={<FileWarning />} tone="danger" value={n(b, "failed") + n(b, "skipped")} label="Failed or skipped" sub={`${n(b, "failed")} failed · ${n(b, "skipped")} skipped`} />
      </div>
      <Card icon={<Package />} title="Files" flush>
        <Table head={["File", "Status", "Details", ...(manage ? [""] : [])]}>
          {b.files.map((f) => (
            <tr key={f.id}>
              <td><strong>{f.filename}</strong>{f.path_in_zip !== f.filename && <small className="muted">{f.path_in_zip}</small>}</td>
              <td><StatusBadge status={f.status === "processing" || f.status === "queued" ? "running" : f.status} label={FILE_STATUS[f.status]} />
                {f.status === "processing" && <Loader className="spin-inline" aria-hidden />}</td>
              <td>
                {f.status === "ready" && f.case_study_id && <Link to={`/library/cases/${f.case_study_id}`}>{f.case_study_title ?? "Open case study"}</Link>}
                {f.status === "duplicate" && f.case_study_id && <>Same content as <Link to={`/library/cases/${f.case_study_id}`}>{f.case_study_title ?? "an existing case study"}</Link></>}
                {f.status === "version_conflict" && f.conflict_case_study_id && <>Same filename as <Link to={`/library/cases/${f.conflict_case_study_id}`}>{f.conflict_title ?? "an existing case study"}</Link>, different content.</>}
                {f.error && !(f.status === "duplicate" && f.case_study_id) && f.status !== "version_conflict" && <small className={f.status === "failed" ? "text-danger" : "muted"}>{f.error}</small>}
                {f.status === "skipped" && <SkipForward className="sr-only" aria-hidden />}
              </td>
              {manage && (
                <td className="row-actions">
                  {f.status === "failed" && <Button size="sm" onClick={() => act.retry.mutate(f.id, { onSuccess: () => toast("Retrying…"), onError })}><RotateCcw aria-hidden /> Retry</Button>}
                  {f.status === "version_conflict" && <>
                    <Button size="sm" variant="primary" title="Archive the old one and add this version"
                      onClick={() => act.resolve.mutate({ fileId: f.id, action: "replace" }, { onSuccess: () => toast("Replacing: the old version is archived."), onError })}>Replace</Button>
                    <Button size="sm" onClick={() => act.resolve.mutate({ fileId: f.id, action: "keep_both" }, { onSuccess: () => toast("Keeping both."), onError })}>Keep both</Button>
                  </>}
                </td>
              )}
            </tr>
          ))}
        </Table>
      </Card>
    </>
  );
}

/** Upload a zip (FR-39). Limits: 1 GB, 500 files, 100 MB per file; PDF, PPTX, PPT, DOCX, DOC. */
export function UploadZipDialog({ onClose }: { onClose: () => void }) {
  const act = useLibraryActions();
  const navigate = useNavigate();
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!file) return;
    act.upload.mutate(file, {
      onSuccess: (b) => { toast("Uploaded. Processing in the background."); onClose(); navigate(`/library/batches/${b.id}`); },
      onError: (err) => toast(err.message, { tone: "danger" }),
    });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Upload case studies"
      description="A .zip of PDF, PPTX, PPT, DOCX and DOC files (one case study per file). Up to 1 GB, 500 files, 100 MB per file.">
      <form onSubmit={submit}>
        <Field label="Zip file" htmlFor="cs-zip" hint="Duplicates are skipped; a file with the same name as an existing case study asks whether it's a new version.">
          <Input id="cs-zip" type="file" accept=".zip,application/zip" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
        </Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!file || act.upload.isPending}><Upload aria-hidden /> {act.upload.isPending ? "Uploading…" : "Upload"}</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
