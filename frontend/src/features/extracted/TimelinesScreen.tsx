import { CalendarRange, Clock } from "lucide-react";
import { useOutletContext } from "react-router";

import { Tabs, TimeChart, monthTicks, type ChartGroup } from "../../components";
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

/** Contract periods as bars (O&M drawn after implementation) and milestones as points, one month axis per anchor. */
function TimelineChart({ data }: { data: OverviewData }) {
  const dur = (t: "implementation_timeline" | "om_timeline") =>
    toMonths((data[t]?.duration_value as CitedValue)?.value, (data[t]?.duration_unit as CitedValue)?.value);
  const impl = dur("implementation_timeline"), om = dur("om_timeline");
  const trigger = (t: "implementation_timeline" | "om_timeline") => (data[t]?.start_trigger as CitedValue<string>)?.value;
  const { placed, unplaced, roots } = placeMilestones((data.milestones ?? []) as ItemLike[]);

  const periods: ChartGroup | null = impl !== null || om !== null ? {
    key: "periods", title: "Contract periods", rows: [
      ...(impl !== null ? [{ key: "impl", tone: "implementation" as const, label: "Implementation", sub: months(impl),
        start: 0, end: impl, tip: <><strong>Implementation</strong>: {months(impl)}{trigger("implementation_timeline") ? <>, from {trigger("implementation_timeline")}</> : null}</> }] : []),
      ...(om !== null ? [{ key: "om", tone: "om" as const, label: "Operations & maintenance", sub: months(om),
        start: impl ?? 0, end: (impl ?? 0) + om, tip: <><strong>O&M</strong>: {months(om)}{trigger("om_timeline") ? <>, from {trigger("om_timeline")}</> : null}</> }] : []),
    ],
  } : null;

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

  if (!periods && !msGroups.length) {
    return <p className="muted">No duration or milestone with a computable time yet. See the milestones list.</p>;
  }
  const charts = [
    ...(periods ? [{ groups: [periods], max: Math.max(1, (impl ?? 0) + (om ?? 0)) }] : []),
    ...msGroups.map((g) => ({ groups: [g], max: Math.max(1, ...placed.filter((m) => m.root === g.key).map((m) => m.at)) })),
  ];
  return (
    <>
      {charts.map((c) => (
        <TimeChart key={c.groups[0].key} label={String(c.groups[0].title)} groups={c.groups} min={0}
          max={c.max * 1.04} ticks={monthTicks(0, c.max)} />
      ))}
      <div className="chart-legend" aria-label="Colour key">
        <span><i className="tone-implementation" aria-hidden />Implementation</span>
        <span><i className="tone-om" aria-hidden />Operations &amp; maintenance{impl !== null && om !== null ? " (drawn after implementation)" : ""}</span>
        <span><i className="tone-milestone legend-diamond" aria-hidden />Milestone</span>
      </div>
      {unplaced.length > 0 && <p><small className="muted">Not on the chart (no computable due time): {unplaced.map((m) => String(m.name)).join(", ")}.</small></p>}
    </>
  );
}
