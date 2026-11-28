/** Determinate or indeterminate progress (P-Progress). Brand blue = progress (style guide p.1). */
export function ProgressBar({ value, label }: { value?: number | null; label: string }) {
  if (value === undefined || value === null) {
    return <div className="bar bar-indeterminate" role="progressbar" aria-label={label}><span /></div>;
  }
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className="bar" role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <span style={{ width: `${v}%` }} />
    </div>
  );
}

/** Relevance score bar for case-study matches (0–1). */
export function ScoreBar({ score, label = "Relevance" }: { score: number; label?: string }) {
  const pct = Math.round(score * 100);
  return (
    <div>
      <div className="metric-num">{pct}% <small className="muted">{label.toLowerCase()}</small></div>
      <ProgressBar value={pct} label={`${label} ${pct}%`} />
    </div>
  );
}
