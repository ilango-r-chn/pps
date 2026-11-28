import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";

import { api, unwrap } from "../api/client";
import { useJobs } from "../api/jobs";
import { useAuth } from "../auth/AuthContext";
import { Button, Card, EmptyState, JobSteps, Notice, PageHeader } from "../components";

export function DevToolsPage() {
  const qc = useQueryClient();
  const { me } = useAuth();
  const jobs = useJobs();
  const run = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/dev/dummy-job")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
  return (
    <>
      <PageHeader title="Developer tools" description="Check that background jobs report progress end to end."
        actions={<Button variant="primary" onClick={() => run.mutate()} disabled={run.isPending}><Play aria-hidden /> Run dummy job</Button>} />
      {run.error && <Notice tone="danger">{run.error.message}</Notice>}
      <Card title="Signed in as">
        <p><strong>{me?.name}</strong> <span className="muted">({me?.id})</span></p>
        <p className="muted">Permissions: {me?.permissions.join(", ")}</p>
      </Card>
      <Card title="Recent jobs">
        {jobs.data?.length === 0 && <EmptyState title="No jobs yet">Run the dummy job to see progress update every 3 seconds.</EmptyState>}
        <JobSteps steps={(jobs.data ?? []).map((j) => ({
          id: j.id, label: `${j.type} · ${j.id.slice(0, 8)}`, status: j.status, progress: j.progress,
          message: j.status === "done" ? `finished ${j.finished_at ? new Date(j.finished_at).toLocaleTimeString() : ""}` : j.message,
          error: j.error,
        }))} />
      </Card>
    </>
  );
}
