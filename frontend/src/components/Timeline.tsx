import type { ReactNode } from "react";

/** Key-dates strip (P-Timeline). Steps without a date render with a neutral rule. */
export function Timeline({ items }: { items: { label: string; value: ReactNode; emphasis?: boolean; missing?: boolean }[] }) {
  return (
    <div className="timeline">
      {items.map((it, i) => (
        <div key={i} className={it.missing ? "muted-step" : undefined}>
          <small className="muted">{it.label}</small>
          <br />
          {it.emphasis ? <strong>{it.value}</strong> : it.value}
        </div>
      ))}
    </div>
  );
}
