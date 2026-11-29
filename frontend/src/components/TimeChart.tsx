import clsx from "clsx";
import type { CSSProperties, ReactNode } from "react";

import { Tooltip } from "./Tooltip";

export type ChartTone = "implementation" | "phase" | "om" | "om-phase" | "milestone" | "date";

export interface ChartRow {
  key: string;
  label: ReactNode;          // direct label (left column): identity is never colour alone
  sub?: ReactNode;           // e.g. the date or due time as written
  tone: ChartTone;
  start: number;             // axis units (days or months)
  end?: number;              // a bar when given, else a point
  tip: ReactNode;            // hover / focus detail
  className?: string;        // extra colour class (e.g. a key date's own colour)
}

export interface ChartGroup {
  key: string;
  title?: ReactNode;
  rows: ChartRow[];
}

/**
 * Time chart (P-Timeline, graphical view; D18). One horizontal axis: rows are labelled on the left, each with a bar
 * (a period) or a point (an event). Recessive grid, one "today" rule, tooltips on hover and keyboard focus.
 * It always sits next to a list view of the same values (the accessible table).
 */
/** A vertical line across the whole chart (e.g. a milestone), numbered at the top. `className` sets its colour
 *  through `--marker-color`; the caller lists the numbers with names in a legend, so colour is never the only cue. */
export interface ChartMarker { key: string; at: number; n: number; className: string; tip: ReactNode }

export function TimeChart({ groups, min, max, ticks, today, label, markers = [] }: {
  groups: ChartGroup[]; min: number; max: number; ticks: { at: number; label: string }[]; today?: number; label: string;
  markers?: ChartMarker[];
}) {
  const span = Math.max(max - min, 1e-9);
  const pct = (v: number) => `${((Math.min(Math.max(v, min), max) - min) / span) * 100}%`;
  const grid = (
    <>
      {ticks.map((t) => <span key={t.at} className="tchart-grid" style={{ left: pct(t.at) }} />)}
      {today !== undefined && today >= min && today <= max && <span className="tchart-today" style={{ left: pct(today) }} />}
      {markers.map((m) => <span key={m.key} className={clsx("tchart-marker", m.className)} style={{ left: pct(m.at) }} />)}
    </>
  );
  return (
    <div className="tchart" role="group" aria-label={label}>
      <div className="tchart-row tchart-axis" aria-hidden>
        <span />
        <div className="tchart-track">
          {ticks.map((t) => <small key={t.at} className="tchart-tick" style={{ left: pct(t.at) }}>{t.label}</small>)}
          {today !== undefined && today >= min && today <= max && <small className="tchart-tick tchart-today-label" style={{ left: pct(today) }}>Today</small>}
        </div>
      </div>
      {markers.length > 0 && (
        <div className="tchart-row tchart-marker-row">
          <span />
          <div className="tchart-track">
            {grid}
            {markers.map((m, i) => {
              // Markers in the same spot (within 1% of the axis) sit side by side, stepping left so none is hidden.
              const stack = markers.slice(0, i).filter((o) => Math.abs(o.at - m.at) <= span * 0.01).length;
              return (
                <Tooltip key={m.key} content={m.tip}>
                  <span tabIndex={0} className={clsx("tchart-marker-badge", m.className)}
                    style={{ left: pct(m.at), "--stack": stack } as CSSProperties}>{m.n}</span>
                </Tooltip>
              );
            })}
          </div>
        </div>
      )}
      {groups.map((g) => (
        <div key={g.key} className="tchart-group">
          {g.title && <div className="tchart-group-title"><small>{g.title}</small></div>}
          {g.rows.map((r) => (
            <div key={r.key} className="tchart-row">
              <div className="tchart-label">
                <span className={clsx(r.className === "kd-submission" && "tchart-label-strong")}>{r.label}</span>
                {r.sub && <small className="muted">{r.sub}</small>}
              </div>
              <div className="tchart-track">
                {grid}
                <Tooltip content={r.tip}>
                  {r.end !== undefined ? (
                    <span tabIndex={0} className={clsx("tchart-bar", `tone-${r.tone}`, r.className)}
                      style={{ left: pct(r.start), width: `calc(${pct(r.end)} - ${pct(r.start)})` }} />
                  ) : (
                    <span tabIndex={0} className={clsx("tchart-point", `tone-${r.tone}`, r.className)} style={{ left: pct(r.start) }} />
                  )}
                </Tooltip>
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

/** Evenly spaced ticks for a month axis: 1, 3, 6 or 12 months apart, labelled "M0", "M6"… */
export function monthTicks(min: number, max: number): { at: number; label: string }[] {
  const span = max - min;
  const step = span <= 8 ? 1 : span <= 24 ? 3 : span <= 60 ? 6 : 12;
  const out = [];
  for (let m = Math.ceil(min / step) * step; m <= max + 1e-9; m += step) out.push({ at: m, label: `M${m}` });
  return out;
}
