import type { ReactNode } from "react";

export function Table({ head, children, label }: { head?: ReactNode[]; children: ReactNode; label?: string }) {
  return (
    <div className="table-scroll">
      <table className="table" aria-label={label}>
        {head && <thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>}
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
