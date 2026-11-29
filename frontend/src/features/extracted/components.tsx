import { Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { Fragment, createContext, useContext, useState, type FormEvent, type ReactNode } from "react";

import { useAuth } from "../../auth/AuthContext";
import {
  Button, Card, Checkbox, CitationChip, Dialog, DialogActions, Disclosure, EmptyState, Field, Input, Notice,
  ProgressBar, Select, StatusBadge, Textarea, useToast,
} from "../../components";
import { relativeTime } from "../proposals/format";
import { useOpenViewer } from "../viewer/ViewerContext";
import {
  SECTION_LABEL, useRunExtraction, useSectionActions, type AnyView, type Citation, type CitedValue, type ItemLike,
  type Review, type SectionName,
} from "./api";
import "./extracted.css";

/* ------------------------------------------------------------------ context */

interface Ctx {
  proposalId: string;
  section: SectionName;
  view: AnyView;
  actions: ReturnType<typeof useSectionActions>;
}
const SectionCtx = createContext<Ctx | null>(null);
/** The section a screen is showing (view, actions); for custom layouts outside ItemTable/CitedField. */
export const useSectionCtx = () => useCtx();
const useCtx = () => {
  const c = useContext(SectionCtx);
  if (!c) throw new Error("Section components need <SectionProvider>");
  return c;
};

/** Provides the section to its fields. Until the first extraction finishes, shows the run state instead of
 *  empty fields (an un-run field isn't "Not found in RFP"); `always` still renders (e.g. Key Considerations). */
export function SectionProvider({ proposalId, section, view, children, always, label }: {
  proposalId: string; section: SectionName; view: AnyView; children: ReactNode; always?: ReactNode;
  label?: string;              // screen name when a screen shows part of a section (Evaluation, Timelines)
}) {
  const actions = useSectionActions(proposalId, section);
  return (
    <SectionCtx.Provider value={{ proposalId, section, view, actions }}>
      {view.run.extracted_at ? children : (
        <>
          <RunBanner section={section} />
          <Card><EmptyState title={`${label ?? SECTION_LABEL[section]} values appear after extraction`}>
            Extraction reads all of this proposal's documents and fills this screen with cited values. It runs in the
            background; see progress under <strong>Processing details</strong>.
          </EmptyState></Card>
        </>
      )}
      {always}
    </SectionCtx.Provider>
  );
}

export function get(obj: unknown, path: string): unknown {
  return path.split(".").reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Record<string, unknown>)[k] : undefined), obj);
}

const canEditGroup = (view: AnyView, group: string) => !!view.groups.find((g) => g.name === group)?.can_edit;

/* ------------------------------------------------------------------ formatting */

export type Options = Record<string, string>;

export function fmt(v: unknown, options?: Options): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (Array.isArray(v)) return v.length ? v.map((x) => fmt(x, options)).join(", ") : "—";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(Math.round(v * 100) / 100);
  const s = String(v);
  return options?.[s] ?? s;
}

/* ------------------------------------------------------------------ citations */

export function Cites({ citations }: { citations?: Citation[] }) {
  const { view } = useCtx();
  const open = useOpenViewer();
  if (!citations?.length) return null;
  return (
    <span className="badge-group">
      {citations.map((c, i) => {
        const d = view.documents[c.document_id];
        return (
          <CitationChip key={i} citation={{ docLabel: d?.label ?? "D?", page: c.page, quote: c.quote, verified: c.verified }}
            onOpen={() => open({ documentId: c.document_id, page: c.page, quote: c.quote, label: d?.label, filename: d?.filename })} />
        );
      })}
    </span>
  );
}

/* ------------------------------------------------------------------ run state */

