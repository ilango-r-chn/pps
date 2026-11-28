import type { ReactNode } from "react";

/** Segmented filter (P-Tabs look, D19): one option pressed at a time; filters a view, no panels. */
export function Segmented<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; count?: number }[]; label: string;
}) {
  return (
    <div className="tabs-list segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" className={"tab-trigger" + (o.value === value ? " active" : "")}
          aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}{o.count !== undefined && <span className="tab-count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}
