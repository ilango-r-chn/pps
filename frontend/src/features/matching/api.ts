import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "../../api/client";

export type Matches = Schemas["MatchesOut"];
export type Match = Schemas["MatchOut"];
export type Requirement = Schemas["RequirementOut"];

const busy = (d?: Matches) => d?.run?.status === "queued" || d?.run?.status === "running";

export function useMatches(proposalId: string) {
  return useQuery({
    queryKey: ["matches", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/matches", { params: { path: { proposal_id: proposalId } } })),
    refetchInterval: (q) => (busy(q.state.data) ? 3000 : false),
  });
}

export function useMatchActions(proposalId: string) {
  const qc = useQueryClient();
  const set = (data: Matches) => {
    qc.setQueryData(["matches", proposalId], data);
    qc.invalidateQueries({ queryKey: ["proposal-jobs", proposalId] });
  };
  return {
    run: useMutation({
      mutationFn: () => unwrap(api.POST("/api/v1/proposals/{proposal_id}/matches/run", { params: { path: { proposal_id: proposalId } } })),
      onSuccess: set,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: Schemas["MatchUpdate"] }) =>
        unwrap(api.PATCH("/api/v1/matches/{match_id}", { params: { path: { match_id: id } }, body })),
      onSuccess: set,
    }),
  };
}
