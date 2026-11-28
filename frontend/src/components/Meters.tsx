import clsx from "clsx";

/** Progress meter (P-Progress, D19): value of max, optional marker (e.g. the cut-off) with a label under it. */
export function Meter({ value, max, marker, tone = "accent", label }: {
  value: number; max: number; marker?: { value: number; label: string }; tone?: "accent" | "ok" | "warn"; label: string;
}) {
  const pct = (v: number) => `${Math.max(0, Math.min(100, (v / (max || 1)) * 100))}%`;
  return (
    <div className={clsx("meter", marker && "has-marker")} role="meter" aria-label={label}
      aria-valuemin={0} aria-valuemax={max} aria-valuenow={value}>
      <div className="meter-track"><span className={`meter-fill meter-${tone}`} style={{ width: pct(value) }} /></div>
      {marker && (
        <span className="meter-marker" style={{ left: pct(marker.value) }}>
          <i aria-hidden /><small>{marker.label}</small>
        </span>
      )}
    </div>
  );
}

/** Tracker (D19): one block per item, e.g. each qualification criterion met / not met. Titles give the detail. */
export function Tracker({ items, label }: { items: { key: string; state: "on" | "todo" | "off"; title: string }[]; label: string }) {
  return (
    <div className="tracker" role="img" aria-label={label}>
      {items.map((it) => <span key={it.key} className={`tracker-${it.state}`} title={it.title} />)}
    </div>
  );
}
