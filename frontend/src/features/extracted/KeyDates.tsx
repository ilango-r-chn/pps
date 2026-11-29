import { CalendarDays, Clock, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button, Dialog, DialogActions, Segmented, StatusBadge, TimeChart, useToast } from "../../components";
import { formatDate } from "../proposals/format";
import type { ItemLike } from "./api";
import { Cites, GroupCard, ItemDialog, fmt, useSectionCtx, type FieldDef } from "./components";
import { KEY_DATE } from "./labels";
import { BAR_ALWAYS, BAR_TYPES, byDate, dayOf, kdClass, monthTicksForDays, todayDay } from "./time";

const PATH = "key_dates";
const FIELDS: FieldDef[] = [
  { name: "type", label: "Event type", type: "select", options: KEY_DATE, required: true },
  { name: "label", label: "Event (as written)", required: true },
  { name: "date", label: "Date (YYYY-MM-DD or YYYY-MM-DDTHH:MM+05:30)" },
  { name: "raw_text", label: "Original wording", required: true },
];

export const dateText = (it: ItemLike) => (it.date
  ? formatDate(String(it.date).slice(0, 10)) + (String(it.date).length > 10 ? " " + String(it.date).slice(11, 16) : "")
  : "No date stated");
const nameOf = (it: Record<string, unknown>) => (it.type === "other" ? String(it.label ?? "") : fmt(it.type, KEY_DATE));

export function daysLeft(it: ItemLike): string | null {
  const d = dayOf(it.date);
  if (d === null) return null;
  const n = d - todayDay();
  return n > 1 ? `in ${n} days` : n === 1 ? "tomorrow" : n === 0 ? "today" : "passed";
}

interface BarEntry { key: string; type: string; item: ItemLike | null; rank: number }

/** Tiles for the bar: the bidding-process types in order (clarification and submission always, "–" when not given),
 *  dated "other" events slotted in by date. Bid validity and undated other events go on the "Other dates" line. */
export function barEntries(dates: ItemLike[]): BarEntry[] {
  const out: BarEntry[] = [];
  BAR_TYPES.forEach((t, i) => {
    const it = dates.find((d) => d.type === t);
    if (it || BAR_ALWAYS.has(t)) out.push({ key: it ? String(it.item_key) : `missing:${t}`, type: t, item: it ?? null, rank: i });
  });
  for (const it of dates.filter((d) => d.type === "other" && dayOf(d.date) !== null)) {
    const day = dayOf(it.date) as number;
    const before = out.filter((e) => e.item && (dayOf(e.item.date) ?? Infinity) <= day).map((e) => e.rank);
    out.push({ key: String(it.item_key), type: "other", item: it, rank: (before.length ? Math.max(...before) : -1) + 0.5 });
  }
  return out.sort((x, y) => x.rank - y.rank);
}

/**
 * Key dates (D18/D19): one tile per date with everything on it — the date, the wording as written, the source, the
 * user's status and edit/delete. Empty tiles offer "Add date". Dates outside the bar sit on one "Other dates" line.
 * A Tiles/Chart switch replaces the old details section.
 */