export function RunBanner({ section }: { section: SectionName }) {
  const { proposalId, view } = useCtx();
  const { can } = useAuth();
  const run = useRunExtraction(proposalId);
  const toast = useToast();
  const r = view.run;
  const rerun = can("proposal.manage") && (
    <Button size="sm" disabled={run.isPending || r.status === "running" || r.status === "queued"}
      onClick={() => run.mutate([section], { onSuccess: () => toast(`${SECTION_LABEL[section]} extraction queued.`),
                                             onError: (e) => toast(e.message, { tone: "danger" }) })}>
      <RotateCcw aria-hidden /> Re-extract
    </Button>
  );
  if (r.status === "queued" || r.status === "running") {
    return (
      <Notice tone="info">
        <strong>{r.status === "queued" ? "Extraction queued." : "Extracting…"}</strong> {r.message} You can keep working;
        values appear when this section finishes. Your edits are never overwritten.
        {r.status === "running" && <ProgressBar value={r.progress} label={`${SECTION_LABEL[section]} extraction`} />}
      </Notice>
    );
  }
  if (r.status === "failed") {
    return <Notice tone="danger"><strong>Extraction had a problem.</strong> {r.error} {rerun}</Notice>;
  }
  if (r.status === "not_run") {
    return <Notice><strong>Not extracted yet.</strong> Extraction starts by itself when the documents finish
      processing. {rerun}</Notice>;
  }
  return (
    <div className="run-meta">
      <small className="muted">Extracted {r.extracted_at ? relativeTime(r.extracted_at) : ""}. Values with a dashed
        chip and <em>Verify</em> couldn't be matched to the page text.</small>
      {rerun}
    </div>
  );
}

/* ------------------------------------------------------------------ group card */

/** A card holding one edit group. Who may edit comes from the group's permission (spec §2.2). */
export function GroupCard({ title, icon, description, actions, children, className }: {
  group: string; title: ReactNode; icon?: ReactNode; description?: ReactNode; actions?: ReactNode; children: ReactNode;
  className?: string;
}) {
  return <Card title={title} icon={icon} description={description} className={className} actions={actions}>{children}</Card>;
}

/* ------------------------------------------------------------------ status of a value */

/** Only a user's own values carry a badge; extracted values need none (a value is in the RFP or it isn't). */
function UserStatus({ review }: { review?: Review }) {
  return review && (review.status === "edited" || review.status === "added") ? <StatusBadge status={review.status} /> : null;
}

/* ------------------------------------------------------------------ single cited value */

export type Kind = "text" | "textarea" | "number" | "bool" | "select";

export function CitedField({ label, path, group, kind = "text", options, render }: {
  label: string; path: string; group: string; kind?: Kind; options?: Options; render?: (v: unknown) => ReactNode;
}) {
  const { view, actions } = useCtx();
  const node = (get(view.data, path) ?? {}) as CitedValue;
  const review = view.review[`field:${path}`];
  const [editing, setEditing] = useState(false);
  const toast = useToast();
  const can = canEditGroup(view, group);
  const show = (v: unknown) => (render ? render(v) : fmt(v, options));
  const value = node.value === null || node.value === undefined || node.value === "" ? null : show(node.value);
  // Superseded and conflicting values describe the AI's value: hidden while a user's value applies.
  const userValue = !!review && review.status !== "deleted";
  const superseded = userValue ? undefined : node.superseded?.[0];
  const conflicts = userValue ? [] : node.conflicts ?? [];
  return (
    <>
      <div className="vfield">
        <span className="vlabel">{label}</span>
        <div className="vrow">
          <div>
            <span className={"vvalue" + (value === null ? " missing" : "")}>{value ?? "Not found in RFP"}</span>
            {superseded && <span className="superseded"><del>{show(superseded.value)}</del> <span className="muted">superseded by addendum</span></span>}
          </div>
          <span className="badge-group">
            <UserStatus review={review} />
            {review?.ai_changed && <StatusBadge status="ai_changed" />}
            {conflicts.length > 0 && <StatusBadge status="conflict" />}
            {can && <Button variant="ghost" size="sm" aria-label={`Edit ${label}`} onClick={() => setEditing(true)}><Pencil aria-hidden /></Button>}
          </span>
        </div>
        {(!!node.citations?.length || review) && <div className="vmeta">
          <Cites citations={node.citations} />
          {review?.ai_changed && <small className="muted">AI now reads: <strong>{fmt(review.ai_value, options)}</strong></small>}
          {can && review && (review.status === "edited" || review.ai_changed) && (
            <Button variant="link" onClick={() => actions.revert.mutate(`field:${path}`, { onError: (e) => toast(e.message, { tone: "danger" }) })}>
              {review.ai_changed ? "Use new AI value" : "Use AI value"}
            </Button>
          )}
        </div>}
        {conflicts.map((c, i) => (
          <div key={i} className="alt"><small><StatusBadge status="conflict" /> Also stated: <strong>{show(c.value)}</strong></small> <Cites citations={c.citations} /></div>
        ))}
      </div>
      {editing && (
        <ValueDialog label={label} kind={kind} options={options} initial={node.value}
          onClose={() => setEditing(false)}
          onSave={(v) => actions.setField.mutate({ field: path, value: v }, {
            onSuccess: () => setEditing(false), onError: (e) => toast(e.message, { tone: "danger" }),
          })} pending={actions.setField.isPending} />
      )}
    </>
  );
}

