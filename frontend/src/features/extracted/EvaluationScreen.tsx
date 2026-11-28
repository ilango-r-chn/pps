import { Gauge, ListChecks, Scale } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import { Button, Input, Meter, StatusBadge, useToast } from "../../components";
import type { Proposal } from "../proposals/api";
import { useSaveScoreEstimates, useScoreEstimates, useSection, type CitedValue, type ItemLike, type SectionViews } from "./api";
import { CitedField, Cites, GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt } from "./components";

type OverviewData = SectionViews["overview"]["data"];
type Evaluation = NonNullable<OverviewData["evaluation"]>;
const evalOf = (data: OverviewData): Partial<Evaluation> => data.evaluation ?? {};

/** Totals for the score card: total marks, cut-off, the team's estimate (code computes, never the model). */
export function scoreFigures(data: OverviewData, estimates: Record<string, number | null | undefined>) {
  const ev = evalOf(data);
  const criteria = (ev.criteria ?? []) as ItemLike[];
  const stated = (ev.total_marks as CitedValue<number> | undefined)?.value ?? null;
  const sum = criteria.reduce((s, c) => s + (typeof c.max_marks === "number" ? c.max_marks : 0), 0);
  const total = stated ?? (sum > 0 ? sum : null);
  const cutoff = (ev.min_technical_score as CitedValue<number> | undefined)?.value ?? null;
  const entered = criteria.filter((c) => typeof estimates[String(c.item_key)] === "number");
  const estimate = entered.length ? entered.reduce((s, c) => s + (estimates[String(c.item_key)] as number), 0) : null;
  const techWeight = (ev.technical_weight as CitedValue<number> | undefined)?.value ?? null;
  return { criteria, total, totalStated: stated !== null, cutoff, estimate, entered: entered.length, techWeight };
}

/** Total score, cut-off and estimated score, as three figures (Overview and Evaluation). */
export function ScoreSummary({ proposalId, data, draft }: {
  proposalId: string; data: OverviewData; draft?: Record<string, number | null>;
}) {
  const saved = useScoreEstimates(proposalId);
  const f = scoreFigures(data, draft ?? saved.data?.estimates ?? {});
  const ev = evalOf(data);
  // Compare with the cut-off only once every criterion has an estimate; a partial total is always "below".
  const pass = f.estimate !== null && f.cutoff !== null && f.entered === f.criteria.length ? f.estimate >= f.cutoff : null;
  return (
    <>
      <div className="score-tiles">
        <div className="score-tile">
          <small>Total score</small>
          <div className="metric-num">{f.total === null ? "—" : fmt(f.total)}</div>
          <small className="muted">{f.total === null ? "Not found in RFP" : f.totalStated ? "As stated in the RFP" : "Sum of criterion marks"}</small>
          {f.totalStated && <div><Cites citations={(ev.total_marks as CitedValue)?.citations} /></div>}
        </div>
        <div className="score-tile">
          <small>Cut-off score</small>
          <div className="metric-num">{f.cutoff === null ? "—" : fmt(f.cutoff)}</div>
          <small className="muted">{f.cutoff === null ? "Not found in RFP" : "Minimum to qualify"}</small>
          {f.cutoff !== null && <div><Cites citations={(ev.min_technical_score as CitedValue)?.citations} /></div>}
        </div>
        <div className="score-tile">
          <small>Estimated score</small>
          <div className="metric-num">{f.estimate === null ? "—" : fmt(f.estimate)}</div>
          <small className="muted">{f.estimate === null ? "Not estimated yet"
            : `${f.entered} of ${f.criteria.length} criteria estimated`}</small>
          {pass !== null && <div><StatusBadge status={pass ? "ok" : "attention"}
            label={pass ? `Above cut-off by ${fmt(f.estimate! - f.cutoff!)}` : `Below cut-off by ${fmt(f.cutoff! - f.estimate!)}`} /></div>}
        </div>
      </div>
      {f.total !== null && (
        <Meter label="Estimated score against the total, with the cut-off" value={f.estimate ?? 0} max={f.total}
          tone={pass === null ? "accent" : pass ? "ok" : "warn"}
          marker={f.cutoff !== null ? { value: f.cutoff, label: `Cut-off ${fmt(f.cutoff)}` } : undefined} />
      )}
      {f.estimate !== null && f.total && f.techWeight !== null && (
        <p><small className="muted">At {fmt(f.techWeight)}% technical weightage, the estimate contributes
          {" "}<strong>{fmt((f.estimate / f.total) * f.techWeight)}</strong> of 100 combined points.</small></p>
      )}
    </>
  );
}

