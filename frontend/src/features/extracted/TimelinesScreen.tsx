import { CalendarRange, Clock } from "lucide-react";
import { useOutletContext } from "react-router";

import { Tabs, TimeChart, monthTicks, type ChartGroup, type ChartMarker } from "../../components";
import type { Proposal } from "../proposals/api";
import { useSection, type CitedValue, type ItemLike, type SectionViews } from "./api";
import { CitedField, GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt, get } from "./components";
import { PHASE, UNIT } from "./labels";
import { placeMilestones, toMonths } from "./time";

type OverviewData = SectionViews["overview"]["data"];
const months = (n: number) => `${fmt(Math.round(n * 10) / 10)} month${n === 1 ? "" : "s"}`;

/** Timelines (spec §12.2): chart or list of the contract periods and milestones; implementation and O&M details. */
export function TimelinesScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "overview");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const d = q.data.data;
  const milestones = (
    <ItemTable path="milestones" group="milestones" noun="milestone" columns={[
      { label: "Milestone", render: (it) => <strong>{String(it.name)}</strong> },
      { label: "Phase", render: (it) => fmt(it.phase, PHASE) },
      { label: "Due", render: (it) => fmt(it.due) },
      { label: "Deliverables", render: (it) => fmt(it.deliverables) },
    ]} fields={[
      { name: "name", label: "Milestone", required: true },
      { name: "phase", label: "Phase", type: "select", options: { implementation: "Implementation", om: "O&M", other: "Other" }, required: true },
      { name: "due", label: "Due (absolute or relative, e.g. T1 + 6 months)" }, { name: "deliverables", label: "Deliverables", type: "list" },
    ]} />
  );
  return (
    <SectionProvider proposalId={p.id} section="overview" view={q.data} label="Timelines">
      <RunBanner section="overview" />
      <GroupCard group="milestones" icon={<CalendarRange />} description="Contract periods and milestones" title="Timeline">
        <Tabs label="Timeline view" tabs={[
          { value: "chart", label: "Chart", content: <TimelineChart data={d} /> },
          { value: "list", label: "Milestones list", content: milestones },
        ]} />
      </GroupCard>

      <div className="grid-2">
        {(["implementation_timeline", "om_timeline"] as const).map((t) => (
          <GroupCard key={t} group={t} icon={<Clock />} title={t === "om_timeline" ? "O&M timeline" : "Implementation timeline"}>
            <CitedField label="Duration" path={`${t}.duration_value`} group={t} kind="number"
              render={(v) => `${fmt(v)} ${fmt((get(d, `${t}.duration_unit`) as CitedValue)?.value, UNIT)}`} />
            <CitedField label="Unit" path={`${t}.duration_unit`} group={t} kind="select" options={UNIT} />
            <CitedField label="Starts from" path={`${t}.start_trigger`} group={t} />
            {t === "om_timeline" && <CitedField label="Extension options" path="om_timeline.extension_options" group={t} kind="textarea" />}
            {((get(d, `${t}.phases`) ?? []) as ItemLike[]).length > 0 && (
              <div className="vfield"><span className="vlabel">Phases</span>
                {((get(d, `${t}.phases`) ?? []) as ItemLike[]).map((ph, i) => (
                  <div key={i}><strong>{String(ph.name)}</strong> <span className="muted">{ph.duration_value ? `${fmt(ph.duration_value)} ${fmt(ph.duration_unit, UNIT)}` : ""}</span></div>
                ))}
              </div>
            )}
          </GroupCard>
        ))}
      </div>
    </SectionProvider>
  );
}

interface PhaseLike { name?: unknown; duration_value?: unknown; duration_unit?: unknown; description?: unknown }
type PhasePlan =
  | { kind: "sequence"; rows: { name: string; start: number; end: number; tip: string }[]; skipped: string[] }
  | { kind: "deadlines"; rows: { name: string; at: number; tip: string }[]; skipped: string[] }
  | { kind: "none"; skipped: string[] };

/**
 * How to draw an RFP's phases (code decides, never the model). Lengths that add up to the total (±5%) are a sequence
 * of bars. Values that add up to more but each fit inside the total are times from the start ("by month 8"), drawn
 * as points. Anything else isn't drawn. `unit` converts each phase to the chart's unit (months or years).
 */
function planPhases(phases: PhaseLike[], total: number | null, unit: (v: unknown, u: unknown) => number | null): PhasePlan {
  const timed = phases.map((ph) => ({ name: String(ph.name ?? "").replace(/[\s·]+$/, "").trim(), v: unit(ph.duration_value, ph.duration_unit) }));
  const known = timed.filter((t): t is { name: string; v: number } => t.v !== null && t.v > 0);
  const skipped = timed.filter((t) => t.v === null || t.v <= 0).map((t) => t.name).filter(Boolean);
  if (!known.length) return { kind: "none", skipped };
  const sum = known.reduce((x, t) => x + t.v, 0);
  if (total === null || sum <= total * 1.05) {
    let at = 0;
    return { kind: "sequence", skipped, rows: known.map((t) => {
      const r = { name: t.name, start: at, end: at + t.v, tip: `${t.name}: ${fmt(t.v)}` };
      at += t.v;
      return r;
    }) };
  }
  if (known.every((t) => t.v <= total * 1.05)) {
    return { kind: "deadlines", skipped, rows: [...known].sort((x, y) => x.v - y.v).map((t) => ({ name: t.name, at: t.v, tip: t.name })) };
  }
  return { kind: "none", skipped: [...skipped, ...known.map((t) => t.name)] };
}

