import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "../../api/client";

export type SearchRequest = Schemas["SearchRequest"];
export type SearchResponse = Schemas["SearchResponse"];
export type Passage = Schemas["PassageOut"];
export type AnswerOut = Schemas["AnswerOut"];
export type CitationOut = Schemas["CitationOut"];
export type KeyConsideration = Schemas["KeyConsiderationOut"];
export type KcCreate = Schemas["KeyConsiderationCreate"];
export type KcUpdate = Schemas["KeyConsiderationUpdate"];
export type KcCategory = KeyConsideration["category"];

export const KC_CATEGORY_LABEL: Record<KcCategory, string> = {
  commercial: "Commercial", delivery: "Delivery", technical: "Technical", compliance: "Compliance",
  timeline: "Timeline", staffing: "Staffing", risk: "Risk", other: "Other",
};
export const KC_CATEGORIES = Object.keys(KC_CATEGORY_LABEL) as KcCategory[];

/** Search and Ask are user-triggered (a mutation), so typing never fires requests. */
export function useSearch() {
  return useMutation({
    mutationFn: (body: SearchRequest) => unwrap(api.POST("/api/v1/search", { body })),
  });
}

export function useKeyConsiderations(proposalId: string) {
  return useQuery({
    queryKey: ["key-considerations", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/key-considerations",
      { params: { path: { proposal_id: proposalId } } })),
    enabled: !!proposalId,
  });
}

export function useCreateKc() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ proposalId, body }: { proposalId: string; body: KcCreate }) =>
      unwrap(api.POST("/api/v1/proposals/{proposal_id}/key-considerations",
        { params: { path: { proposal_id: proposalId } }, body })),
    onSuccess: (kc) => qc.invalidateQueries({ queryKey: ["key-considerations", kc.proposal_id] }),
  });
}

export function useUpdateKc() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: KcUpdate }) =>
      unwrap(api.PATCH("/api/v1/key-considerations/{kc_id}", { params: { path: { kc_id: id } }, body })),
    onSuccess: (kc) => qc.invalidateQueries({ queryKey: ["key-considerations", kc.proposal_id] }),
  });
}

export function useDeleteKc(proposalId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(api.DELETE("/api/v1/key-considerations/{kc_id}", { params: { path: { kc_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["key-considerations", proposalId] }),
  });
}

export async function suggestCategory(text: string): Promise<KcCategory> {
  try {
    const r = await unwrap(api.POST("/api/v1/key-considerations/suggest-category", { body: { text } }));
    return r.category;
  } catch {
    return "other";
  }
}