export function KeyDates() {
  const { view, actions } = useSectionCtx();
  const toast = useToast();
  const [mode, setMode] = useState<"tiles" | "chart">("tiles");
  const [editing, setEditing] = useState<{ item: ItemLike | null; adding: boolean } | null>(null);
  const [removing, setRemoving] = useState<ItemLike | null>(null);
  const dates = ((view.data as { key_dates?: ItemLike[] }).key_dates ?? []) as ItemLike[];
  const canEdit = !!view.groups.find((g) => g.name === PATH)?.can_edit;
  const entries = barEntries(dates);
  const inBar = new Set(entries.map((e) => e.key));
  const others = dates.filter((d) => !inBar.has(String(d.item_key))).sort(byDate);
  const dated = dates.filter((d) => dayOf(d.date) !== null).sort(byDate);
  const deleted = view.deleted.filter((d) => d.path === PATH);
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const revert = (key: string) => actions.revert.mutate(`${PATH}|${key}`, { onError });

  return (
    <GroupCard group={PATH} icon={<CalendarDays />} title="Key dates" description="Click a source chip to open the page"
      className="key-dates-card" actions={<>
        {dated.length > 0 && <Segmented label="Key dates view" value={mode} onChange={setMode}
          options={[{ value: "tiles", label: "Tiles" }, { value: "chart", label: "Chart" }]} />}
        {canEdit && <Button size="sm" onClick={() => setEditing({ item: null, adding: true })}><Plus aria-hidden /> Add date</Button>}
      </>}>
      {mode === "chart" ? <KeyDatesChart dated={dated} undated={dates.length - dated.length} /> : (
        <ol className="date-bar">
          {entries.map(({ key, type, item }) => (
            <li key={key}>
              {item ? (
                <DateTile item={item} canEdit={canEdit} onEdit={() => setEditing({ item, adding: false })}
                  onDelete={() => setRemoving(item)} onRevert={() => revert(key)} />
              ) : (
                <div className={`date-tile ${kdClass(type)} is-empty`}>
                  <span className="date-tile-label">{fmt(type, KEY_DATE)}</span>
                  <span className="date-tile-date">–</span>
                  <span className="date-tile-raw">Not stated in the RFP</span>
                  {canEdit && <Button variant="ghost" size="sm" className="date-tile-add"
                    onClick={() => setEditing({ item: { type, label: fmt(type, KEY_DATE) }, adding: true })}><Plus aria-hidden /> Add date</Button>}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      {(others.length > 0 || deleted.length > 0) && (
        <div className="date-others">
          {others.length > 0 && <span className="date-others-title">Other dates</span>}
          {others.map((it) => {
            const review = view.review[`${PATH}|${it.item_key}`];
            return (
              <span key={String(it.item_key)} className={`date-other ${kdClass(it.type)}`}>
                <span className="date-dot" aria-hidden />
                <strong>{nameOf(it)}</strong>
                <span className="date-other-text" title={String(it.raw_text ?? "")}>{it.date ? dateText(it) : `“${String(it.raw_text ?? "")}”`}</span>
                {review && review.status !== "deleted" && <StatusBadge status={review.status} />}
                <Cites citations={it.citations} />
                {canEdit && <>
                  <Button variant="ghost" size="sm" aria-label={`Edit ${nameOf(it)}`} onClick={() => setEditing({ item: it, adding: false })}><Pencil aria-hidden /></Button>
                  <Button variant="ghost" size="sm" aria-label={`Delete ${nameOf(it)}`} onClick={() => setRemoving(it)}><Trash2 aria-hidden /></Button>
                </>}
              </span>
            );
          })}
          {deleted.map((d) => (
            <span key={d.item_key} className="date-other is-deleted">
              <del>{nameOf(d.item as ItemLike)}</del> <small className="muted">deleted</small>
              {canEdit && <Button variant="link" onClick={() => revert(d.item_key)}>Restore</Button>}
            </span>
          ))}
        </div>
      )}

      {editing && (
        <ItemDialog noun="key date" fields={FIELDS} initial={editing.item} adding={editing.adding} pending={actions.saveItem.isPending}
          onClose={() => setEditing(null)}
          onSave={(item) => actions.saveItem.mutate(
            { listPath: PATH, itemKey: editing.adding ? undefined : String(editing.item?.item_key), item },
            { onSuccess: () => setEditing(null), onError })} />
      )}
      {removing && (
        <Dialog open onOpenChange={(o) => !o && setRemoving(null)} title="Delete key date?"
          description="It is hidden from this proposal and stays deleted on re-extraction. You can restore it.">
          <p><strong>{nameOf(removing)}</strong> · {removing.date ? dateText(removing) : String(removing.raw_text ?? "")}</p>
          <DialogActions>
            <Button onClick={() => setRemoving(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => actions.deleteItem.mutate({ listPath: PATH, itemKey: String(removing.item_key) },
              { onSuccess: () => setRemoving(null), onError })}>Delete</Button>
          </DialogActions>
        </Dialog>
      )}
    </GroupCard>
  );
}

/** One date: event, date, time and countdown, wording as written, superseded/conflicting values, status, source, actions. */
function DateTile({ item: it, canEdit, onEdit, onDelete, onRevert }: {
  item: ItemLike; canEdit: boolean; onEdit: () => void; onDelete: () => void; onRevert: () => void;
}) {
  const { view } = useSectionCtx();
  const review = view.review[`${PATH}|${it.item_key}`];
  const day = dayOf(it.date);
  const left = it.type === "submission_deadline" ? daysLeft(it) : null;
  const raw = String(it.raw_text ?? "").trim();
  const alts = review ? [] : it.alternatives ?? [];
  return (
    <div className={`date-tile ${kdClass(it.type)}`}>
      <div className="date-tile-head">
        <span className="date-tile-label">{nameOf(it)}</span>
        {canEdit && (
          <span className="date-tile-actions">
            <Button variant="ghost" size="sm" aria-label={`Edit ${nameOf(it)}`} onClick={onEdit}><Pencil aria-hidden /></Button>
            <Button variant="ghost" size="sm" aria-label={`Delete ${nameOf(it)}`} onClick={onDelete}><Trash2 aria-hidden /></Button>
          </span>
        )}
      </div>
      <span className="date-tile-date">{day !== null ? formatDate(String(it.date).slice(0, 10)) : "–"}</span>
      <span className="date-tile-foot">
        {day !== null && String(it.date).length > 10 && <span className="date-tile-time"><Clock aria-hidden />{String(it.date).slice(11, 16)}</span>}
        {left && left !== "passed" && <span className="date-tile-left">{left}</span>}
        {day !== null && day < todayDay() && <span className="date-tile-passed">passed</span>}
      </span>
      {raw && <span className="date-tile-raw" title={raw}>“{raw}”</span>}
      {alts.map((a, i) => (
        <span key={i} className="date-tile-alt">
          {a.superseded_by_document_id
            ? <>Was <del>{a.date ? dateText(a as ItemLike) : String(a.raw_text ?? "")}</del> (superseded)</>
            : <>Also stated: {a.date ? dateText(a as ItemLike) : String(a.raw_text ?? "")}</>}
        </span>
      ))}
      <span className="date-tile-meta">
        {review && review.status !== "deleted" && <StatusBadge status={review.status} />}
        {review?.ai_changed && <StatusBadge status="ai_changed" />}
        <Cites citations={it.citations} />
      </span>
      {canEdit && review && (review.status === "edited" || review.ai_changed) && (
        <Button variant="link" className="date-tile-revert" onClick={onRevert}>
          <RotateCcw aria-hidden /> {review.ai_changed ? "Use new AI value" : "Use AI value"}
        </Button>
      )}
    </div>
  );
}

function KeyDatesChart({ dated, undated }: { dated: ItemLike[]; undated: number }) {
  const days = dated.map((d) => dayOf(d.date) as number);
  const today = todayDay();
  const lo = Math.min(...days, today), hi = Math.max(...days, today);
  const pad = Math.max(7, Math.round((hi - lo) * 0.04));
  const min = lo - pad, max = hi + pad;
  return (
    <>
      <TimeChart label="Key dates on a calendar" min={min} max={max} ticks={monthTicksForDays(min, max)} today={today}
        groups={[{ key: "dates", rows: dated.map((d) => ({
          key: String(d.item_key), tone: "date" as const, className: kdClass(d.type), label: nameOf(d), sub: dateText(d),
          start: dayOf(d.date) as number,
          tip: <><strong>{nameOf(d)}</strong><br />{dateText(d)}<br />{String(d.raw_text ?? "")}</>,
        })) }]} />
      {undated > 0 && <p><small className="muted">{undated} date{undated === 1 ? " is" : "s are"} relative or not stated (e.g. “45 days from LoI”); see the tiles and Other dates.</small></p>}
    </>
  );
}
