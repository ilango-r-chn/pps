import {
  CheckCircle2, Download, FileQuestion, ListChecks, MessagesSquare, Pencil, Plus, RefreshCw, RotateCcw, SearchX, Sparkles,
  Trash2,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { useOutletContext } from "react-router";

import { ROLE_LABEL, useAuth, type Role } from "../../auth/AuthContext";
import {
  Badge, Button, Card, CitationChip, Dialog, DialogActions, Disclosure, EmptyState, Field, FilterBar, Loading, MetricCard,
  Notice, ProgressBar, Segmented, Select, StatusBadge, Textarea, useToast,
} from "../../components";
import { useProposalJobs } from "../documents/api";
import type { Proposal } from "../proposals/api";
import { relativeTime } from "../proposals/format";
import { useOpenViewer } from "../viewer/ViewerContext";
import { exportQa, useQaActions, useQuestions, useSuggestions, type Question, type Suggestion } from "./api";
import { QuestionDialog } from "./QuestionDialog";
import "./qa.css";

type SourceFilter = "all" | Question["source"];
const SOURCE_LABEL: Record<Question["source"], string> = { common: "Common", manual: "Manual", ai_suggested: "AI-suggested" };
const STATUS_LABEL: Record<Question["answer_status"], string> = {
  answered: "Answered", partial: "Partially answered", not_found: "Not found in RFP", pending: "Not answered yet", failed: "Answer failed",
};

/** Q&A (spec §12.2, FR-21 to FR-26): common, manual and AI-suggested questions answered from the RFP with citations. */
export function QaScreen() {
  const p = useOutletContext<Proposal>();
  const q = useQuestions(p.id);
  const jobs = useProposalJobs(p.id);
  const { can, me } = useAuth();
  const act = useQaActions(p.id);
  const toast = useToast();
  const [text, setText] = useState("");
  const [source, setSource] = useState<SourceFilter>("all");
  const [owner, setOwner] = useState<Role | "">("");
  const [status, setStatus] = useState<Question["answer_status"] | "">("");
  const [adding, setAdding] = useState(false);
  const suggestJob = jobs.data?.jobs.filter((j) => j.step === "suggest_questions").sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  const suggesting = !!suggestJob && (suggestJob.status === "queued" || suggestJob.status === "running");
  const sugg = useSuggestions(p.id, suggesting);
  const list = useMemo(() => q.data ?? [], [q.data]);
  const categories = useMemo(() => [...new Set(list.map((x) => x.category))].sort(), [list]);
  const needle = text.trim().toLowerCase();
  const rows = list.filter((x) => (source === "all" || x.source === source) && (!owner || x.owner_role === owner)
    && (!status || x.answer_status === status) && (!needle || `${x.text} ${x.answer_text ?? ""}`.toLowerCase().includes(needle)));
  const groups = [...new Set(rows.map((x) => x.category))].map((c) => ({ category: c, items: rows.filter((x) => x.category === c) }));
  const queued = list.filter((x) => x.in_queue).length;
  const count = (s: Question["answer_status"]) => list.filter((x) => x.answer_status === s).length;
  const onError = (e: Error) => toast(e.message, { tone: "danger" });

  if (q.error) return <Notice tone="danger">{q.error.message}</Notice>;
  if (!q.data) return <Loading>Loading questions…</Loading>;
  return (
    <>
      <div className="metrics">
        <MetricCard icon={<MessagesSquare />} tone="info" value={list.length} label="Questions"
          sub={`${list.filter((x) => x.source === "common").length} common · ${list.length - list.filter((x) => x.source === "common").length} added`}
          onClick={() => setStatus("")} active={status === ""} />
        <MetricCard icon={<CheckCircle2 />} tone="success" value={count("answered") + count("partial")} label="Answered"
          sub={`${count("partial")} partially`} onClick={() => setStatus(status === "answered" ? "" : "answered")} active={status === "answered"} />
        <MetricCard icon={<SearchX />} tone="warning" value={count("not_found")} label="Not found in RFP" sub="Ask the client?"
          onClick={() => setStatus(status === "not_found" ? "" : "not_found")} active={status === "not_found"} />
        <MetricCard icon={<ListChecks />} tone="neutral" value={list.filter((x) => x.reviewed_at).length} label="Reviewed"
          sub={queued ? `${queued} being answered` : "Marked by owners"} />
      </div>

      {(suggesting || (sugg.data ?? []).length > 0) && (
        <SuggestionsCard proposalId={p.id} job={suggestJob} suggestions={sugg.data ?? []} />
      )}

      <Card icon={<FileQuestion />} title="Questions" description="Answered from the RFP with citations; owners edit and review"
        flush actions={<>
          {can("qa.contribute") && <Button size="sm" onClick={() => setAdding(true)}><Plus aria-hidden /> Add question</Button>}
          {can("qa.contribute") && <Button size="sm" disabled={suggesting || act.suggest.isPending}
            onClick={() => act.suggest.mutate(undefined, { onSuccess: () => toast("Preparing suggestions… about a minute."), onError })}>
            <Sparkles aria-hidden /> Suggest with AI</Button>}
          {can("qa.contribute") && <Button size="sm" disabled={act.sync.isPending} title="Add common questions this proposal doesn't have yet"
            onClick={() => act.sync.mutate(undefined, { onSuccess: (r) => toast(r.queued ? `${r.queued} common question${r.queued === 1 ? "" : "s"} added; answering now.` : "Already has every common question."), onError })}>
            <RefreshCw aria-hidden /> Sync common</Button>}
          {can("qa.export") && list.length > 0 && <Button size="sm" onClick={() => exportQa(p.id).catch(onError)}><Download aria-hidden /> Export to Word</Button>}
        </>}>
        <div className="list-toolbar">
          <FilterBar search={text} onSearch={setText} searchLabel="Search questions and answers">
            <Segmented<SourceFilter> label="Source" value={source} onChange={setSource} options={[
              { value: "all", label: "All", count: list.length },
              ...(["common", "manual", "ai_suggested"] as const).map((s) => ({ value: s as SourceFilter, label: SOURCE_LABEL[s], count: list.filter((x) => x.source === s).length })),
            ]} />
            <Select aria-label="Owner role" value={owner} onChange={(e) => setOwner(e.target.value as Role | "")}>
              <option value="">All owners</option>
              {(["bid_team", "delivery", "practice"] as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
            </Select>
            <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as Question["answer_status"] | "")}>
              <option value="">All statuses</option>
              {(Object.keys(STATUS_LABEL) as Question["answer_status"][]).map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
            </Select>
          </FilterBar>
        </div>
        {queued > 0 && <div className="qa-queue"><Notice tone="info"><strong>Answering {queued} question{queued === 1 ? "" : "s"}…</strong> About half a minute each on the laptop model. You can keep working.</Notice></div>}
        {list.length === 0 ? (
          <EmptyState icon={<MessagesSquare />} title="No questions yet">
            Common questions are added and answered when the proposal's documents are processed. Use <strong>Sync common</strong> to add them now.
          </EmptyState>
        ) : rows.length === 0 ? <EmptyState title="No questions match">Clear the search or filters.</EmptyState> : (
          <div className="qa-groups">
            {groups.map((g) => (
              <section key={g.category} className="qa-group">
                <h3>{g.category} <span className="tab-count">{g.items.length}</span></h3>
                {g.items.map((x) => <QuestionItem key={x.id} q={x} proposalId={p.id} />)}
              </section>
            ))}
          </div>
        )}
      </Card>

      {adding && (
        <QuestionDialog title="Add question" description="It's answered from the RFP with citations. Similar existing questions are shown as you type."
          initial={{ text: "", category: categories[0] ?? "General", owner_role: (me?.roles[0] ?? "bid_team") as Role, guidance: "" }}
          categories={categories} proposalId={p.id} pending={act.add.isPending} onClose={() => setAdding(false)}
          onSave={(v) => act.add.mutate({ ...v, guidance: v.guidance || null }, {
            onSuccess: () => { toast("Question added; answering now."); setAdding(false); }, onError,
          })} />
      )}
    </>
  );
}

/* ------------------------------------------------------------------ one question */

function QuestionItem({ q, proposalId }: { q: Question; proposalId: string }) {
  const act = useQaActions(proposalId);
  const toast = useToast();
  const open = useOpenViewer();
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const chips = (cs: Question["citations"]) => cs.length > 0 && (
    <div className="qa-cites">
      {cs.map((c, i) => (
        <CitationChip key={i} citation={{ docLabel: c.document_label, page: c.page, quote: c.quote, verified: c.verified }}
          onOpen={() => open({ documentId: c.document_id, page: c.page, quote: c.quote, label: c.document_label, filename: c.filename })} />
      ))}
    </div>
  );
  return (
    <article className={"qa-item" + (q.in_queue ? " is-busy" : "")}>
      <div className="qa-head">
        <div className="qa-title">
          <strong>{q.text}</strong>
          <span className="badge-group">
            <StatusBadge status={q.in_queue && q.answer_status === "pending" ? "running" : q.answer_status}
              label={q.in_queue ? (q.answer_status === "pending" ? "Answering…" : "Updating…") : STATUS_LABEL[q.answer_status]} />
            <span className="badge badge-outline">{ROLE_LABEL[q.owner_role]}</span>
            {q.source !== "common" && <Badge tone="info">{SOURCE_LABEL[q.source]}</Badge>}
            {q.answer_edited && <Badge tone="info">Edited</Badge>}
            {q.reviewed_at && <StatusBadge status="reviewed" label={`Reviewed by ${q.reviewed_by_name ?? q.reviewed_by}`} />}
          </span>
        </div>
        <span className="qa-actions">
          {q.can_answer && <>
            <Button variant="ghost" size="sm" aria-label="Edit answer" title="Edit answer" onClick={() => setEditing(true)}><Pencil aria-hidden /></Button>
            <Button variant="ghost" size="sm" aria-label="Regenerate answer" title={q.answer_edited ? "Regenerate (your edit is kept; you choose)" : "Regenerate"}
              disabled={q.in_queue} onClick={() => act.regenerate.mutate(q.id, { onSuccess: () => toast("Regenerating the answer…"), onError })}><RotateCcw aria-hidden /></Button>
            {q.answer_status !== "pending" && (
              <Button size="sm" variant={q.reviewed_at ? "ghost" : "secondary"} onClick={() => act.update.mutate({ id: q.id, body: { reviewed: !q.reviewed_at } }, { onError })}>
                <CheckCircle2 aria-hidden /> {q.reviewed_at ? "Unmark" : "Mark reviewed"}</Button>
            )}
          </>}
          {q.can_delete && <Button variant="ghost" size="sm" aria-label="Remove question" title="Remove question" onClick={() => setRemoving(true)}><Trash2 aria-hidden /></Button>}
        </span>
      </div>
      {q.guidance && <p className="qa-guidance">Guidance: {q.guidance}</p>}
      {q.answer_status === "pending" ? (
        <p className="muted">{q.in_queue ? "Being answered from the RFP…" : "Not answered yet."}</p>
      ) : q.answer_status === "not_found" ? (
        <p className="muted qa-notfound">Not found in RFP.{q.answer_edited ? "" : " Consider raising it as a pre-bid query."}</p>
      ) : q.answer_status === "failed" && !q.answer_text ? (
        <p className="text-danger">The answer couldn't be generated{q.answer_error ? `: ${q.answer_error}` : "."} Use Regenerate to try again.</p>
      ) : <AnswerText text={q.answer_text ?? ""} />}
      {chips(q.citations)}
      {q.answer_error && q.answer_status !== "failed" && <p><small className="text-danger">Last regenerate failed: {q.answer_error}</small></p>}
      {q.pending_answer && (
        <div className="qa-pending">
          <Notice tone="info">
            <strong>A new answer is ready.</strong> Your edited answer is kept until you choose.
            <div className="qa-pending-body">
              <StatusBadge status={q.pending_answer.status} label={STATUS_LABEL[q.pending_answer.status]} />
              {q.pending_answer.status === "not_found" ? <p className="muted">Not found in RFP.</p> : <AnswerText text={q.pending_answer.text} />}
              {chips(q.pending_answer.citations)}
            </div>
            {q.can_answer && <div className="row">
              <Button size="sm" variant="primary" onClick={() => act.update.mutate({ id: q.id, body: { use_pending_answer: true } }, { onError })}>Use new answer</Button>
              <Button size="sm" onClick={() => act.update.mutate({ id: q.id, body: { dismiss_pending_answer: true } }, { onError })}>Keep mine</Button>
            </div>}
          </Notice>
        </div>
      )}
      {editing && <AnswerDialog q={q} pending={act.update.isPending} onClose={() => setEditing(false)}
        onSave={(answer_text) => act.update.mutate({ id: q.id, body: { answer_text } }, {
          onSuccess: () => { toast("Answer saved. Regenerating never replaces it without your choice."); setEditing(false); }, onError,
        })} />}
      {removing && (
        <Dialog open onOpenChange={(o) => !o && setRemoving(false)} title="Remove question?" description="It and its answer are removed from this proposal.">
          <p>{q.text}</p>
          <DialogActions>
            <Button onClick={() => setRemoving(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => act.remove.mutate(q.id, { onSuccess: () => setRemoving(false), onError })}>Remove</Button>
          </DialogActions>
        </Dialog>
      )}
    </article>
  );
}

/** Answer text: "- " lines become a list; other lines are paragraphs. */
function AnswerText({ text }: { text: string }) {
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    const isItem = /^[-*•]\s+/.test(line);
    const last = blocks[blocks.length - 1];
    const content = isItem ? line.replace(/^[-*•]\s+/, "") : line;
    if (last && last.list === isItem && isItem) last.lines.push(content);
    else blocks.push({ list: isItem, lines: [content] });
  }
  return (
    <div className="qa-answer">
      {blocks.map((b, i) => (b.list ? <ul key={i}>{b.lines.map((l, j) => <li key={j}>{l}</li>)}</ul> : <p key={i}>{b.lines[0]}</p>))}
    </div>
  );
}

function AnswerDialog({ q, pending, onSave, onClose }: { q: Question; pending: boolean; onSave: (t: string) => void; onClose: () => void }) {
  const [v, setV] = useState(q.answer_text ?? "");
  const submit = (e: FormEvent) => { e.preventDefault(); onSave(v); };
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title="Edit answer"
      description="Your answer is kept on regeneration; a new AI answer then waits for your choice. Start lines with “- ” for a list.">
      <form onSubmit={submit}>
        <p><strong>{q.text}</strong></p>
        <Field label="Answer" htmlFor="qa-answer" hint="Leave empty to mark it “Not found in RFP”.">
          <Textarea id="qa-answer" className="qa-answer-input" value={v} onChange={(e) => setV(e.target.value)} autoFocus />
        </Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={pending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ AI suggestions */

type JobLike = { status: string; progress: number; message?: string | null; error?: string | null; created_at: string; finished_at?: string | null };

function SuggestionsCard({ proposalId, job, suggestions }: { proposalId: string; job?: JobLike; suggestions: Suggestion[] }) {
  const act = useQaActions(proposalId);
  const { can } = useAuth();
  const toast = useToast();
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  const running = !!job && (job.status === "queued" || job.status === "running");
  const latestRun = suggestions[0]?.run_id;
  const open = suggestions.filter((s) => s.status === "suggested");
  const dups = suggestions.filter((s) => s.status === "auto_duplicate" && s.run_id === latestRun);
  return (
    <Card icon={<Sparkles />} title="AI suggestions" description="Questions specific to this RFP; duplicates of existing questions are removed automatically">
      {running && <><p className="muted">{job?.message ?? "Preparing suggestions…"}</p><ProgressBar value={job?.progress ?? 0} label="Suggesting questions" /></>}
      {job?.status === "failed" && <Notice tone="danger">Suggestions failed: {job.error}</Notice>}
      {!running && open.length === 0 && <p className="muted">No open suggestions{job?.finished_at ? ` (last run ${relativeTime(job.finished_at)})` : ""}.</p>}
      {open.length > 0 && (
        <ul className="sugg-list">
          {open.map((s) => (
            <li key={s.id} className="sugg-item">
              <div>
                <strong>{s.text}</strong>
                <span className="badge-group"><Badge>{s.category}</Badge><span className="badge badge-outline">{ROLE_LABEL[s.owner_role]}</span></span>
                {s.reason && <small className="muted">{s.reason}</small>}
              </div>
              {can("qa.contribute") && <span className="row">
                <Button size="sm" variant="primary" onClick={() => act.accept.mutate(s.id, { onSuccess: () => toast("Added; answering now."), onError })}>Accept</Button>
                <Button size="sm" onClick={() => act.reject.mutate(s.id, { onError })}>Reject</Button>
              </span>}
            </li>
          ))}
        </ul>
      )}
      {dups.length > 0 && (
        <Disclosure summary={<small>{dups.length} duplicate{dups.length === 1 ? "" : "s"} removed automatically — why?</small>}>
          <ul className="dup-list">
            {dups.map((s) => (
              <li key={s.id}>“{s.text}” <span className="muted">repeats</span> “{s.duplicate_of_text}”
                {s.similarity !== null && s.similarity !== undefined && <small className="muted"> · {Math.round(s.similarity * 100)}% similar</small>}</li>
            ))}
          </ul>
        </Disclosure>
      )}
    </Card>
  );
}
