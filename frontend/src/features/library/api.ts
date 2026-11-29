import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, fetchFile, getStoredUserId, unwrap, type Schemas } from "../../api/client";

export type Batch = Schemas["BatchOut"];
export type BatchDetail = Schemas["BatchDetailOut"];
export type BatchFile = Schemas["BatchFileOut"];
export type CaseStudyItem = Schemas["CaseStudyItem"];
export type CaseStudy = Schemas["CaseStudyOut"];
export type CardUpdate = Schemas["CardUpdate"];

const POLL_MS = 3000;
const busy = (b?: Batch) => !!b && (b.status === "uploaded" || b.status === "unpacking" || b.status === "processing");

export interface LibraryFilters { q?: string; department?: string; industry?: string; technology?: string; country?: string; year?: number; status?: string }

export function useCaseStudies(filters: LibraryFilters) {
  const query = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== "" && v !== undefined));
  return useQuery({
    queryKey: ["case-studies", query],
    queryFn: () => unwrap(api.GET("/api/v1/case-studies", { params: { query } })),
  });
}

export function useCaseStudy(id: string) {
  return useQuery({
    queryKey: ["case-study", id],
    queryFn: () => unwrap(api.GET("/api/v1/case-studies/{case_study_id}", { params: { path: { case_study_id: id } } })),
  });
}

export function useCaseStudyPages(id: string) {
  return useQuery({
    queryKey: ["case-study-pages", id],
    queryFn: () => unwrap(api.GET("/api/v1/case-studies/{case_study_id}/pages", { params: { path: { case_study_id: id } } })),
  });
}

export function useBatches() {
  return useQuery({
    queryKey: ["cs-batches"],
    queryFn: () => unwrap(api.GET("/api/v1/case-studies/batches")),
    refetchInterval: (q) => (q.state.data?.some(busy) ? POLL_MS : false),
  });
}

export function useBatch(id: string) {
  return useQuery({
    queryKey: ["cs-batch", id],
    queryFn: () => unwrap(api.GET("/api/v1/case-studies/batches/{batch_id}", { params: { path: { batch_id: id } } })),
    refetchInterval: (q) => (busy(q.state.data) || q.state.data?.files.some((f) => f.status === "queued" || f.status === "processing") ? POLL_MS : false),
  });
}

function useLibraryMutation<V, R>(fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      for (const k of ["case-studies", "case-study", "cs-batches", "cs-batch"]) qc.invalidateQueries({ queryKey: [k] });
    },
  });
}

export function useLibraryActions() {
  return {
    upload: useLibraryMutation(async (file: File): Promise<Batch> => {
      const fd = new FormData();
      fd.append("file", file, file.name);
      // Multipart: plain fetch (openapi-fetch would JSON-encode the body).
      const res = await fetch("/api/v1/case-studies/batches", { method: "POST", body: fd, headers: { "X-User-Id": getStoredUserId() ?? "" } });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new ApiError(res.status, body?.error?.code ?? "error", body?.error?.message ?? "Upload failed. Please try again.");
      return body as Batch;
    }),
    retry: useLibraryMutation((fileId: string) => unwrap(api.POST("/api/v1/case-studies/files/{file_id}/retry", { params: { path: { file_id: fileId } } }))),
    resolve: useLibraryMutation(({ fileId, action }: { fileId: string; action: "replace" | "keep_both" }) =>
      unwrap(api.POST("/api/v1/case-studies/files/{file_id}/resolve-version", { params: { path: { file_id: fileId } }, body: { action } }))),
    editCard: useLibraryMutation(({ id, body }: { id: string; body: CardUpdate }) =>
      unwrap(api.PATCH("/api/v1/case-studies/{case_study_id}/card", { params: { path: { case_study_id: id } }, body }))),
    archive: useLibraryMutation((id: string) => unwrap(api.POST("/api/v1/case-studies/{case_study_id}/archive", { params: { path: { case_study_id: id } } }))),
    activate: useLibraryMutation((id: string) => unwrap(api.POST("/api/v1/case-studies/{case_study_id}/activate", { params: { path: { case_study_id: id } } }))),
  };
}

export const downloadOriginal = (cs: { id: string; filename: string }) =>
  fetchFile(`/api/v1/case-studies/${cs.id}/original`, { filename: cs.filename });
