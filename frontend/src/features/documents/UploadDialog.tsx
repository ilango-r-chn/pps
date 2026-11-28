import { Upload } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";

import { Button, Dialog, DialogActions, Notice } from "../../components";
import { useUpload, type UploadResult } from "./api";
import "./documents.css";

const ACCEPT = ".pdf,.docx,.doc";

/** Multi-file upload (FR-2). Kinds are suggested automatically and can be changed afterwards. */
export function UploadDialog({ proposalId, open, onOpenChange }: { proposalId: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const upload = useUpload(proposalId);

  const add = (list: FileList | null) => list && setFiles((f) => [...f, ...Array.from(list)]);
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDragging(false); add(e.dataTransfer.files); };
  const close = (o: boolean) => { if (!o) { setFiles([]); setResult(null); upload.reset(); } onOpenChange(o); };

  return (
    <Dialog open={open} onOpenChange={close} title="Upload RFP documents"
      description="PDF, DOCX or DOC, up to 50 MB each. Processing runs in the background; you can keep working.">
      {!result ? (
        <>
          <div className={"dropzone" + (dragging ? " dragging" : "")} onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)} onDrop={onDrop}>
            <Upload aria-hidden />
            <p>Drag files here, or</p>
            <Button onClick={() => input.current?.click()}>Choose files</Button>
            <input ref={input} type="file" multiple accept={ACCEPT} className="sr-only" aria-label="Choose files"
              onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
          </div>
          {files.length > 0 && (
            <ul className="file-list">
              {files.map((f, i) => (
                <li key={i}><span>{f.name}</span><small className="muted">{(f.size / 1048576).toFixed(1)} MB</small>
                  <Button size="sm" variant="ghost" onClick={() => setFiles((x) => x.filter((_, k) => k !== i))}>Remove</Button></li>
              ))}
            </ul>
          )}
          {upload.error && <Notice tone="danger">{upload.error.message}</Notice>}
          <DialogActions>
            <Button onClick={() => close(false)}>Cancel</Button>
            <Button variant="primary" disabled={!files.length || upload.isPending}
              onClick={async () => setResult(await upload.mutateAsync(files))}>
              {upload.isPending ? "Uploading…" : `Upload ${files.length || ""} file${files.length === 1 ? "" : "s"}`}
            </Button>
          </DialogActions>
        </>
      ) : (
        <>
          {result.documents.length > 0 && (
            <Notice tone="success">{result.documents.length} document{result.documents.length === 1 ? "" : "s"} uploaded:{" "}
              {result.documents.map((d) => `${d.label} ${d.filename}`).join(", ")}. Processing has started.</Notice>
          )}
          {result.errors.map((e) => <Notice key={e.filename} tone="danger"><strong>{e.filename}:</strong> {e.message}</Notice>)}
          <DialogActions><Button variant="primary" onClick={() => close(false)}>Done</Button></DialogActions>
        </>
      )}
    </Dialog>
  );
}
