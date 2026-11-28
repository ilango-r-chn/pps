import type { ReactNode } from "react";

/** Visible label + control + hint/error (style guide p.3). */
export function Field({ label, htmlFor, hint, error, children }: {
  label: string; htmlFor: string; hint?: ReactNode; error?: string; children: ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && !error && <span className="hint">{hint}</span>}
      {error && <span className="error" role="alert">{error}</span>}
    </div>
  );
}
