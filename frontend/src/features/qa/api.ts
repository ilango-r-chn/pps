import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, fetchFile, unwrap, type Schemas } from "../../api/client";

export type Question = Schemas["QuestionOut"];
export type Suggestion = Schemas["SuggestionOut"];
export type DuplicateMatch = Schemas["DuplicateMatchOut"];
export type QuestionCreate = Schemas["QuestionCreate"];
export type CommonQuestion = Schemas["CommonQuestionOut"];

const POLL_MS = 3000;

export function useQuestions(proposalId: string) {
  return useQuery({
    queryKey: ["questions", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/questions", { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: (q) => (q.state.data?.some((x) => x.in_queue) ? POLL_MS : false),
  });
}

export function useSuggestions(proposalId: string, polling: boolean) {
  return useQuery({
    queryKey: ["suggestions", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/suggestions", { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: polling ? POLL_MS : false,
  });
}

function useQaMutation<V, R>(proposalId: string, fn: (v: V) => Promise<R>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["questions", proposalId] });
      qc.invalidateQueries({ queryKey: ["suggestions", proposalId] });
      qc.invalidateQueries({ queryKey: ["proposal-jobs", proposalId] });
      qc.invalidateQueries({ queryKey: ["proposal", proposalId] });
    },
  });
}

export function useQaActions(proposalId: string) {
  const path = { proposal_id: proposalId };
  return {
    add: useQaMutation(proposalId, (body: QuestionCreate) => unwrap(api.POST("/api/v1/proposals/{proposal_id}/questions", { params: { path }, body }))),
    update: useQaMutation(proposalId, ({ id, body }: { id: string; body: Schemas["QuestionUpdate"] }) =>
      unwrap(api.PATCH("/api/v1/questions/{question_id}", { params: { path: { question_id: id } }, body }))),
    regenerate: useQaMutation(proposalId, (id: string) => unwrap(api.POST("/api/v1/questions/{question_id}/regenerate", { params: { path: { question_id: id } } }))),
    remove: useQaMutation(proposalId, (id: string) => unwrap(api.DELETE("/api/v1/questions/{question_id}", { params: { path: { question_id: id } } }))),
    sync: useQaMutation(proposalId, () => unwrap(api.POST("/api/v1/proposals/{proposal_id}/questions/sync-common", { params: { path } }))),
    answerAll: useQaMutation(proposalId, () => unwrap(api.POST("/api/v1/proposals/{proposal_id}/questions/answer-all", { params: { path } }))),
    suggest: useQaMutation(proposalId, () => unwrap(api.POST("/api/v1/proposals/{proposal_id}/questions/suggest", { params: { path } }))),
    accept: useQaMutation(proposalId, (id: string) => unwrap(api.POST("/api/v1/suggestions/{suggestion_id}/accept", { params: { path: { suggestion_id: id } } }))),
    reject: useQaMutation(proposalId, (id: string) => unwrap(api.POST("/api/v1/suggestions/{suggestion_id}/reject", { params: { path: { suggestion_id: id } } }))),
  };
}

/** Similar existing questions (≥ QA_DUP_LOW), for the duplicate warning (FR-22, FR-28). */
export async function checkDuplicates(text: string, proposalId: string | null, excludeId?: string): Promise<DuplicateMatch[]> {
  if (text.trim().length < 8) return [];
  const body = { text, exclude_id: excludeId ?? null };
  return proposalId
    ? unwrap(api.POST("/api/v1/proposals/{proposal_id}/questions/check-duplicates", { params: { path: { proposal_id: proposalId } }, body }))
    : unwrap(api.POST("/api/v1/setup/common-questions/check-duplicates", { body }));
}

export const exportQa = (proposalId: string) =>
  fetchFile(`/api/v1/proposals/${proposalId}/questions/export.docx`, { filename: "Q&A.docx" });

/* ------------------------------------------------------------------ common questions (Setup) */

export function useCommonQuestions() {
  return useQuery({ queryKey: ["common-questions"], queryFn: () => unwrap(api.GET("/api/v1/setup/common-questions")) });
}

export function useCommonActions() {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: ["common-questions"] });
  return {
    create: useMutation({ mutationFn: (body: Schemas["CommonQuestionIn"]) => unwrap(api.POST("/api/v1/setup/common-questions", { body })), onSuccess: done }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: Schemas["CommonQuestionUpdate"] }) =>
        unwrap(api.PATCH("/api/v1/setup/common-questions/{question_id}", { params: { path: { question_id: id } }, body })),
      onSuccess: done,
    }),
    reorder: useMutation({ mutationFn: (ids: string[]) => unwrap(api.POST("/api/v1/setup/common-questions/reorder", { body: { ids } })), onSuccess: done }),
  };
}
