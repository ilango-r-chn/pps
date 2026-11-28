import type { ReactNode } from "react";

import { StatusBadge } from "./StatusBadge";

export type ValueStatus = "ai" | "edited" | "confirmed" | "added";

/**
 * One extracted value (P-Field): label, effective value, status badge, citations, and the
 * evidence states from style guide p.5 — "Not found in RFP", superseded original, new AI value.
 */
export function ValueField({ label, value, status = "ai", citations, superseded, supersededBy, aiChanged, actions }: {
  label: string; value: ReactNode | null | undefined; status?: ValueStatus; citations?: ReactNode;
  superseded?: ReactNode; supersededBy?: string; aiChanged?: ReactNode; actions?: ReactNode;
}) {
  const missing = value === null || value === undefined || value === "";
  return (
    <div className="vfield">
      <span className="vlabel">{label}</span>
      <div className="vrow">
        <div>
          <span className={"vvalue" + (missing ? " missing" : "")}>{missing ? "Not found in RFP" : value}</span>
          {superseded && <span className="superseded"><del>{superseded}</del> <span className="muted">superseded{supersededBy ? ` by ${supersededBy}` : ""}</span></span>}
        </div>
        <span className="badge-group">
          <StatusBadge status={status} />
          {aiChanged !== undefined && <StatusBadge status="ai_changed" />}
        </span>
      </div>
      {(citations || aiChanged !== undefined || actions) && (
        <div className="vmeta">
          {citations}
          {aiChanged !== undefined && <small className="muted">AI now reads: {aiChanged}</small>}
          {actions}
        </div>
      )}
    </div>
  );
}
