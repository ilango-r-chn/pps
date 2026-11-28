/** Time helpers for the key-dates and timeline charts. Code, not the model, places values on an axis. */
import type { ItemLike } from "./api";

const PER_MONTH: Record<string, number> = { day: 1 / 30.44, week: 1 / 4.345, month: 1, year: 12 };

/** Months in `value unit` (days/weeks/months/years), or null. */
export function toMonths(value: unknown, unit: unknown): number | null {
  if (typeof value !== "number" || typeof unit !== "string") return null;
  const k = unit.replace(/s$/, "");
  return k in PER_MONTH ? value * PER_MONTH[k] : null;
}

/* ------------------------------------------------------------------ key dates */

/** Key-date types in bidding order: the top bar shows these (bid validity stays in the details list). */
export const BAR_TYPES = ["issue_date", "clarification_deadline", "pre_bid_meeting", "submission_deadline",
  "technical_presentation", "commercial_opening", "expected_award", "contract_start"] as const;
/** Always shown in the bar, with "–" when the RFP gives no date. */
export const BAR_ALWAYS = new Set<string>(["clarification_deadline", "submission_deadline"]);

const KD_CLASS: Record<string, string> = {
  issue_date: "kd-issue", clarification_deadline: "kd-query", pre_bid_meeting: "kd-prebid",
  submission_deadline: "kd-submission", technical_presentation: "kd-present", commercial_opening: "kd-opening",
  expected_award: "kd-award", contract_start: "kd-start",
};
/** CSS class giving a key date its own colour (tile, dot, chart point). */
export const kdClass = (type: unknown): string => KD_CLASS[String(type)] ?? "kd-other";

/** Day number (UTC) of an ISO date or datetime; null when absent or unreadable. */
export function dayOf(iso: unknown): number | null {
  if (typeof iso !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(iso)) return null;
  const t = Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)) - 1, Number(iso.slice(8, 10)));
  return Number.isNaN(t) ? null : Math.floor(t / 86_400_000);
}

export const todayDay = () => Math.floor(Date.now() / 86_400_000);

/** Sort key dates by date (undated last, in extraction order). */
export const byDate = (a: ItemLike, b: ItemLike) => {
  const x = dayOf(a.date), y = dayOf(b.date);
  return x === null ? (y === null ? 0 : 1) : y === null ? -1 : x - y;
};

/** First-of-month ticks between two day numbers, thinned to at most ~8 labels. */
export function monthTicksForDays(min: number, max: number): { at: number; label: string }[] {
  const start = new Date(min * 86_400_000);
  const ticks: { at: number; label: string }[] = [];
  for (let d = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 1)); d.getTime() / 86_400_000 <= max;
    d = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1))) {
    ticks.push({ at: d.getTime() / 86_400_000, label: d.toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" }) });
  }
  const every = Math.max(1, Math.ceil(ticks.length / 8));
  return ticks.filter((_, i) => i % every === 0);
}

/* ------------------------------------------------------------------ relative due times (milestones) */

interface Due { defines?: string; anchor: string | null; offset: number | null }

/**
 * Read a due time as written: "T1 + 6.5 months", "T2 = T1 + 15 days", "T0", "12 weeks", "within 90 days".
 * anchor null = from the contract start. offset null = not a computable time ("NA", "T1 = T0 + months").
 */
export function parseDue(text: unknown): Due | null {
  if (typeof text !== "string" || !text.trim()) return null;
  const s = text.replace(/\(.*?\)/g, " ").replace(/\s+/g, " ").trim();
  const def = /^(T\d+)\s*=\s*(.*)$/i.exec(s);
  const rhs = def ? def[2] : s;
  const m = /^(?:(T\d+)\b)?\s*(?:\+\s*)?(?:within\s+|by\s+)?(?:(\d+(?:\.\d+)?)\s*(day|week|month|year)s?)?/i.exec(rhs.trim());
  if (!m || (!m[1] && !m[2])) return def ? { defines: def[1].toUpperCase(), anchor: null, offset: null } : null;
  const anchor = m[1] ? m[1].toUpperCase() : null;
  const offset = m[2] && m[3] ? Number(m[2]) * PER_MONTH[m[3].toLowerCase()] : m[1] && !/\+/.test(rhs) ? 0 : null;
  return { defines: def?.[1].toUpperCase(), anchor, offset };
}

export interface PlacedMilestone { item: ItemLike; root: string; at: number }

/**
 * Place milestones on month axes. Anchors (T0, T1…) defined by other milestones ("T2 = T1 + 15 days") are resolved
 * to the earliest anchor they chain back to; each root anchor gets its own axis. Returns placed and unplaced items.
 */
export function placeMilestones(items: ItemLike[]): { placed: PlacedMilestone[]; unplaced: ItemLike[]; roots: Map<string, string> } {
  const parsed = items.map((it) => ({ it, due: parseDue(it.due) }));
  // anchor -> position relative to another anchor
  const defs = new Map<string, { anchor: string | null; offset: number }>();
  for (const { due } of parsed) {
    if (due?.defines && due.offset !== null && due.anchor !== due.defines && !defs.has(due.defines)) {
      defs.set(due.defines, { anchor: due.anchor, offset: due.offset });
    }
  }
  const resolve = (a: string | null, seen = new Set<string>()): { root: string; offset: number } => {
    if (a === null) return { root: "START", offset: 0 };
    const d = defs.get(a);
    if (!d || seen.has(a)) return { root: a, offset: 0 };
    seen.add(a);
    const up = resolve(d.anchor, seen);
    // "T0 = 0 month" defines T0 as the start of its own axis, not as the contract start
    return d.anchor === null && d.offset === 0 ? { root: a, offset: 0 } : { root: up.root, offset: up.offset + d.offset };
  };
  const placed: PlacedMilestone[] = [];
  const unplaced: ItemLike[] = [];
  const roots = new Map<string, string>();      // root anchor -> name of the milestone that is exactly that anchor
  for (const { it, due } of parsed) {
    if (!due || due.offset === null) { unplaced.push(it); continue; }
    const base = due.defines && due.anchor === null && due.offset === 0 ? { root: due.defines, offset: 0 } : resolve(due.anchor);
    const at = base.offset + due.offset;
    placed.push({ item: it, root: base.root, at });
    if (at === 0 && !roots.has(base.root)) roots.set(base.root, String(it.name ?? ""));
  }
  for (const p of placed) if (!roots.has(p.root)) roots.set(p.root, "");
  return { placed, unplaced, roots };
}