/** Evaluation (spec §12.2): method and weightage, score card, technical criteria with the team's estimates. */
export function EvaluationScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "overview");
  const saved = useScoreEstimates(p.id);
  const save = useSaveScoreEstimates(p.id);
  const { can } = useAuth();
  const toast = useToast();
  const editable = can("overview.edit_commercial");
  const [draft, setDraft] = useState<Record<string, string>>({});
  const savedMap = useMemo(() => saved.data?.estimates ?? {}, [saved.data]);
  useEffect(() => {
    setDraft(Object.fromEntries(Object.entries(savedMap).map(([k, v]) => [k, v === null || v === undefined ? "" : String(v)])));
  }, [savedMap]);
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  const d = q.data.data;
  const criteria = (d.evaluation?.criteria ?? []) as ItemLike[];
  const parsed: Record<string, number | null> = Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, v.trim() === "" ? null : Number(v)]));
  const invalid = criteria.filter((c) => {
    const v = parsed[String(c.item_key)];
    return v !== null && v !== undefined && (Number.isNaN(v) || v < 0 || (typeof c.max_marks === "number" && v > c.max_marks));
  });
  const dirty = criteria.some((c) => (parsed[String(c.item_key)] ?? null) !== (savedMap[String(c.item_key)] ?? null));
  const onSave = () => save.mutate(parsed, {
    onSuccess: () => toast("Estimated score saved."), onError: (e) => toast(e.message, { tone: "danger" }),
  });
  const fillMax = () => setDraft(Object.fromEntries(criteria.map((c) => [String(c.item_key), typeof c.max_marks === "number" ? String(c.max_marks) : ""])));

  return (
    <SectionProvider proposalId={p.id} section="overview" view={q.data} label="Evaluation">
      <RunBanner section="overview" />
      <div className="grid-2">
        <GroupCard group="evaluation" icon={<Scale />} description="How bids are scored" title="Evaluation method">
          <CitedField label="Method" path="evaluation.method" group="evaluation" />
          <CitedField label="Technical weightage (%)" path="evaluation.technical_weight" group="evaluation" kind="number" />
          <CitedField label="Commercial weightage (%)" path="evaluation.commercial_weight" group="evaluation" kind="number" />
          <CitedField label="Total technical marks" path="evaluation.total_marks" group="evaluation" kind="number" />
          <CitedField label="Cut-off (minimum technical score)" path="evaluation.min_technical_score" group="evaluation" kind="number" />
        </GroupCard>
        <GroupCard group="evaluation" icon={<Gauge />} description="Total, cut-off and your estimate" title="Technical score">
          <ScoreSummary proposalId={p.id} data={d} draft={parsed} />
          {dirty && <p><small className="muted">Showing unsaved estimates.</small></p>}
        </GroupCard>
      </div>

      <GroupCard group="evaluation" icon={<ListChecks />} description="Enter the marks you expect to score" title="Technical evaluation criteria" actions={editable && criteria.length > 0 && <>
        <Button size="sm" onClick={fillMax}>Fill with maximum marks</Button>
        <Button size="sm" variant="primary" disabled={!dirty || invalid.length > 0 || save.isPending} onClick={onSave}>Save estimates</Button>
      </>}>
        <p><small className="muted">Enter the marks you expect to score on each criterion. If a criterion's marks are
          already counted in its sub-criteria, estimate only one of them (or delete the duplicate row), so the total isn't
          counted twice.</small></p>
        <ItemTable path="evaluation.criteria" group="evaluation" noun="criterion" columns={[
          { label: "Criterion", render: (it) => <><strong>{String(it.name)}</strong><small className="muted">{String(it.description ?? "")}</small></> },
          { label: "Max marks", render: (it) => fmt(it.max_marks), className: "num" },
          { label: "Estimated marks", className: "num", inSummary: false, render: (it) => {
            const k = String(it.item_key);
            const bad = invalid.includes(it);
            return editable ? (
              <Input aria-label={`Estimated marks for ${String(it.name)}`} type="number" step="any" min={0}
                max={typeof it.max_marks === "number" ? it.max_marks : undefined} className="estimate-input"
                aria-invalid={bad || undefined} value={draft[k] ?? ""}
                onChange={(e) => setDraft((s) => ({ ...s, [k]: e.target.value }))} />
            ) : fmt(savedMap[k]);
          } },
        ]} fields={[
          { name: "name", label: "Criterion", required: true }, { name: "max_marks", label: "Maximum marks", type: "number" },
          { name: "description", label: "How it is scored", type: "textarea" },
        ]} />
        {invalid.length > 0 && <p><small className="text-danger">Each estimate must be between 0 and the criterion's maximum marks.</small></p>}
      </GroupCard>
    </SectionProvider>
  );
}
