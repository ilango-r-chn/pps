import type { ReactNode } from "react";

/** Native disclosure (P-Disclosure): e.g. "1 duplicate removed", category tree nodes. */
export function Disclosure({ summary, open, children }: { summary: ReactNode; open?: boolean; children: ReactNode }) {
  return (
    <details className="disclosure" open={open}>
      <summary>{summary}</summary>
      <div className="disclosure-body">{children}</div>
    </details>
  );
}
