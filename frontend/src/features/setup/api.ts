import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "../../api/client";

export type Department = Schemas["DepartmentOut"];
export type DepartmentType = Department["type"];
export type AdminUser = Schemas["UserAdminOut"];
export type ProposalDepartment = Schemas["ProposalDepartmentOut"];

export const DEPT_TYPE_LABEL: Record<DepartmentType, string> = { practice: "Practice", delivery: "Delivery" };

/* ------------------------------------------------------------------ departments */

export function useDepartments() {
  return useQuery({ queryKey: ["departments"], queryFn: () => unwrap(api.GET("/api/v1/setup/departments")) });
}

function useInvalidate(...keys: string[][]) {
  const qc = useQueryClient();
  return () => keys.forEach((k) => qc.invalidateQueries({ queryKey: k }));
}

export function useSaveDepartment() {
  const done = useInvalidate(["departments"], ["proposals"], ["proposal"]);
  return useMutation({
    mutationFn: (v: { id?: string; name?: string; type?: DepartmentType; active?: boolean }) =>
      v.id
        ? unwrap(api.PATCH("/api/v1/setup/departments/{department_id}", { params: { path: { department_id: v.id } }, body: { name: v.name, active: v.active } }))
        : unwrap(api.POST("/api/v1/setup/departments", { body: { name: v.name ?? "", type: v.type ?? "practice" } })),
    onSuccess: done,
  });
}

export function useDeleteDepartment() {
  const done = useInvalidate(["departments"]);
  return useMutation({
    mutationFn: (id: string) => unwrap(api.DELETE("/api/v1/setup/departments/{department_id}", { params: { path: { department_id: id } } })),
    onSuccess: done,
  });
}

/* ------------------------------------------------------------------ users */

export function useAdminUsers() {
  return useQuery({ queryKey: ["admin-users"], queryFn: () => unwrap(api.GET("/api/v1/setup/users")) });
}

export interface UserForm { name: string; email: string; department_id: string | null; role: AdminUser["role"]; active?: boolean }

export function useSaveUser() {
  // The user switcher (["users"]) lists active users, so it refreshes too.
  const done = useInvalidate(["admin-users"], ["users"], ["proposals"], ["proposal"]);
  return useMutation({
    mutationFn: (v: { id?: string; body: Partial<UserForm> }) =>
      v.id
        ? unwrap(api.PATCH("/api/v1/setup/users/{user_id}", { params: { path: { user_id: v.id } }, body: v.body }))
        : unwrap(api.POST("/api/v1/setup/users", { body: v.body as UserForm })),
    onSuccess: done,
  });
}

/* ------------------------------------------------------------------ proposal departments (informational) */

export function useProposalDepartments(proposalId: string) {
  return useQuery({
    queryKey: ["proposal-departments", proposalId],
    queryFn: () => unwrap(api.GET("/api/v1/proposals/{proposal_id}/departments", { params: { path: { proposal_id: proposalId } } })),
  });
}

export function useSaveProposalDepartments(proposalId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (departments: { department_id: string; user_ids: string[] }[]) =>
      unwrap(api.PUT("/api/v1/proposals/{proposal_id}/departments", { params: { path: { proposal_id: proposalId } }, body: { departments } })),
    onSuccess: (data) => {
      qc.setQueryData(["proposal-departments", proposalId], data);
      qc.invalidateQueries({ queryKey: ["proposals"] });
    },
  });
}
