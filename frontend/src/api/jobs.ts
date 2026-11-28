import { useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "./client";

export type Job = Schemas["JobOut"];

const POLL_MS = 3000; // spec §11: the UI polls running jobs every 3 seconds

export const isActive = (j?: Job) => !!j && (j.status === "queued" || j.status === "running");

export function useJob(jobId: string | null | undefined) {
  return useQuery({
    queryKey: ["job", jobId],
    enabled: !!jobId,
    queryFn: () => unwrap(api.GET("/api/v1/jobs/{job_id}", { params: { path: { job_id: jobId! } } })),
    refetchInterval: (q) => (isActive(q.state.data) ? POLL_MS : false),
  });
}

export function useJobs(params: { target_type?: string; target_id?: string } = {}) {
  return useQuery({
    queryKey: ["jobs", params],
    queryFn: () => unwrap(api.GET("/api/v1/jobs", { params: { query: params } })),
    refetchInterval: (q) => (q.state.data?.some(isActive) ? POLL_MS : false),
  });
}
