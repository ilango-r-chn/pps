import { FolderKanban, FolderOpen, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";

import { Can, useAuth } from "../../auth/AuthContext";
import { Button, Card, EmptyState, FilterBar, Loading, MetricCard, Notice, PageHeader, Select, StatusBadge, Table } from "../../components";
import { useProposals, type Proposal } from "./api";
import { daysLeft, formatDate, relativeTime } from "./format";
import { NewProposalDialog } from "./NewProposalDialog";

const STATUSES: Proposal["status"][] = ["draft", "processing", "ready", "attention"];

export function ProposalsPage() {
  const [text, setText] = useState("");
  const [status, setStatus] = useState<Proposal["status"] | "">("");
  const [category, setCategory] = useState("");
  const [open, setOpen] = useState(false);
  const { can } = useAuth();
  const all = useProposals();
  const rows = useMemo(() => {
    const q = text.trim().toLowerCase();
    return (all.data ?? []).filter((p) =>
      (!status || p.status === status) &&
      (!category || p.service_categories.includes(category)) &&
      (!q || `${p.name} ${p.client_name ?? ""}`.toLowerCase().includes(q)));
  }, [all.data, text, status, category]);
  // Categories present on proposals (from their Overview), so the filter never offers an empty choice.
  const categories = useMemo(() => [...new Set((all.data ?? []).flatMap((p) => p.service_categories))].sort(), [all.data]);
  const count = (s: Proposal["status"]) => (all.data ?? []).filter((p) => p.status === s).length;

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
        <MetricCard value={all.data?.length ?? "–"} label="Active proposals" sub="Not archived" />
        <MetricCard value={count("ready")} label="Ready" sub="Extraction complete" />
        <MetricCard value={count("processing")} label="Processing" sub="Background jobs" />
        <MetricCard value={count("attention")} label="Needs attention" sub="Review required" />
      </div>
      <Card icon={<FolderOpen />} title="All proposals">
        <FilterBar search={text} onSearch={setText} searchLabel="Search proposals or clients">
          <Select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as Proposal["status"] | "")}>
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{s[0].toUpperCase() + s.slice(1)}</option>)}
          </Select>
          <Select aria-label="Service category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All service categories</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
        </FilterBar>
        {all.error && <Notice tone="danger">Couldn't load proposals: {all.error.message}</Notice>}
        {all.isLoading ? <Loading>Loading proposals…</Loading> : rows.length === 0 ? (
          <EmptyState icon={<FolderKanban />} title={all.data?.length ? "No proposals match these filters" : "No proposals yet"}
            action={!all.data?.length && can("proposal.manage") ? <Button variant="primary" onClick={() => setOpen(true)}>Create the first proposal</Button> : undefined}>
            {all.data?.length ? "Clear the search, status or category filter." :
              can("proposal.manage") ? "Create a proposal, then upload the RFP documents." : "A Bid Team member creates proposals; they appear here."}
          </EmptyState>
        ) : (
          <Table head={["Proposal / Client", "Submission deadline", "Status", "Service categories", "Updated"]}>
            {rows.map((p) => (
              <tr key={p.id}>
                <td><Link to={`/proposals/${p.id}`}><strong>{p.name}</strong></Link><small className="muted">{p.client_name ?? "Client not set"}</small></td>
                <td>{formatDate(p.submission_date)}<br /><small className="muted">{daysLeft(p.submission_date) ?? "Not set"}</small></td>
                <td><StatusBadge status={p.status} /></td>
                <td>{p.service_categories.length ? p.service_categories.join(" · ") : <span className="muted">—</span>}</td>
                <td>{relativeTime(p.updated_at)}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      <NewProposalDialog open={open} onOpenChange={setOpen} />
    </>
  );
}
