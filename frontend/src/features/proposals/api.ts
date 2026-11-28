import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "../../api/client";

export type Proposal = Schemas["ProposalOut"];
export type ProposalCreate = Schemas["ProposalCreate"];

export function useProposals(filters: { status?: Proposal["status"]; client?: string } = {}) {
  return useQuery({
    queryKey: ["proposals", filters],
    queryFn: () => unwrap(api.GET("/api/v1/proposals", { params: { query: { ...filters, sort: "deadline" } } })),
  });
}

export function useProposal(id: string, processing = false, enabled = true) {
  return useQuery({
    queryKey: ["proposal", id],
    enabled,
    refetchInterval: processing ? 3000 : false,
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}", { params: { path: { proposal_id: id } } })),
  });
}

export function useCreateProposal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProposalCreate) => unwrap(api.POST("/api/v1/proposals", { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["proposals"] }),
  });
}
