import { useEffect, useState, type FormEvent } from "react";

import { ROLE_LABEL, type Role } from "../../auth/AuthContext";
import { Button, Dialog, DialogActions, Field, Input, Notice, Select, Textarea } from "../../components";
import { checkDuplicates, type DuplicateMatch } from "./api";

export interface QuestionValues { text: string; category: string; owner_role: Role; guidance: string }

const ROLES: Role[] = ["bid_team", "delivery", "practice"];
const REF_LABEL: Record<DuplicateMatch["ref_type"], string> = { common: "Common question", proposal: "This proposal", suggestion: "AI suggestion" };

/**
 * Add or edit a question (proposal question or common question). While typing, similar existing questions are shown
 * (FR-22, FR-28); the user can still save.
 */
export function QuestionDialog({ title, description, initial, categories, proposalId, excludeId, pending, onSave, onClose }: {
  title: string; description: string; initial: QuestionValues; categories: string[]; proposalId: string | null;
  excludeId?: string; pending: boolean; onSave: (v: QuestionValues) => void; onClose: () => void;
}) {
  const [v, setV] = useState<QuestionValues>(initial);
  const [matches, setMatches] = useState<DuplicateMatch[]>([]);
  const [checking, setChecking] = useState(false);
  const set = <K extends keyof QuestionValues>(k: K, val: QuestionValues[K]) => setV((s) => ({ ...s, [k]: val }));

  useEffect(() => {
    if (v.text.trim() === initial.text.trim()) { setMatches([]); return; }
    let live = true;
    setChecking(true);
    const t = setTimeout(() => {
      checkDuplicates(v.text, proposalId, excludeId).then((m) => live && setMatches(m)).catch(() => live && setMatches([]))
        .finally(() => live && setChecking(false));
    }, 600);
    return () => { live = false; clearTimeout(t); };
  }, [v.text, initial.text, proposalId, excludeId]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSave({ ...v, text: v.text.trim(), category: v.category.trim(), guidance: v.guidance.trim() });
  };
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title={title} description={description}>
      <form onSubmit={submit} className="item-form">
        <Field label="Question" htmlFor="q-text" hint={checking ? "Checking for similar questions…" : undefined}>
          <Textarea id="q-text" value={v.text} onChange={(e) => set("text", e.target.value)} required minLength={5} autoFocus />
        </Field>
        {matches.length > 0 && (
          <div className="dup-warning">
            <Notice tone="info">
              <strong>Possible duplicate{matches.length > 1 ? "s" : ""}.</strong> You can still save if your question asks something different.
              <ul>
                {matches.map((m) => (
                  <li key={m.ref}>“{m.text}” <small className="muted">· {REF_LABEL[m.ref_type]} · {Math.round(m.similarity * 100)}% similar</small></li>
                ))}
              </ul>
            </Notice>
          </div>
        )}
        <Field label="Category" htmlFor="q-cat" hint="Pick one or type a new one.">
          <Input id="q-cat" list="q-cats" value={v.category} onChange={(e) => set("category", e.target.value)} required />
          <datalist id="q-cats">{categories.map((c) => <option key={c} value={c} />)}</datalist>
        </Field>
        <Field label="Owner role" htmlFor="q-owner" hint="Who answers and reviews it.">
          <Select id="q-owner" value={v.owner_role} onChange={(e) => set("owner_role", e.target.value as Role)}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
          </Select>
        </Field>
        <Field label="Answer guidance (optional)" htmlFor="q-guide" hint="e.g. “Answer in one line”, “List all locations”.">
          <Textarea id="q-guide" value={v.guidance} onChange={(e) => set("guidance", e.target.value)} />
        </Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={pending || v.text.trim().length < 5 || !v.category.trim()}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