/** A tick for every month of implementation, labelled "M0", "M1"… */
function everyMonth(max: number): { at: number; label: string }[] {
  return Array.from({ length: Math.floor(max + 1e-9) + 1 }, (_, m) => ({ at: m, label: `M${m}` }));
}

/** Year ticks for the O&M axis: every 1, 2 or 5 years, labelled "Y0", "Y2"… */
function yearTicks(max: number): { at: number; label: string }[] {
  const step = max <= 10 ? 1 : max <= 20 ? 2 : 5;
  const out = [];
  for (let y = 0; y <= max + 1e-9; y += step) out.push({ at: y, label: `Y${y}` });
  return out;
}
const years = (n: number) => `${fmt(Math.round(n * 10) / 10)} year${n === 1 ? "" : "s"}`;
const toYears = (v: unknown, u: unknown) => { const m = toMonths(v, u); return m === null ? null : m / 12; };

/** Implementation (months, with the RFP's phases and the start of O&M as a point), O&M (years), and milestones. */
function TimelineChart({ data }: { data: OverviewData }) {
  const cited = <T,>(t: "implementation_timeline" | "om_timeline", f: string) => (data[t] as Record<string, CitedValue<T>> | undefined)?.[f]?.value;
  const impl = toMonths(cited("implementation_timeline", "duration_value"), cited("implementation_timeline", "duration_unit"));
  const omMonths = toMonths(cited("om_timeline", "duration_value"), cited("om_timeline", "duration_unit"));
  const om = omMonths === null ? null : omMonths / 12;
  const implFrom = cited<string>("implementation_timeline", "start_trigger");
  const omFrom = cited<string>("om_timeline", "start_trigger");
  const { placed, unplaced, roots } = placeMilestones((data.milestones ?? []) as ItemLike[]);
  const implPlan = planPhases((data.implementation_timeline?.phases ?? []) as PhaseLike[], impl, toMonths);
  const omPlan = planPhases((data.om_timeline?.phases ?? []) as PhaseLike[], om, toYears);

  // ---------------------------------------------------------------- implementation, in months
  const implRows: ChartGroup["rows"] = [];
  if (impl !== null) {
    implRows.push({ key: "impl", tone: "implementation", label: "Implementation", sub: months(impl), start: 0, end: impl,
      tip: <><strong>Implementation</strong>: {months(impl)}{implFrom ? <>, from {implFrom}</> : null}</> });
  }
  if (implPlan.kind === "sequence") {
    implPlan.rows.forEach((r, i) => implRows.push({ key: `ph-${i}`, tone: "phase", label: r.name, sub: `${months(r.end - r.start)}`,
      start: r.start, end: r.end, tip: <><strong>{r.name}</strong><br />Month {fmt(Math.round(r.start * 10) / 10)} to {fmt(Math.round(r.end * 10) / 10)}</> }));
  }
  const implEnd = impl ?? (implPlan.kind === "deadlines" ? Math.max(...implPlan.rows.map((r) => r.at)) : implPlan.kind === "sequence" ? implPlan.rows[implPlan.rows.length - 1].end : null);
  // Milestones on the implementation axis are few, so each is a vertical line in its own colour, numbered in time order
  // (eight distinct hues; any further ones are grey rather than a repeated colour). O&M start is always the dark line.
  const marks: { key: string; at: number; name: string; when: string; om?: boolean }[] = [
    ...(implPlan.kind === "deadlines" ? implPlan.rows.map((r, i) => ({ key: `ph-${i}`, at: r.at, name: r.name, when: `by month ${fmt(r.at)}` })) : []),
    ...(implEnd !== null && omMonths !== null ? [{ key: "om-start", at: implEnd, name: "O&M starts", when: `month ${fmt(implEnd)}${omFrom ? ` · ${omFrom}` : ""}`, om: true }] : []),
  ];
  marks.sort((a, b) => a.at - b.at || Number(!!a.om) - Number(!!b.om));
  let hue = 0;
  const markers: (ChartMarker & { name: string; when: string })[] = marks.map((m, i) => ({
    key: m.key, at: m.at, n: i + 1, name: m.name, when: m.when,
    className: m.om ? "mk-om" : ++hue <= 8 ? `mk-${hue}` : "mk-other",
    tip: <><strong>{i + 1}. {m.name}</strong><br />{m.when}</>,
  }));
  // Each milestone also keeps its own row: a point in the line's colour, labelled with the line's number.
  markers.forEach((m) => implRows.push({
    key: `row-${m.key}`, tone: m.className === "mk-om" ? "om" : "milestone", className: `has-marker ${m.className}`,
    label: <><span className={`tchart-marker-badge is-inline ${m.className}`} aria-hidden>{m.n}</span> {m.name}</>, sub: m.when,
    start: m.at, tip: m.tip,
  }));

  // ---------------------------------------------------------------- O&M, in years
  const omRows: ChartGroup["rows"] = [];
  if (om !== null) {
    omRows.push({ key: "om", tone: "om", label: "Operations & maintenance", sub: years(om), start: 0, end: om,
      tip: <><strong>O&amp;M</strong>: {years(om)}{omFrom ? <>, from {omFrom}</> : null}</> });
    if (omPlan.kind === "sequence") {
      omPlan.rows.forEach((r, i) => omRows.push({ key: `omph-${i}`, tone: "om-phase", label: r.name, sub: years(r.end - r.start),
        start: r.start, end: r.end, tip: <><strong>{r.name}</strong><br />Year {fmt(Math.round(r.start * 10) / 10)} to {fmt(Math.round(r.end * 10) / 10)}</> }));
    } else if (omPlan.kind === "deadlines") {
      omPlan.rows.forEach((r, i) => omRows.push({ key: `omph-${i}`, tone: "milestone", label: r.name, sub: `by year ${fmt(r.at)}`,
        start: r.at, tip: <><strong>{r.name}</strong><br />By year {fmt(r.at)} of O&amp;M</> }));
    }
  }
  const extension = cited<string>("om_timeline", "extension_options");

  // ---------------------------------------------------------------- milestones (months from their T-anchor)
  const anchorTitle = (root: string) => root === "START"
    ? "Milestones, months from the contract start"
    : `Milestones, months from ${root}${roots.get(root) ? ` (${roots.get(root)})` : ""}`;
  const msGroups: ChartGroup[] = [...roots.keys()].map((root) => ({
    key: root, title: anchorTitle(root),
    rows: placed.filter((m) => m.root === root).sort((a, b) => a.at - b.at).map((m, i) => ({
      key: `${m.item.item_key}-${i}`, tone: "milestone" as const, label: String(m.item.name ?? ""), sub: fmt(m.item.due),
      start: m.at, tip: <><strong>{String(m.item.name ?? "")}</strong><br />{fmt(m.item.due)} ≈ {months(m.at)}
        {(m.item.deliverables as string[] | undefined)?.length ? <><br />{fmt(m.item.deliverables)}</> : null}</>,
    })),
  }));

  if (!implRows.length && !omRows.length && !msGroups.length) {
    return <p className="muted">No duration or milestone with a computable time yet. See the milestones list.</p>;
  }
  const skippedImpl = implPlan.skipped;
  return (
    <div className="timeline-charts">
      {implRows.length > 0 && (
        <section className="timeline-chart">
          <h3>Implementation <small className="muted">· months{implFrom ? ` from ${implFrom}` : ""}</small></h3>
          <TimeChart label="Implementation timeline in months" groups={[{ key: "impl", rows: implRows }]} min={0}
            max={Math.max(1, implEnd ?? 1) * 1.03} ticks={everyMonth(Math.max(1, implEnd ?? 1))} markers={markers} />
          {implPlan.kind === "sequence" && <div className="chart-legend" aria-label="Colour key">
            <span><i className="tone-implementation" aria-hidden />Implementation</span><span><i className="tone-phase" aria-hidden />Phase</span>
          </div>}
          {implPlan.kind === "deadlines" && <p><small className="muted">The RFP gives each phase as a time from the start of implementation
            (its figures add up to more than {months(impl ?? 0)}), so each is drawn as the month it's due by.</small></p>}
          {skippedImpl.length > 0 && <p><small className="muted">Phases without a duration: {skippedImpl.join(", ")}.</small></p>}
        </section>
      )}
      {omRows.length > 0 && (
        <section className="timeline-chart">
          <h3>Operations &amp; maintenance <small className="muted">· years{omFrom ? ` from ${omFrom}` : ""}</small></h3>
          <TimeChart label="Operations and maintenance timeline in years" groups={[{ key: "om", rows: omRows }]} min={0}
            max={Math.max(1, om ?? 1) * 1.04} ticks={yearTicks(Math.max(1, om ?? 1))} />
          {extension && <p><small className="muted">Extension: {extension}</small></p>}
          {omPlan.skipped.length > 0 && <p><small className="muted">O&amp;M phases without a duration: {omPlan.skipped.length}; see the O&amp;M timeline card.</small></p>}
        </section>
      )}
      {msGroups.length > 0 && (
        <section className="timeline-chart">
          <h3>Milestones <small className="muted">· months from each anchor (T0, T1…)</small></h3>
          {msGroups.map((g) => {
            const max = Math.max(1, ...placed.filter((m) => m.root === g.key).map((m) => m.at));
            return <TimeChart key={g.key} label={String(g.title)} groups={[g]} min={0} max={max * 1.04} ticks={monthTicks(0, max)} />;
          })}
          {unplaced.length > 0 && <p><small className="muted">Not on the chart (no computable due time): {unplaced.map((m) => String(m.name)).join(", ")}.</small></p>}
        </section>
      )}
    </div>
  );
}
