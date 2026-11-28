import { ROLE_LABEL, useAuth } from "./AuthContext";

/** Dev identity switcher (spec §2.1). Sends X-User-Id on every request. */
export function UserSwitcher() {
  const { users, userId, switchUser } = useAuth();
  return (
    <>
      <label htmlFor="user-switcher" className="muted">Switch user</label>
      <select id="user-switcher" className="select" value={userId ?? ""} onChange={(e) => switchUser(e.target.value)}>
        {users.map((u) => (
          <option key={u.id} value={u.id}>
            {u.name} · {u.roles.map((r) => ROLE_LABEL[r]).join(" + ")}
          </option>
        ))}
      </select>
    </>
  );
}
