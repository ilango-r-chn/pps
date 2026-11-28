import type { ReactNode } from "react";

import { Button } from "./Button";
import { ProgressBar } from "./ProgressBar";
import { StatusBadge } from "./StatusBadge";

export interface StepLike {
  id: string;
  label: string;
  status: string;
  progress: number;
  message?: string | null;
  error?: string | null;
}

/** Step status + progress for long-running work (style guide p.3), with failure reason and retry. */
export function JobSteps({ steps, onRetry, empty }: { steps: StepLike[]; onRetry?: (s: StepLike) => void; empty?: ReactNode }) {
  if (!steps.length) return <>{empty}</>;
  return (
    <ul className="job-steps">
      {steps.map((s) => (
        <li key={s.id}>
          <span><strong>{s.label}</strong> {s.message && s.status !== "failed" && <small className="muted">· {s.message}</small>}</span>
          <span className="row">
            <StatusBadge status={s.status} />
            {s.status === "failed" && onRetry && <Button size="sm" onClick={() => onRetry(s)}>Retry</Button>}
          </span>
          {(s.status === "running" || s.status === "queued") && <ProgressBar value={s.status === "queued" ? 0 : s.progress} label={`${s.label} progress`} />}
          {s.status === "failed" && s.error && <span className="error">{s.error}</span>}
        </li>
      ))}
    </ul>
  );
}
