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

export type MetricTone = "info" | "success" | "warning" | "danger" | "neutral";

/** Metric tile (P-Metrics, D19): coloured icon tile, label, big number, sub line. With `onClick` it is a toggle
 *  (e.g. filter a list by this status); `active` shows it pressed. */
export function MetricCard({ value, label, sub, icon, tone = "info", onClick, active }: {
  value: ReactNode; label: string; sub?: ReactNode; icon?: ReactNode; tone?: MetricTone; onClick?: () => void; active?: boolean;
}) {
  const body = (
    <>
      <div className="metric-top">
        <small>{label}</small>
        {icon && <span className={`metric-icon tone-${tone}`} aria-hidden>{icon}</span>}
      </div>
      <div className="metric-num">{value}</div>
      {sub && <small>{sub}</small>}
    </>
  );
  return onClick ? (
    <button type="button" className={clsx("card metric-card is-button", active && "is-active")} aria-pressed={!!active} onClick={onClick}>{body}</button>
  ) : <div className="card metric-card">{body}</div>;
}
