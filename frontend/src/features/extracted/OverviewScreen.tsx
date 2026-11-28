import { Building2, CalendarDays, Clock, Gauge, Layers, Send, ShieldCheck, Target } from "lucide-react";
import { Link, useOutletContext } from "react-router";

import { Badge, Disclosure, StatusBadge, Tabs, TimeChart, Tooltip, Tracker } from "../../components";
import type { Proposal } from "../proposals/api";
import { formatDate } from "../proposals/format";
import { useOpenViewer } from "../viewer/ViewerContext";
import { pqCounts, usePqMet, useSection, type DocRefs, type ItemLike } from "./api";
import { CitedField, GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt } from "./components";
import { ScoreSummary } from "./EvaluationScreen";
import { KEY_DATE } from "./labels";
import { BAR_ALWAYS, BAR_TYPES, byDate, dayOf, kdClass, monthTicksForDays, todayDay } from "./time";

export const dateText = (it: ItemLike) => (it.date
  ? formatDate(String(it.date).slice(0, 10)) + (String(it.date).length > 10 ? " " + String(it.date).slice(11, 16) : "")
  : "No date stated");

export function daysLeft(it: ItemLike): string | null {
  const d = dayOf(it.date);
  if (d === null) return null;
  const n = d - todayDay();
  return n > 1 ? `in ${n} days` : n === 1 ? "tomorrow" : n === 0 ? "today" : "passed";
}

/**
 * Overview (spec §12.2; reference overview()): the key facts at a glance. A full-width key dates bar on top, then
 * client, score card, submission and POC/demo, bid security, service categories.
 * Evaluation, Timelines and Key Considerations have their own screens.
 */
export function OverviewScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "overview");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  return (
    <SectionProvider proposalId={p.id} section="overview" view={q.data}>
      <RunBanner section="overview" />
      <KeyDatesBar dates={(q.data.data.key_dates ?? []) as ItemLike[]} documents={q.data.documents} />
      <div className="grid-2">
        <GroupCard group="client" icon={<Building2 />} description="Who is buying" title="Client">
          <CitedField label="Client name" path="client.name" group="client" />
          <CitedField label="Issuing authority" path="client.authority" group="client" />
          <CitedField label="Industry" path="client.industry" group="client" />
          <CitedField label="Country" path="client.country" group="client" />
        </GroupCard>
        <GroupCard group="evaluation" icon={<Gauge />} description="Technical score and qualification" title="Score"
          actions={<Link className="btn btn-sm" to={`/proposals/${p.id}/evaluation`}>Estimate score</Link>}>
          <ScoreSummary proposalId={p.id} data={q.data.data} />
          <QualificationSummary proposalId={p.id} />
        </GroupCard>
      </div>

      <div className="grid-2">
        <GroupCard group="submission_mode" icon={<Send />} description="How to bid, and what to show" title="Submission">
          <CitedField label="Mode of submission" path="submission_mode" group="submission_mode" kind="textarea" />
          <CitedField label="POC or demo required" path="poc_demo.required" group="poc_demo" kind="bool" />
          <CitedField label="POC or demo details" path="poc_demo.details" group="poc_demo" kind="textarea" />
        </GroupCard>
        <GroupCard group="bid_security" icon={<ShieldCheck />} description="EMD and performance guarantee" title="Bid security">
          <CitedField label="EMD amount" path="bid_security.emd_amount" group="bid_security" />
          <CitedField label="EMD form" path="bid_security.emd_form" group="bid_security" />
          <CitedField label="EMD exemption" path="bid_security.emd_exemption" group="bid_security" />
          <CitedField label="Performance guarantee" path="bid_security.performance_guarantee" group="bid_security" />
          <CitedField label="Performance guarantee validity" path="bid_security.performance_guarantee_validity" group="bid_security" />
        </GroupCard>
      </div>

      <GroupCard group="service_categories" icon={<Layers />} description="From the category list in Setup" title="Service categories">
        {(q.data.data.service_categories ?? []).length
          ? <span className="badge-group">{(q.data.data.service_categories ?? []).map((c) => <Badge key={c} tone="info">{c}</Badge>)}</span>
          : <p className="muted">Not classified yet.</p>}
        <p><small className="muted">The scope itself is on the <Link to={`/proposals/${p.id}/scope`}>Scope</Link> screen.</small></p>
      </GroupCard>
    </SectionProvider>
  );
}

