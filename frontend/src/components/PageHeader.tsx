import type { ReactNode } from "react";

/** P-PageHeader, compact (D17): no crumb line — the top bar already names the page (D16). */
export function PageHeader({ title, description, actions }: {
  title: ReactNode; description?: ReactNode; actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="row between">
        <div>
          <h1>{title}</h1>
          {description && <p className="desc">{description}</p>}
        </div>
        {actions && <div className="row">{actions}</div>}
      </div>
    </div>
  );
}
