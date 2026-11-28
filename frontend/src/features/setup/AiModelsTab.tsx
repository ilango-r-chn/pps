import { Cpu, Database, RefreshCw } from "lucide-react";
import { useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "../../api/client";
import { Badge, Card, Loading, Notice, ProgressBar, StatusBadge, Table } from "../../components";

type Purpose = Schemas["PurposeModelOut"];
type Space = Schemas["EmbeddingSpaceOut"];

const fmt = (n?: number | null) => (n == null ? "—" : n.toLocaleString());

function Runs({ p }: { p: Purpose }) {
  return p.external
    ? <Badge tone="warning">External API · data leaves network</Badge>
    : <Badge tone="success">Local / self-hosted</Badge>;
}

function Limits({ p }: { p: Purpose }) {
  if (p.dim) return <small className="muted">{p.dim}-d · space {p.space}</small>;
  if (p.context_window) {
    return <small className="muted">context {fmt(p.context_window)} · input budget {fmt(p.input_budget)} · {p.max_concurrency} at a time</small>;
  }
  return <small className="muted">—</small>;
}

function SpaceRow({ s }: { s: Space }) {
  return (
    <tr>
      <td><strong>{s.name} v{s.version}</strong><small className="muted">{s.model}</small></td>
      <td>{s.dim}</td>
      <td><StatusBadge status={s.status === "building" ? "running" : s.status === "active" ? "active" : "archived"}
        label={s.status === "building" ? "Building" : s.status === "active" ? "Active" : "Retired"} />
        {s.status === "building" && <ProgressBar value={s.progress} label={`Re-index ${s.name}`} />}
      </td>
      <td><small className="muted">{s.chunks_index}<br />{s.questions_index}</small></td>
    </tr>
  );
}

/** Setup → AI models (FR-31): read-only for all roles. Reflects config/models.yaml on every load. */
export function AiModelsTab() {
  const q = useQuery({
    queryKey: ["ai-models"],
    queryFn: () => unwrap(api.GET("/api/v1/setup/ai-models")),
    refetchInterval: (query) => (query.state.data?.spaces.some((s) => s.status === "building") || (query.state.data?.outbox.pending ?? 0) > 0 ? 3000 : 15000),
  });
  if (q.isLoading) return <Card><Loading>Loading model configuration…</Loading></Card>;
  if (q.error || !q.data) return <Notice tone="danger">Couldn't load the AI model configuration: {q.error?.message}</Notice>;
  const d = q.data;
  const building = d.spaces.find((s) => s.status === "building");
  return (
    <>
      <Card icon={<Cpu />} title="AI model configuration" actions={<>
        <Badge tone="info">{d.active_profile} profile</Badge><Badge>Read-only</Badge>
      </>}>
        <p className="muted">Each AI task uses a purpose mapped to a model in <code>config/models.yaml</code>. Changing a model is a configuration change only.</p>
        {d.data_leaves_network
          ? <Notice><strong>Some purposes use external AI APIs.</strong> Document content for those purposes is sent to the provider.</Notice>
          : <Notice tone="success">All purposes run locally or on self-hosted servers. No document content leaves your network.</Notice>}
        {d.problems.map((p) => <Notice key={p} tone="danger">{p}</Notice>)}
        {Object.keys(d.overrides).length > 0 && (
          <p className="muted">Overrides: {Object.entries(d.overrides).map(([k, v]) => `${k} → ${v}`).join(", ")}</p>
        )}
        <Table head={["Purpose", "Model", "Provider", "Runs", "Limits"]}>
          {d.purposes.map((p) => (
            <tr key={p.purpose}>
              <td><strong>{p.purpose}</strong><small className="muted">{p.description}</small></td>
              <td>{p.error ? <span className="text-danger">{p.error}</span> : <><strong>{p.model_id}</strong><small className="muted">{p.model_key}{p.overridden ? " · override" : ""}</small></>}</td>
              <td>{p.provider}<br /><small className="muted">{p.provider_kind}</small></td>
              <td><Runs p={p} /></td>
              <td><Limits p={p} /></td>
            </tr>
          ))}
        </Table>
      </Card>
      <div className="grid-2">
        <Card icon={<Database />} title="Embedding spaces">
          {building
            ? <Notice tone="info">Re-indexing for <strong>{building.name}</strong> ({building.progress}%). Search keeps using the active space until this finishes.</Notice>
            : d.configured_space && d.spaces.some((s) => s.status === "active" && s.name !== d.configured_space)
              ? <Notice>The embedding model changed to space <strong>{d.configured_space}</strong>; re-indexing starts within a minute.</Notice>
              : null}
          {d.reindex_job?.status === "failed" && <Notice tone="danger">Last re-index failed: {d.reindex_job.error}</Notice>}
          <Table head={["Space", "Dim", "Status", "Indexes"]}>{d.spaces.map((s) => <SpaceRow key={s.id} s={s} />)}</Table>
        </Card>
        <Card icon={<RefreshCw />} title="Search index sync">
          <p className="muted">Changes reach the search index through the outbox; the embed worker drains it every few seconds.</p>
          <Table label="Search index sync status">
            <tr><td>Waiting to be indexed</td><td><strong>{fmt(d.outbox.pending)}</strong></td></tr>
            <tr><td>Retrying after errors</td><td>{d.outbox.failing ? <StatusBadge status="failed" label={`${d.outbox.failing}`} /> : <StatusBadge status="done" label="0" />}</td></tr>
          </Table>
          {d.outbox.last_error && <Notice tone="danger"><strong>Last error</strong> ({d.outbox.last_error_at ? new Date(d.outbox.last_error_at).toLocaleString() : ""}): {d.outbox.last_error}</Notice>}
        </Card>
      </div>
    </>
  );
}