/** Key dates bar (D18): every date once as a colourful tile, date first; details (edit, wording, citations) below. */
interface BarEntry { key: string; type: string; item: ItemLike | null; rank: number }

/** Tiles for the bar: the bidding-process types in order (clarification and submission always, "–" when not given),
 *  dated "other" events slotted in by date; bid validity and undated other events stay in the details list. */
export function barEntries(dates: ItemLike[]): BarEntry[] {
  const out: BarEntry[] = [];
  BAR_TYPES.forEach((t, i) => {
    const it = dates.find((d) => d.type === t);
    if (it || BAR_ALWAYS.has(t)) out.push({ key: it ? String(it.item_key) : `missing:${t}`, type: t, item: it ?? null, rank: i });
  });
  for (const it of dates.filter((d) => d.type === "other" && dayOf(d.date) !== null)) {
    const day = dayOf(it.date) as number;
    const before = out.filter((e) => e.item && (dayOf(e.item.date) ?? Infinity) <= day).map((e) => e.rank);
    out.push({ key: String(it.item_key), type: "other", item: it, rank: (before.length ? Math.max(...before) : -1) + 0.5 });
  }
  return out.sort((x, y) => x.rank - y.rank);
}

function KeyDatesBar({ dates, documents }: { dates: ItemLike[]; documents: DocRefs }) {
  const open = useOpenViewer();
  const dated = [...dates].filter((d) => dayOf(d.date) !== null).sort(byDate);
  const today = todayDay();
  return (
    <GroupCard group="key_dates" icon={<CalendarDays />} description="Click a date to open its source" title="Key dates" className="key-dates-card">
      <ol className="date-bar">
        {barEntries(dates).map(({ key, type, item: it }) => {
          const name = type === "other" ? String(it?.label ?? "") : fmt(type, KEY_DATE);
          const day = it ? dayOf(it.date) : null;
          const c = it?.citations?.[0];
          const doc = c ? documents[c.document_id] : undefined;
          const left = it && type === "submission_deadline" ? daysLeft(it) : null;
          const tile = (
            <button type="button" className={`date-tile ${kdClass(type)}`} disabled={!c}
              aria-label={`${name}: ${it && day !== null ? dateText(it) : "not stated"}${c ? `. Open source ${doc?.label ?? ""} page ${c.page}` : ""}`}
              onClick={() => c && open({ documentId: c.document_id, page: c.page, quote: c.quote, label: doc?.label, filename: doc?.filename })}>
              <span className="date-tile-label">{name}</span>
              <span className="date-tile-date">{it && day !== null ? formatDate(String(it.date).slice(0, 10)) : "–"}</span>
              <span className="date-tile-foot">
                {it && day !== null && String(it.date).length > 10 && <span className="date-tile-time"><Clock aria-hidden />{String(it.date).slice(11, 16)}</span>}
                {left && <span className="date-tile-left">{left}</span>}
                {day !== null && day < today && <span className="date-tile-passed">passed</span>}
              </span>
            </button>
          );
          return (
            <li key={key}>
              {it ? (
                <Tooltip content={<><strong>{name}</strong><br />{String(it.label ?? "")}<br />“{String(it.raw_text ?? "")}”
                  {c && <><br /><small>Source: {doc?.label} · p. {c.page}{c.verified ? "" : " (verify)"}</small></>}</>}>{tile}</Tooltip>
              ) : tile}
            </li>
          );
        })}
      </ol>
      <Disclosure summary={<small>Details: wording, sources, edit{dated.length ? ", chart" : ""}</small>}>
        <Tabs label="Key dates view" tabs={[
          { value: "list", label: "List", content: <KeyDatesList /> },
          { value: "chart", label: "Chart", content: <KeyDatesChart dated={dated} undated={dates.length - dated.length} /> },
        ]} />
      </Disclosure>
    </GroupCard>
  );
}

