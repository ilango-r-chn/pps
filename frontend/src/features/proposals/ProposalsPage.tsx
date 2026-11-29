import { AlertTriangle, CheckCircle2, ChevronRight, FolderKanban, FolderOpen, Loader, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";

import { Can, useAuth } from "../../auth/AuthContext";
import {
  Badge, Button, Card, EmptyState, FilterBar, Loading, MetricCard, Notice, PageHeader, Segmented, Select, StatusBadge,
  Table, type Tone,
} from "../../components";
import { useProposals, type Proposal } from "./api";
import { daysLeft, formatDate, relativeTime } from "./format";
import { NewProposalDialog } from "./NewProposalDialog";

type StatusFilter = Proposal["status"] | "all";
const STATUSES: Proposal["status"][] = ["draft", "processing", "ready", "attention"];
const LABEL: Record<string, string> = { draft: "Draft", processing: "Processing", ready: "Ready", attention: "Attention" };

/** Days until the submission deadline (negative = passed), or null when not set. */
function dueIn(iso?: string | null): number | null {
  if (!iso) return null;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  return Math.round((new Date(iso + "T00:00:00").getTime() - today.getTime()) / 86_400_000);
}
/** Urgency colour of a deadline: passed = neutral, ≤ 7 days = danger, ≤ 21 = warning, later = info. */
const urgency = (n: number | null): Tone => (n === null || n < 0 ? "neutral" : n <= 7 ? "danger" : n <= 21 ? "warning" : "info");

const initials = (name: string) => name.split(/[\s–-]+/).filter((w) => /^[A-Za-z]/.test(w)).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "P";

/** Proposals list (spec §12.1; D19): metric tiles that filter, status segments, rich rows. */
export function ProposalsPage() {
  const [text, setText] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [department, setDepartment] = useState("");
  const [open, setOpen] = useState(false);
  const { can } = useAuth();
  const navigate = useNavigate();
  const all = useProposals();
  const list = useMemo(() => all.data ?? [], [all.data]);
  const rows = useMemo(() => {
    const q = text.trim().toLowerCase();
    return list.filter((p) =>
      (status === "all" || p.status === status) &&
      (!department || p.departments.some((d) => d.department_id === department)) &&
      (!q || `${p.name} ${p.client_name ?? ""}`.toLowerCase().includes(q)));
  }, [list, text, status, department]);
  // Departments assigned on some proposal, so the filter never offers an empty choice.
  const departments = useMemo(() => {
    const seen = new Map<string, { id: string; name: string; type: string }>();
    list.forEach((p) => p.departments.forEach((d) => seen.set(d.department_id, { id: d.department_id, name: d.name, type: d.type })));
    return [...seen.values()].sort((a, b) => b.type.localeCompare(a.type) || a.name.localeCompare(b.name));
  }, [list]);
  const count = (s: Proposal["status"]) => list.filter((p) => p.status === s).length;
  const upcoming = list.map((p) => dueIn(p.submission_date)).filter((n): n is number => n !== null && n >= 0).sort((a, b) => a - b);
  const toggle = (s: StatusFilter) => setStatus((cur) => (cur === s ? "all" : s));

  return (
    <>
      <PageHeader
        title="Proposals"
        description="Manage incoming RFPs and review evidence-backed bid intelligence."
        actions={<Can permission="proposal.manage">
          <Button variant="primary" onClick={() => setOpen(true)}><Plus aria-hidden /> New proposal</Button>
        </Can>}
      />
      <div className="metrics">
        <MetricCard icon={<FolderKanban />} tone="info" value={all.data ? list.length : "–"} label="Active proposals"
          sub={upcoming.length ? `Next deadline in ${upcoming[0]} day${upcoming[0] === 1 ? "" : "s"}` : "Not archived"}
          onClick={() => setStatus("all")} active={status === "all"} />
        <MetricCard icon={<CheckCircle2 />} tone="success" value={count("ready")} label="Ready" sub="Extraction complete"
          onClick={() => toggle("ready")} active={status === "ready"} />
        <MetricCard icon={<Loader />} tone="neutral" value={count("processing")} label="Processing" sub="Background jobs running"
          onClick={() => toggle("processing")} active={status === "processing"} />
        <MetricCard icon={<AlertTriangle />} tone="warning" value={count("attention")} label="Needs attention" sub="Review required"
          onClick={() => toggle("attention")} active={status === "attention"} />
      </div>
      <Card icon={<FolderOpen />} title="All proposals" description="Click a row to open its workspace" flush>
        <div className="list-toolbar">
          <FilterBar search={text} onSearch={setText} searchLabel="Search proposals or clients">
            <Segmented<StatusFilter> label="Status" value={status} onChange={setStatus} options={[
              { value: "all", label: "All", count: list.length },
              ...STATUSES.map((s) => ({ value: s as StatusFilter, label: LABEL[s], count: count(s) })),
            ]} />
            <Select aria-label="Department" value={department} onChange={(e) => setDepartment(e.target.value)}>
              <option value="">All departments</option>
              {departments.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.type === "practice" ? "Practice" : "Delivery"})</option>)}
            </Select>
          </FilterBar>
        </div>
        {all.error && <Notice tone="danger">Couldn't load proposals: {all.error.message}</Notice>}
        {all.isLoading ? <Loading>Loading proposals…</Loading> : rows.length === 0 ? (
          <EmptyState icon={<FolderKanban />} title={list.length ? "No proposals match these filters" : "No proposals yet"}
            action={!list.length && can("proposal.manage") ? <Button variant="primary" onClick={() => setOpen(true)}>Create the first proposal</Button> : undefined}>
            {list.length ? "Clear the search, status or department filter." :
              can("proposal.manage") ? "Create a proposal, then upload the RFP documents." : "A Bid Team member creates proposals; they appear here."}
          </EmptyState>
        ) : (
          <Table head={["Proposal", "Submission deadline", "Status", "Departments", "Updated", ""]}>
            {rows.map((p) => {
              const n = dueIn(p.submission_date);
              const depts = p.departments;
              return (
                <tr key={p.id} className="row-link" onClick={(e) => { if (!(e.target as HTMLElement).closest("a")) navigate(`/proposals/${p.id}`); }}>
                  <td>
                    <div className="proposal-cell">
                      <span className="proposal-avatar" aria-hidden>{initials(p.name)}</span>
                      <span>
                        <Link to={`/proposals/${p.id}`} className="proposal-name">{p.name}</Link>
                        <small className="muted">{p.client_name ?? "Client not set"}</small>
                      </span>
                    </div>
                  </td>
                  <td>
                    {p.submission_date ? <>
                      <span className="deadline-date">{formatDate(p.submission_date)}</span>
                      <Badge tone={urgency(n)}>{daysLeft(p.submission_date)}</Badge>
                    </> : <span className="muted">Not set</span>}
                  </td>
                  <td><StatusBadge status={p.status} /></td>
                  <td>
                    {depts.length ? (
                      <span className="badge-group">
                        {depts.slice(0, 3).map((d) => <span key={d.department_id} className="badge badge-outline"
                          title={d.users.map((u) => u.name).join(", ") || undefined}>{d.name}</span>)}
                        {depts.length > 3 && <span className="badge" title={depts.slice(3).map((d) => d.name).join(", ")}>+{depts.length - 3}</span>}
                      </span>
                    ) : <span className="muted">Not assigned</span>}
                  </td>
                  <td className="muted">{relativeTime(p.updated_at)}</td>
                  <td className="row-chevron"><ChevronRight aria-hidden /></td>
                </tr>
              );
            })}
          </Table>
        )}
      </Card>
      <NewProposalDialog open={open} onOpenChange={setOpen} />
    </>
  );
}
