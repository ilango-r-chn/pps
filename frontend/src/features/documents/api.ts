import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, getStoredUserId, unwrap, type Schemas } from "../../api/client";

export type RfpDocument = Schemas["DocumentOut"];
export type DocKind = RfpDocument["kind"];
export type UploadResult = Schemas["UploadResultOut"];
export type DocStep = Schemas["ReprocessRequest"]["start_step"];
export type Job = Schemas["JobOut"];

export const KIND_LABEL: Record<DocKind, string> = {
  main: "Main RFP", annexure: "Annexure", pricing: "Pricing format", contract: "Contract",
  addendum: "Addendum / Corrigendum", other: "Other",
};
export const STEP_LABEL: Record<string, string> = {
  convert: "Convert to PDF", parse: "Read pages and structure", chunk: "Split into passages",
  index: "Make searchable", classify: "Classify kind",
};
export const STEP_ORDER = ["convert", "parse", "chunk", "index", "classify"];

/** Proposal-level extraction steps (spec §5.1), one per section, in run order. */
export const EXTRACT_STEPS: [string, string, string][] = [
  ["extract_overview", "overview", "Extract Overview"], ["extract_requirements", "requirements", "Extract Scope"],
  ["extract_eligibility", "eligibility", "Extract Eligibility"], ["extract_pricing", "pricing", "Extract Pricing"],
  ["extract_penalties", "penalties", "Extract Penalties"], ["extract_slas", "slas", "Extract SLAs"],
];

/** Other proposal-level steps (spec §5.1): answering, suggestions (phase 7) and matching (phase 9). */
export const PROPOSAL_STEPS: [string, string][] = [
  ["answer_questions", "Answer Q&A questions"], ["suggest_questions", "Suggest questions (AI)"], ["match_case_studies", "Match case studies"],
];

const POLL_MS = 3000;
const active = (jobs?: Job[]) => !!jobs?.some((j) => j.status === "queued" || j.status === "running");

export function useProposalJobs(proposalId: string) {
  return useQuery({
    queryKey: ["proposal-jobs", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/jobs", { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: (q) => (active(q.state.data?.jobs) ? POLL_MS : false),
  });
}

export function useDocuments(proposalId: string, processing: boolean) {
  return useQuery({
    queryKey: ["documents", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/documents", { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: processing ? POLL_MS : false,
  });
}

function useInvalidate(proposalId: string) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["documents", proposalId] });
    qc.invalidateQueries({ queryKey: ["proposal-jobs", proposalId] });
    qc.invalidateQueries({ queryKey: ["proposal", proposalId] });
    qc.invalidateQueries({ queryKey: ["proposals"] });
  };
}

export function useUpload(proposalId: string) {
  const invalidate = useInvalidate(proposalId);
  return useMutation({
    mutationFn: async (files: File[]): Promise<UploadResult> => {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f, f.name));
      // Multipart: plain fetch (openapi-fetch would JSON-encode the body).
      const res = await fetch(`/api/v1/proposals/${proposalId}/documents`, {
        method: "POST", body: fd, headers: { "X-User-Id": getStoredUserId() ?? "" },
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new ApiError(res.status, body?.error?.code ?? "error", body?.error?.message ?? "Upload failed. Please try again.");
      return body as UploadResult;
    },
    onSuccess: invalidate,
  });
}

export function useSetKind(proposalId: string) {
  const invalidate = useInvalidate(proposalId);
  return useMutation({
    mutationFn: ({ id, kind }: { id: string; kind: DocKind }) =>
      unwrap(api.PATCH("/api/v1/documents/{document_id}", { params: { path: { document_id: id } }, body: { kind } })),
    onSuccess: invalidate,
  });
}

export function useDeleteDocument(proposalId: string) {
  const invalidate = useInvalidate(proposalId);
  return useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE("/api/v1/documents/{document_id}", { params: { path: { document_id: id } } })),
    onSuccess: invalidate,
  });
}

export function useReprocess(proposalId: string) {
  const invalidate = useInvalidate(proposalId);
  return useMutation({
    mutationFn: (body: { start_step: DocStep; document_ids?: string[] }) =>
      unwrap(api.POST("/api/v1/proposals/{proposal_id}/reprocess", { params: { path: { proposal_id: proposalId } }, body })),
    onSuccess: invalidate,
  });
}

/** Latest job per step for one document, in pipeline order. */
export function stepsFor(jobs: Job[] | undefined, documentId: string): Job[] {
  return STEP_ORDER.map((s) => jobs?.find((j) => j.target_id === documentId && j.step === s)).filter((j): j is Job => !!j);
}

/** One-line processing summary for a document row. */
export function summarize(steps: Job[]): { status: string; label: string; progress: number | null } {
  const failed = steps.find((s) => s.status === "failed");
  if (failed) return { status: "failed", label: `${STEP_LABEL[failed.step ?? ""] ?? failed.step} failed`, progress: null };
  const running = steps.find((s) => s.status === "running");
  if (running) return { status: "running", label: running.message ?? STEP_LABEL[running.step ?? ""] ?? "Running", progress: running.progress };
  if (steps.some((s) => s.status === "queued")) return { status: "queued", label: "Waiting to start", progress: 0 };
  if (steps.length && steps.every((s) => s.status === "done" || s.status === "skipped")) {
    const skipped = steps.find((s) => s.status === "skipped");
    return skipped ? { status: "skipped", label: skipped.message ?? "Partly skipped", progress: null } : { status: "done", label: "Searchable", progress: null };
  }
  return { status: "pending", label: "Not processed", progress: null };
}
