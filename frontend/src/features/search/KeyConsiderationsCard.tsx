import { Lightbulb, Pencil, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import {
  Badge, Button, Card, CitationChip, Dialog, DialogActions, EmptyState, Field, Input, Loading, Notice, Select, Textarea,
  useToast,
} from "../../components";
import { relativeTime } from "../proposals/format";
import { useOpenViewer } from "../viewer/ViewerContext";
import {
  KC_CATEGORIES, KC_CATEGORY_LABEL, useDeleteKc, useKeyConsiderations, useUpdateKc, type KcCategory, type KeyConsideration,
} from "./api";
import "./search.css";

/** Key Considerations of a proposal (FR-14, FR-36 to FR-38). Edit/delete: author or Bid Team. */
export function KeyConsiderationsCard({ proposalId }: { proposalId: string }) {
  const q = useKeyConsiderations(proposalId);
  const { can } = useAuth();
  const openViewer = useOpenViewer();
  const del = useDeleteKc(proposalId);
  const toast = useToast();
  const [editing, setEditing] = useState<KeyConsideration | null>(null);
  const [deleting, setDeleting] = useState<KeyConsideration | null>(null);
  const items = q.data ?? [];

  return (
    <Card icon={<Lightbulb />} description="Points saved from search and Ask, with citations" title={<>Key Considerations {items.length > 0 && <span className="tab-count">{items.length}</span>}</>}
      actions={can("kc.add") && <Link className="btn btn-sm" to={`/proposals/${proposalId}/search`}>Search and ask</Link>}>
      {q.isLoading && <Loading />}
      {q.error && <Notice tone="danger">{q.error.message}</Notice>}
      {q.data && items.length === 0 && (
        <EmptyState icon={<Lightbulb />} title="No Key Considerations yet">
          Search this proposal, use <strong>Ask</strong>, then <strong>Save as Key Consideration</strong> to keep an
          important point here with its citations.
        </EmptyState>
      )}
      <ul className="kc-list">
        {items.map((kc) => (
          <li key={kc.id} className="kc-item">
            <div className="kc-head">
              <strong>{kc.title}</strong>
              <Badge tone="info">{KC_CATEGORY_LABEL[kc.category]}</Badge>
              {kc.can_edit && (
                <span className="kc-actions">
                  <Button variant="ghost" size="sm" aria-label={`Edit ${kc.title}`} onClick={() => setEditing(kc)}><Pencil aria-hidden /></Button>
                  <Button variant="ghost" size="sm" aria-label={`Delete ${kc.title}`} onClick={() => setDeleting(kc)}><Trash2 aria-hidden /></Button>
                </span>
              )}
            </div>
            {kc.answer && <p className="answer-text">{kc.answer}</p>}
            {kc.citations.length > 0 && (
              <div className="badge-group">
                {kc.citations.map((c, i) => (
                  <CitationChip key={i} citation={{ docLabel: c.document_label, page: c.page, quote: c.quote, verified: c.verified }}
                    onOpen={() => openViewer({ documentId: c.document_id, page: c.page, quote: c.quote,
                                               label: c.document_label, filename: c.filename })} />
                ))}
              </div>
            )}
            {kc.note && <p className="kc-note"><span className="muted">Note:</span> {kc.note}</p>}
            <small className="muted">
              {kc.created_by_name} · {relativeTime(kc.created_at)}
              {kc.query && kc.query !== kc.title && <> · asked “{kc.query}”</>}
            </small>
          </li>
        ))}
      </ul>

      <EditKcDialog kc={editing} onOpenChange={(o) => !o && setEditing(null)} />
      <Dialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title="Delete Key Consideration?"
        description={deleting ? `“${deleting.title}” will be removed from this proposal.` : undefined}>
        {del.error && <Notice tone="danger">{del.error.message}</Notice>}
        <DialogActions>
          <Button onClick={() => setDeleting(null)}>Cancel</Button>
          <Button variant="primary" disabled={del.isPending} onClick={() => deleting && del.mutate(deleting.id, {
            onSuccess: () => { setDeleting(null); toast("Key Consideration deleted."); },
          })}>Delete</Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
}

function EditKcDialog({ kc, onOpenChange }: { kc: KeyConsideration | null; onOpenChange: (o: boolean) => void }) {
  const update = useUpdateKc();
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<KcCategory>("other");
  const [note, setNote] = useState("");
  const [loadedId, setLoadedId] = useState<string | null>(null);
  if (kc && kc.id !== loadedId) {
    setLoadedId(kc.id); setTitle(kc.title); setCategory(kc.category); setNote(kc.note ?? "");
  }
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!kc) return;
    update.mutate({ id: kc.id, body: { title: title.trim(), category, note: note.trim() || null } },
      { onSuccess: () => { setLoadedId(null); onOpenChange(false); } });
  };
  return (
    <Dialog open={!!kc} onOpenChange={(o) => { if (!o) setLoadedId(null); onOpenChange(o); }} title="Edit Key Consideration">
      <form onSubmit={submit}>
        <Field label="Title" htmlFor="kce-title"><Input id="kce-title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={500} /></Field>
        <Field label="Category" htmlFor="kce-category">
          <Select id="kce-category" value={category} onChange={(e) => setCategory(e.target.value as KcCategory)}>
            {KC_CATEGORIES.map((c) => <option key={c} value={c}>{KC_CATEGORY_LABEL[c]}</option>)}
          </Select>
        </Field>
        <Field label="Note" htmlFor="kce-note"><Textarea id="kce-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} /></Field>
        {update.error && <Notice tone="danger">{update.error.message}</Notice>}
        <DialogActions>
          <Button onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!title.trim() || update.isPending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