function ValueDialog({ label, kind, options, initial, onSave, onClose, pending }: {
  label: string; kind: Kind; options?: Options; initial: unknown; onSave: (v: unknown) => void; onClose: () => void; pending: boolean;
}) {
  const [v, setV] = useState<string>(initial === null || initial === undefined ? "" : String(initial));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const out = v === "" ? null : kind === "number" ? Number(v) : kind === "bool" ? v === "true" : v;
    onSave(out);
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`Edit ${label.toLowerCase()}`}
      description="Your value is kept on re-extraction; you'll see if the AI later reads it differently.">
      <form onSubmit={submit}>
        <Field label={label} htmlFor="vd-input" hint="Leave empty for “Not found in RFP”.">
          {kind === "textarea" ? <Textarea id="vd-input" value={v} onChange={(e) => setV(e.target.value)} />
            : kind === "bool" ? (
              <Select id="vd-input" value={v} onChange={(e) => setV(e.target.value)}>
                <option value="">Not found in RFP</option><option value="true">Yes</option><option value="false">No</option>
              </Select>
            ) : kind === "select" ? (
              <Select id="vd-input" value={v} onChange={(e) => setV(e.target.value)}>
                <option value="">Not found in RFP</option>
                {Object.entries(options ?? {}).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </Select>
            ) : <Input id="vd-input" type={kind === "number" ? "number" : "text"} step="any" value={v} onChange={(e) => setV(e.target.value)} />}
        </Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={pending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ list items */

export interface FieldDef {
  name: string;
  label: string;
  type?: "text" | "textarea" | "number" | "int" | "bool" | "select" | "list";
  options?: Options;
  required?: boolean;
}
export interface Column {
  label: string;
  render: (item: ItemLike) => ReactNode;
  className?: string;
  inSummary?: boolean;       // false: leave out of the one-line summary of conflicting values (e.g. input columns)
}

/** A list of extracted items (P-Table): status per row, citations, edit/delete/add, superseded and conflicts. */
export function ItemTable({ path, group, columns, fields, noun, empty, sort, rowClass, filter }: {
  path: string; group: string; columns: Column[]; fields: FieldDef[]; noun: string; empty?: ReactNode;
  sort?: (a: ItemLike, b: ItemLike) => number; rowClass?: (it: ItemLike) => string | undefined;
  filter?: (it: ItemLike) => boolean;      // view filter (search, tabs); doesn't change the data
}) {
  const { view, actions } = useCtx();
  const toast = useToast();
  const raw = (get(view.data, path) ?? []) as ItemLike[];
  const sorted = sort ? [...raw].sort(sort) : raw;
  const items = filter ? sorted.filter(filter) : sorted;
  const hasStatus = items.some((it) => { const r = view.review[`${path}|${it.item_key}`]; return r && r.status !== "deleted"; });
  const deleted = view.deleted.filter((d) => d.path === path);
  const can = canEditGroup(view, group);
  const [editing, setEditing] = useState<ItemLike | "new" | null>(null);
  const [removing, setRemoving] = useState<ItemLike | null>(null);
  return (
    <>
      {items.length === 0 ? (
        <p className="muted">{raw.length && filter ? `No ${noun} matches.` : empty ?? "Not found in RFP."}</p>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead><tr>{columns.map((c) => <th key={c.label}>{c.label}</th>)}{hasStatus && <th>Status</th>}<th>Source</th>{can && <th><span className="sr-only">Actions</span></th>}</tr></thead>
            <tbody>
              {items.map((it) => {
                const review = view.review[`${path}|${it.item_key}`];
                return (
                  <tr key={it.item_key} className={rowClass?.(it)}>
                    {columns.map((c) => <td key={c.label} className={c.className}>{c.render(it)}
                      {c === columns[0] && it.alternatives?.map((a, i) => (
                        <div key={i} className="alt">
                          {a.superseded_by_document_id
                            ? <small><StatusBadge status="superseded" /> <del>{altSummary(a, columns, it)}</del></small>
                            : <small><StatusBadge status="conflict" /> Also stated: {altSummary(a, columns, it)}</small>}
                        </div>
                      ))}</td>)}
                    {hasStatus && <td>
                      <span className="badge-group">
                        <UserStatus review={review} />
                        {review?.ai_changed && <StatusBadge status="ai_changed" />}
                      </span>
                      {review?.ai_changed && (
                        <div><small className="muted">{review.ai_value ? <>AI now reads: {summary(review.ai_value as ItemLike, fields)}</> : "AI no longer finds this item"}</small></div>
                      )}
                    </td>}
                    <td><Cites citations={it.citations} /></td>
                    {can && (
                      <td className="row-actions">
                        <Button variant="ghost" size="sm" aria-label={`Edit ${noun}`} onClick={() => setEditing(it)}><Pencil aria-hidden /></Button>
                        <Button variant="ghost" size="sm" aria-label={`Delete ${noun}`} onClick={() => setRemoving(it)}><Trash2 aria-hidden /></Button>
                        {review && (review.status === "edited" || review.ai_changed) && (
                          <Button variant="link" onClick={() => actions.revert.mutate(`${path}|${it.item_key}`, { onError: (e) => toast(e.message, { tone: "danger" }) })}>
                            {review.ai_changed ? "Use new AI value" : "Use AI value"}
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {(can || deleted.length > 0) && (
        <div className="row list-foot">
          {can && <Button size="sm" onClick={() => setEditing("new")}><Plus aria-hidden /> Add {noun}</Button>}
          {deleted.length > 0 && (
            <Disclosure summary={<small>{deleted.length} deleted {noun}{deleted.length === 1 ? "" : "s"}</small>}>
              {deleted.map((d) => (
                <div key={d.item_key} className="row">
                  <small><del>{summary(d.item as ItemLike, fields)}</del></small>
                  {can && <Button variant="link" onClick={() => actions.revert.mutate(`${path}|${d.item_key}`)}>Restore</Button>}
                </div>
              ))}
            </Disclosure>
          )}
        </div>
      )}
      {editing && (
        <ItemDialog noun={noun} fields={fields} initial={editing === "new" ? null : editing} pending={actions.saveItem.isPending}
          onClose={() => setEditing(null)}
          onSave={(item) => actions.saveItem.mutate(
            { listPath: path, itemKey: editing === "new" ? undefined : editing.item_key, item },
            { onSuccess: () => setEditing(null), onError: (e) => toast(e.message, { tone: "danger" }) })} />
      )}
      {removing && (
        <Dialog open onOpenChange={(o) => !o && setRemoving(null)} title={`Delete ${noun}?`}
          description="It is hidden from this proposal and stays deleted on re-extraction. You can restore it.">
          <p>{summary(removing, fields)}</p>
          <DialogActions>
            <Button onClick={() => setRemoving(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => actions.deleteItem.mutate({ listPath: path, itemKey: removing.item_key ?? "" }, {
              onSuccess: () => setRemoving(null), onError: (e) => toast(e.message, { tone: "danger" }),
            })}>Delete</Button>
          </DialogActions>
        </Dialog>
      )}
    </>
  );
}

function summary(it: ItemLike, fields: FieldDef[]): string {
  return fields.slice(0, 3).map((f) => fmt(it[f.name], f.options)).filter((s) => s !== "—").join(" · ");
}

function altSummary(a: Record<string, unknown>, columns: Column[], it: ItemLike): ReactNode {
  return columns.filter((c) => c.inSummary !== false).slice(0, 3).map((c, i) => (
    <Fragment key={c.label}>{i > 0 && " · "}{c.render({ ...it, ...a, alternatives: [] })}</Fragment>));
}

/** Add or edit one list item. `adding` with an `initial` pre-fills a new item (e.g. its type). */
export function ItemDialog({ noun, fields, initial, onSave, onClose, pending, adding }: {
  noun: string; fields: FieldDef[]; initial: ItemLike | null; onSave: (item: Record<string, unknown>) => void;
  onClose: () => void; pending: boolean; adding?: boolean;
}) {
  const isNew = adding || !initial;
  const [vals, setVals] = useState<Record<string, string | boolean>>(() => Object.fromEntries(fields.map((f) => {
    const v = initial?.[f.name];
    if (f.type === "bool") return [f.name, !!v];
    if (f.type === "list") return [f.name, Array.isArray(v) ? v.join("\n") : ""];
    return [f.name, v === null || v === undefined ? "" : String(v)];
  })));
  const set = (k: string, v: string | boolean) => setVals((s) => ({ ...s, [k]: v }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const out: Record<string, unknown> = {};
    for (const f of fields) {
      const v = vals[f.name];
      if (f.type === "bool") out[f.name] = !!v;
      else if (f.type === "list") out[f.name] = String(v).split("\n").map((s) => s.trim()).filter(Boolean);
      else if (v === "") out[f.name] = null;
      else if (f.type === "number") out[f.name] = Number(v);
      else if (f.type === "int") out[f.name] = Math.round(Number(v));
      else out[f.name] = v;
    }
    onSave(out);
  };
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title={isNew ? `Add ${noun}` : `Edit ${noun}`}
      description={!isNew ? "Your version is kept on re-extraction." : "Added items are marked “Added” and kept on re-extraction."}>
      <form onSubmit={submit} className="item-form">
        {fields.map((f) => {
          const id = `it-${f.name}`;
          const v = vals[f.name];
          if (f.type === "bool") return <Checkbox key={f.name} label={f.label} checked={!!v} onChange={(e) => set(f.name, e.target.checked)} />;
          return (
            <Field key={f.name} label={f.label + (f.required ? "" : " (optional)")} htmlFor={id} hint={f.type === "list" ? "One per line." : undefined}>
              {f.type === "select" ? (
                <Select id={id} value={String(v)} onChange={(e) => set(f.name, e.target.value)} required={f.required}>
                  {!f.required && <option value="">—</option>}
                  {Object.entries(f.options ?? {}).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </Select>
              ) : f.type === "textarea" || f.type === "list" ? (
                <Textarea id={id} value={String(v)} onChange={(e) => set(f.name, e.target.value)} required={f.required} />
              ) : (
                <Input id={id} value={String(v)} required={f.required} type={f.type === "number" || f.type === "int" ? "number" : "text"}
                  step={f.type === "int" ? 1 : "any"} onChange={(e) => set(f.name, e.target.value)} />
              )}
            </Field>
          );
        })}
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={pending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/** Loading / error wrapper for a section screen. */
export function SectionState({ isLoading, error }: { isLoading: boolean; error: Error | null }) {
  if (error) return <Notice tone="danger">{error.message}</Notice>;
  if (isLoading) return <EmptyState title="Loading…">Reading the extracted values.</EmptyState>;
  return null;
}
