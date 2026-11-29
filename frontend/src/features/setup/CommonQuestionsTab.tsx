import { ArrowDown, ArrowUp, MessagesSquare, Pencil, Plus } from "lucide-react";
import { useState } from "react";

import { Can, ROLE_LABEL, useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, EmptyState, Loading, Notice, Table, useToast } from "../../components";
import { useCommonActions, useCommonQuestions, type CommonQuestion } from "../qa/api";
import { QuestionDialog } from "../qa/QuestionDialog";

/** Setup › Common questions (FR-27 to FR-29): asked of every proposal. Bid Team adds, edits, reorders, deactivates.
 *  Changes apply to proposals as they are synced; existing answers are never removed. */
export function CommonQuestionsTab() {
  const q = useCommonQuestions();
  const act = useCommonActions();
  const { can } = useAuth();
  const toast = useToast();
  const [editing, setEditing] = useState<CommonQuestion | "new" | null>(null);
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  if (q.error) return <Notice tone="danger">{q.error.message}</Notice>;
  if (!q.data) return <Loading />;
  const rows = q.data;
  const editable = can("setup.common_questions");
  const categories = [...new Set(rows.map((c) => c.category))].sort();
  const move = (i: number, d: -1 | 1) => {
    const ids = rows.map((c) => c.id);
    [ids[i], ids[i + d]] = [ids[i + d], ids[i]];
    act.reorder.mutate(ids, { onError });
  };
  return (
    <Card icon={<MessagesSquare />} title="Common questions" flush
      description="Asked of every proposal and answered from its RFP. New ones reach existing proposals through “Sync common” on Q&A."
      actions={<Can permission="setup.common_questions"><Button variant="primary" size="sm" onClick={() => setEditing("new")}><Plus aria-hidden /> Add common question</Button></Can>}>
      {rows.length === 0 ? <EmptyState title="No common questions">Add the first one, or run <code>python -m app.seed</code> for the starter set.</EmptyState> : (
        <Table head={["Order", "Question", "Category", "Owner", "Status", ...(editable ? [""] : [])]}>
          {rows.map((c, i) => (
            <tr key={c.id} className={c.active ? undefined : "is-inactive"}>
              <td className="num">
                {editable ? (
                  <span className="order-cell">
                    <Button variant="ghost" size="sm" aria-label="Move up" disabled={i === 0 || act.reorder.isPending} onClick={() => move(i, -1)}><ArrowUp aria-hidden /></Button>
                    <span>{String(i + 1).padStart(2, "0")}</span>
                    <Button variant="ghost" size="sm" aria-label="Move down" disabled={i === rows.length - 1 || act.reorder.isPending} onClick={() => move(i, 1)}><ArrowDown aria-hidden /></Button>
                  </span>
                ) : String(i + 1).padStart(2, "0")}
              </td>
              <td><strong>{c.text}</strong>{c.guidance && <small className="muted">{c.guidance}</small>}</td>
              <td>{c.category}</td>
              <td>{ROLE_LABEL[c.owner_role]}</td>
              <td>{c.active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}</td>
              {editable && (
                <td className="row-actions">
                  <Button variant="ghost" size="sm" aria-label="Edit question" onClick={() => setEditing(c)}><Pencil aria-hidden /></Button>
                  <Button variant="link" onClick={() => act.update.mutate({ id: c.id, body: { active: !c.active } }, { onError })}>
                    {c.active ? "Deactivate" : "Activate"}</Button>
                </td>
              )}
            </tr>
          ))}
        </Table>
      )}
      {editing && (
        <QuestionDialog
          title={editing === "new" ? "Add common question" : "Edit common question"}
          description={editing === "new" ? "Asked of every proposal. Similar existing common questions are shown as you type."
            : "Existing proposals keep the wording they were synced with; new syncs use this one."}
          initial={editing === "new" ? { text: "", category: categories[0] ?? "Delivery", owner_role: "delivery", guidance: "" }
            : { text: editing.text, category: editing.category, owner_role: editing.owner_role, guidance: editing.guidance ?? "" }}
          categories={categories} proposalId={null} excludeId={editing === "new" ? undefined : editing.id}
          pending={act.create.isPending || act.update.isPending} onClose={() => setEditing(null)}
          onSave={(v) => {
            const body = { ...v, guidance: v.guidance || null };
            const done = { onSuccess: () => { toast(editing === "new" ? "Common question added." : "Common question saved."); setEditing(null); }, onError };
            if (editing === "new") act.create.mutate(body, done); else act.update.mutate({ id: editing.id, body }, done);
          }} />
      )}
    </Card>
  );
}
