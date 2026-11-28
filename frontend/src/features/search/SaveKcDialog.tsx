import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { Button, Dialog, DialogActions, Field, Input, Notice, Select, Textarea, useToast } from "../../components";
import { KC_CATEGORIES, KC_CATEGORY_LABEL, suggestCategory, useCreateKc, type CitationOut, type KcCategory } from "./api";

export interface KcDraft {
  query: string;
  answer: string;
  citations: CitationOut[];
  proposalNames?: Record<string, string>;
}

/**
 * Save a query + answer as a Key Consideration (FR-36). Title defaults to the query; the category is
 * suggested by the `fast` model. From global search, the user picks which proposal it belongs to
 * (any proposal the answer cites); only that proposal's citations are kept.
 */
export function SaveKcDialog({ draft, fixedProposal, onOpenChange }: {
  draft: KcDraft | null; fixedProposal?: { id: string; name: string }; onOpenChange: (o: boolean) => void;
}) {
  const create = useCreateKc();
  const toast = useToast();
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<KcCategory>("other");
  const [suggesting, setSuggesting] = useState(false);
  const [note, setNote] = useState("");
  const [proposalId, setProposalId] = useState("");

  const cited = useMemo(() => {
    const m = new Map<string, string>();
    draft?.citations.forEach((c) => m.set(c.proposal_id, draft.proposalNames?.[c.proposal_id] ?? c.filename));
    return m;
  }, [draft]);

  useEffect(() => {
    if (!draft) return;
    setTitle(draft.query.slice(0, 500));
    setNote("");
    setProposalId(fixedProposal?.id ?? [...cited.keys()][0] ?? "");
    setCategory("other");
    setSuggesting(true);
    let live = true;
    suggestCategory(`${draft.query}\n${draft.answer}`).then((c) => { if (live) { setCategory(c); setSuggesting(false); } });
    return () => { live = false; };
  }, [draft]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!draft || !proposalId) return;
    create.mutate({
      proposalId,
      body: {
        title: title.trim(), query: draft.query, answer: draft.answer, category, note: note.trim() || null, source: "search",
        citations: draft.citations.filter((c) => c.proposal_id === proposalId)
          .map((c) => ({ document_id: c.document_id, page: c.page, quote: c.quote })),
      },
    }, {
      onSuccess: () => {
        onOpenChange(false);
        toast("Saved to the proposal's Key Considerations.", {
          action: { label: "Open", onClick: () => navigate(`/proposals/${proposalId}/overview`) },
        });
      },
    });
  };

  return (
    <Dialog open={!!draft} onOpenChange={onOpenChange} title="Save as Key Consideration"
      description="It appears under the proposal's Key Considerations with its citations.">
      <form onSubmit={submit}>
        {!fixedProposal && (
          <Field label="Proposal" htmlFor="kc-proposal" hint="Only the citations into this proposal's documents are kept.">
            <Select id="kc-proposal" value={proposalId} onChange={(e) => setProposalId(e.target.value)} required>
              {[...cited.entries()].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Title" htmlFor="kc-title">
          <Input id="kc-title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={500} />
        </Field>
        <Field label="Category" htmlFor="kc-category" hint={suggesting ? "Suggesting a category…" : "Suggested by AI; change it if needed."}>
          <Select id="kc-category" value={category} onChange={(e) => setCategory(e.target.value as KcCategory)}>
            {KC_CATEGORIES.map((c) => <option key={c} value={c}>{KC_CATEGORY_LABEL[c]}</option>)}
          </Select>
        </Field>
        <Field label="Note (optional)" htmlFor="kc-note">
          <Textarea id="kc-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} />
        </Field>
        {create.error && <Notice tone="danger">{create.error.message}</Notice>}
        <DialogActions>
          <Button onClick={() => onOpenChange(false)}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!title.trim() || !proposalId || create.isPending}>
            {create.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
