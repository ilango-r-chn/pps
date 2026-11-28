import clsx from "clsx";
import type { ReactNode } from "react";

/**
 * Card (P-Card, D19): optional icon tile + title + one-line description in a divided header, then the body.
 * `flush` removes the body padding (tables that run edge to edge).
 */
export function Card({ title, titleLevel = 2, icon, description, actions, children, className, flush }: {
  title?: ReactNode; titleLevel?: 2 | 3; icon?: ReactNode; description?: ReactNode; actions?: ReactNode;
  children: ReactNode; className?: string; flush?: boolean;
}) {
  const H = titleLevel === 3 ? "h3" : "h2";
  return (
    <section className={clsx("card", flush && "card-flush", className)}>
      {(title || actions) && (
        <div className="card-head">
          {icon && <span className="card-icon" aria-hidden>{icon}</span>}
          <div className="card-heading">
            {title ? <H>{title}</H> : <span />}
            {description && <p className="card-desc">{description}</p>}
          </div>
          {actions && <div className="row card-actions">{actions}</div>}
        </div>
      )}
      <div className="card-body">{children}</div>
    </section>
  );
}

export function MetricCard({ value, label, sub }: { value: ReactNode; label: string; sub?: string }) {
  return (
    <div className="card metric-card">
      <small>{label}</small>
      <div className="metric-num">{value}</div>
      {sub && <small>{sub}</small>}
    </div>
  );
}
