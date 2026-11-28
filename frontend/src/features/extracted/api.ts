import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, fetchFile, unwrap, type Schemas } from "../../api/client";

/** Extracted sections (spec §3.3, §11). `requirements` is the Scope screen. */
export interface SectionViews {
  overview: Schemas["SectionView_Overview_"];
  requirements: Schemas["SectionView_Requirements_"];
  eligibility: Schemas["SectionView_Eligibility_"];
  pricing: Schemas["SectionView_Pricing_"];
  penalties: Schemas["SectionView_Penalties_"];
  slas: Schemas["SectionView_ServiceLevels_"];
}
export type SectionName = keyof SectionViews;
export type AnyView = SectionViews[SectionName];
export type Citation = Schemas["Citation"];
export type Review = Schemas["ReviewOut"];
export type RunState = Schemas["RunStateOut"];
export type DocRefs = AnyView["documents"];

/** A Cited<T> value as served (all Cited schemas share this shape). */
export interface CitedValue<T = unknown> {
  value?: T | null;
  citations?: Citation[];
  confidence?: "high" | "medium" | "low";
  superseded?: CitedValue<T>[];
  conflicts?: CitedValue<T>[];
}

/** List items share these fields (ItemBase). */
export interface ItemLike {
  item_key?: string;
  citations?: Citation[];
  confidence?: "high" | "medium" | "low";
  alternatives?: Record<string, unknown>[];
  [k: string]: unknown;
}

const POLL_MS = 3000;
const busy = (r?: RunState) => r?.status === "queued" || r?.status === "running";
// openapi-fetch needs literal paths; all six sections share one route shape, so the path is built and cast once.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const anyApi = api as any;
const base = (s: SectionName) => `/api/v1/proposals/{proposal_id}/${s}`;

export function useSection<S extends SectionName>(proposalId: string, section: S) {
  return useQuery({
    queryKey: ["section", proposalId, section],
    queryFn: () => unwrap<SectionViews[S]>(anyApi.GET(base(section), { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: (q) => (busy(q.state.data?.run) ? POLL_MS : false),
  });
}

function useSectionMutation<V>(proposalId: string, section: SectionName, fn: (v: V) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["section", proposalId, section] });
      if (section === "overview") qc.invalidateQueries({ queryKey: ["proposal", proposalId] });
    },
  });
}

export function useSectionActions(proposalId: string, section: SectionName) {
  const path = { proposal_id: proposalId };
  return {
    setField: useSectionMutation(proposalId, section, ({ field, value }: { field: string; value: unknown }) =>
      unwrap(anyApi.PUT(`${base(section)}/fields/{path}`, { params: { path: { ...path, path: field } }, body: { value } }))),
    saveItem: useSectionMutation(proposalId, section,
      ({ listPath, itemKey, item }: { listPath: string; itemKey?: string; item: Record<string, unknown> }) =>
        itemKey
          ? unwrap(anyApi.PUT(`${base(section)}/items/{item_key}`, { params: { path: { ...path, item_key: itemKey } }, body: { path: listPath, item } }))
          : unwrap(anyApi.POST(`${base(section)}/items`, { params: { path }, body: { path: listPath, item } }))),
    deleteItem: useSectionMutation(proposalId, section, ({ listPath, itemKey }: { listPath: string; itemKey: string }) =>
      unwrap(anyApi.DELETE(`${base(section)}/items/{item_key}`, { params: { path: { ...path, item_key: itemKey }, query: { path: listPath } } }))),
    revert: useSectionMutation(proposalId, section, (key: string) =>
      unwrap(anyApi.POST(`${base(section)}/revert`, { params: { path }, body: { key } }))),
  };
}

export function useRunExtraction(proposalId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sections?: SectionName[]) =>
      unwrap(api.POST("/api/v1/proposals/{proposal_id}/extract", { params: { path: { proposal_id: proposalId } }, body: { sections: sections ?? null } })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["section", proposalId] });
      qc.invalidateQueries({ queryKey: ["proposal-jobs", proposalId] });
      qc.invalidateQueries({ queryKey: ["proposal", proposalId] });
    },
  });
}

/** The team's estimated marks per technical evaluation criterion (Evaluation screen). */
export function useScoreEstimates(proposalId: string) {
  return useQuery({
    queryKey: ["score-estimates", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/score-estimates", { params: { path: { proposal_id: proposalId } } })),
  });
}

export function useSaveScoreEstimates(proposalId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (estimates: Record<string, number | null>) =>
      unwrap(api.PUT("/api/v1/proposals/{proposal_id}/score-estimates", { params: { path: { proposal_id: proposalId } }, body: { estimates } })),
    onSuccess: (data) => qc.setQueryData(["score-estimates", proposalId], data),
  });
}

/** Eligibility criteria the team marks as met, by hand (no automatic matching yet). */
export function usePqMet(proposalId: string) {
  return useQuery({
    queryKey: ["pq-met", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/pq-met", { params: { path: { proposal_id: proposalId } } })),
  });
}

/** Save one tick at a time (only what changed); the tick shows at once and refreshes after the last save. */
export function useSavePqMet(proposalId: string) {
  const qc = useQueryClient();
  const key = ["pq-met", proposalId];
  return useMutation({
    mutationKey: key,
    mutationFn: (changes: Record<string, boolean>) =>
      unwrap(api.PATCH("/api/v1/proposals/{proposal_id}/pq-met", { params: { path: { proposal_id: proposalId } }, body: { met: changes } })),
    onMutate: async (changes) => {
      await qc.cancelQueries({ queryKey: key });
      qc.setQueryData<{ met: Record<string, boolean> }>(key, (old) => ({ met: { ...(old?.met ?? {}), ...changes } }));
    },
    onSettled: () => {
      if (qc.isMutating({ mutationKey: key }) === 1) qc.invalidateQueries({ queryKey: key });
    },
  });
}

/** "x of y" counts of met criteria: mandatory and all. */
export function pqCounts(criteria: ItemLike[], met: Record<string, boolean>) {
  const isMet = (c: ItemLike) => !!met[String(c.item_key)];
  const mandatory = criteria.filter((c) => c.mandatory !== false);
  return { mandatoryMet: mandatory.filter(isMet).length, mandatory: mandatory.length,
           met: criteria.filter(isMet).length, total: criteria.length };
}

export const exportPricing = (proposalId: string) =>
  fetchFile(`/api/v1/proposals/${proposalId}/pricing/export.xlsx`, { filename: "Pricing.xlsx" });

export const SECTION_LABEL: Record<SectionName, string> = {
  overview: "Overview", requirements: "Scope", eligibility: "Eligibility", pricing: "Pricing", penalties: "Penalties", slas: "SLAs",
};
