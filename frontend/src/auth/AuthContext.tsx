import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { api, getStoredUserId, storeUserId, unwrap, type Schemas } from "../api/client";

export type Me = Schemas["MeOut"];
export type User = Schemas["UserOut"];
export type Permission = Me["permissions"][number];
export type Role = User["roles"][number];

export const ROLE_LABEL: Record<Role, string> = {
  bid_team: "Bid Team",
  delivery: "Delivery",
  practice: "Practice",
};

interface AuthState {
  users: User[];
  me: Me | undefined;
  userId: string | null;
  switchUser: (id: string) => void;
  can: (p: Permission) => boolean;
  canAnswerFor: (ownerRole: Role) => boolean;
  loading: boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const usersQ = useQuery({ queryKey: ["users"], queryFn: () => unwrap(api.GET("/api/v1/users")) });
  const [chosen, setChosen] = useState<string | null>(getStoredUserId());

  const users = useMemo(() => usersQ.data ?? [], [usersQ.data]);
  const userId = chosen && users.some((u) => u.id === chosen) ? chosen : (users[0]?.id ?? null);
  if (userId && userId !== getStoredUserId()) storeUserId(userId);

  const meQ = useQuery({
    queryKey: ["me", userId],
    enabled: !!userId,
    queryFn: () => unwrap(api.GET("/api/v1/me")),
  });

  const switchUser = useCallback(
    (id: string) => {
      storeUserId(id);
      setChosen(id);
      qc.invalidateQueries(); // every view re-reads with the new identity
    },
    [qc],
  );

  const me = meQ.data;
  const value = useMemo<AuthState>(
    () => ({
      users,
      me,
      userId,
      switchUser,
      can: (p) => !!me?.permissions.includes(p),
      canAnswerFor: (r) => !!me?.qa_answer_owner_roles.includes(r),
      loading: usersQ.isLoading || meQ.isLoading,
    }),
    [users, me, userId, switchUser, usersQ.isLoading, meQ.isLoading],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}

/** Render children only when the current user has the permission (UI hides what users can't do). */
export function Can({ permission, children }: { permission: Permission; children: ReactNode }) {
  return useAuth().can(permission) ? <>{children}</> : null;
}