function KeyDatesList() {
  return (
    <ItemTable path="key_dates" group="key_dates" noun="key date" sort={byDate}
      rowClass={(it) => (it.type === "submission_deadline" ? "row-strong" : undefined)} columns={[
        { label: "Event", render: (it) => (
          <span className="date-event">
            <span className={`date-dot ${kdClass(it.type)}`} aria-hidden />
            <span><strong>{it.type === "other" ? String(it.label ?? "") : fmt(it.type, KEY_DATE)}</strong>
              {it.type !== "other" && <small className="muted">{String(it.label ?? "")}</small>}</span>
          </span>
        ) },
        { label: "Date", render: (it) => (
          <>{it.date ? <strong>{dateText(it)}</strong> : <span className="muted">–</span>}
            <div><small className="muted">{String(it.raw_text ?? "")}</small></div></>
        ) },
      ]} fields={[
        { name: "type", label: "Event type", type: "select", options: KEY_DATE, required: true },
        { name: "label", label: "Event (as written)", required: true },
        { name: "date", label: "Date (YYYY-MM-DD or YYYY-MM-DDTHH:MM+05:30)" },
        { name: "raw_text", label: "Original wording", required: true },
      ]} />
  );
}

function KeyDatesChart({ dated, undated }: { dated: ItemLike[]; undated: number }) {
  if (!dated.length) return <p className="muted">No key date has a calendar date yet. See the list.</p>;
  const days = dated.map((d) => dayOf(d.date) as number);
  const today = todayDay();
  const lo = Math.min(...days, today), hi = Math.max(...days, today);
  const pad = Math.max(7, Math.round((hi - lo) * 0.04));
  const min = lo - pad, max = hi + pad;
  return (
    <>
      <TimeChart label="Key dates on a calendar" min={min} max={max} ticks={monthTicksForDays(min, max)} today={today}
        groups={[{ key: "dates", rows: dated.map((d) => ({
          key: String(d.item_key), tone: "date" as const, className: kdClass(d.type),
          label: d.type === "other" ? String(d.label ?? "") : fmt(d.type, KEY_DATE), sub: dateText(d),
          start: dayOf(d.date) as number,
          tip: <><strong>{d.type === "other" ? String(d.label ?? "") : fmt(d.type, KEY_DATE)}</strong><br />{dateText(d)}<br />{String(d.raw_text ?? "")}</>,
        })) }]} />
      {undated > 0 && <p><small className="muted">{undated} date{undated === 1 ? " is" : "s are"} relative or not stated (e.g. “45 days from LoI”) and only in the list.</small></p>}
    </>
  );
}

/** Pre-qualification on the score card: criteria marked met on the Eligibility screen (by hand). */
function QualificationSummary({ proposalId }: { proposalId: string }) {
  const el = useSection(proposalId, "eligibility");
  const pq = usePqMet(proposalId);
  const criteria = (el.data?.data.criteria ?? []) as ItemLike[];
  const met = pq.data?.met ?? {};
  const n = pqCounts(criteria, met);
  return (
    <div className="score-qual">
      <div className="row between"><strong className="score-qual-title"><Target aria-hidden /> Qualification criteria</strong>
        <Link to={`/proposals/${proposalId}/eligibility`}><small>Mark criteria met</small></Link></div>
      {!el.data?.run.extracted_at ? <p><small className="muted">Appears after eligibility extraction.</small></p> : (
        <>
          <div className="score-qual-counts">
            <span><strong>{n.mandatoryMet}</strong> of {n.mandatory} mandatory met</span>
            <span><strong>{n.met}</strong> of {n.total} met</span>
            {n.mandatory > 0 && <StatusBadge status={n.mandatoryMet === n.mandatory ? "ok" : "attention"}
              label={n.mandatoryMet === n.mandatory ? "All mandatory met" : `${n.mandatory - n.mandatoryMet} not yet met`} />}
          </div>
          <Tracker label={`${n.met} of ${n.total} criteria met`} items={criteria.map((c) => {
            const on = !!met[String(c.item_key)];
            return { key: String(c.item_key), state: on ? "on" : c.mandatory !== false ? "todo" : "off",
              title: `${on ? "Met" : "Not met"}${c.mandatory === false ? " (optional)" : ""}: ${String(c.criterion).slice(0, 90)}` };
          })} />
        </>
      )}
    </div>
  );
}
