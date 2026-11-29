import { Pencil, Plus, Users } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Can, ROLE_LABEL, useAuth, type Role } from "../../auth/AuthContext";
import {
  Badge, Button, Card, Dialog, DialogActions, EmptyState, Field, FilterBar, Input, Loading, Notice, Segmented, Select, Table,
  useToast,
} from "../../components";
import { DEPT_TYPE_LABEL, useAdminUsers, useDepartments, useSaveUser, type AdminUser, type Department, type UserForm } from "./api";

const ROLES: Role[] = ["bid_team", "delivery", "practice"];
const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

/** Setup › Users (spec §12.6): name, email, one department, one role. The user switcher lists active users. */
export function UsersTab() {
  const users = useAdminUsers();
  const depts = useDepartments();
  const { can, userId } = useAuth();
  const save = useSaveUser();
  const toast = useToast();
  const [text, setText] = useState("");
  const [role, setRole] = useState<Role | "all">("all");
  const [editing, setEditing] = useState<AdminUser | "new" | null>(null);
  if (users.error) return <Notice tone="danger">{users.error.message}</Notice>;
  if (!users.data || !depts.data) return <Loading />;
  const deptOf = (id?: string | null) => depts.data.find((d) => d.id === id);
  const q = text.trim().toLowerCase();
  const rows = users.data.filter((u) => (role === "all" || u.role === role)
    && (!q || `${u.name} ${u.email} ${deptOf(u.department_id)?.name ?? ""}`.toLowerCase().includes(q)));
  const editable = can("setup.users");
  return (
    <Card icon={<Users />} title="Users" description="People who use the app: one department and one role each" flush
      actions={<Can permission="setup.users"><Button variant="primary" size="sm" onClick={() => setEditing("new")}><Plus aria-hidden /> Add user</Button></Can>}>
      <div className="list-toolbar">
        <FilterBar search={text} onSearch={setText} searchLabel="Search name, email or department">
          <Segmented<Role | "all"> label="Role" value={role} onChange={setRole} options={[
            { value: "all", label: "All", count: users.data.length },
            ...ROLES.map((r) => ({ value: r, label: ROLE_LABEL[r], count: users.data.filter((u) => u.role === r).length })),
          ]} />
        </FilterBar>
      </div>
      {rows.length === 0 ? <EmptyState title="No users match">Clear the search or role filter.</EmptyState> : (
        <Table head={["User", "Department", "Role", "Status", ...(editable ? [""] : [])]}>
          {rows.map((u) => {
            const d = deptOf(u.department_id);
            return (
              <tr key={u.id}>
                <td>
                  <div className="proposal-cell">
                    <span className="proposal-avatar" aria-hidden>{initials(u.name)}</span>
                    <span><strong>{u.name}</strong><small className="muted">{u.email}</small></span>
                  </div>
                </td>
                <td>{d ? <>{d.name} <small className="muted">· {DEPT_TYPE_LABEL[d.type]}</small></> : <span className="muted">—</span>}</td>
                <td><Badge tone="info">{ROLE_LABEL[u.role]}</Badge></td>
                <td>{u.active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}</td>
                {editable && (
                  <td className="row-actions">
                    <Button variant="ghost" size="sm" aria-label={`Edit ${u.name}`} onClick={() => setEditing(u)}><Pencil aria-hidden /></Button>
                    {u.id !== userId && (
                      <Button variant="link" onClick={() => save.mutate({ id: u.id, body: { active: !u.active } },
                        { onError: (e) => toast(e.message, { tone: "danger" }) })}>{u.active ? "Deactivate" : "Activate"}</Button>
                    )}
                  </td>
                )}
              </tr>
            );
          })}
        </Table>
      )}
      {editing && <UserDialog user={editing === "new" ? null : editing} departments={depts.data} onClose={() => setEditing(null)} />}
    </Card>
  );
}

export function DepartmentSelect({ id, value, onChange, departments, emptyLabel = "No department" }: {
  id: string; value: string; onChange: (v: string) => void; departments: Department[]; emptyLabel?: string;
}) {
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{emptyLabel}</option>
      {(["practice", "delivery"] as const).map((t) => (
        <optgroup key={t} label={DEPT_TYPE_LABEL[t]}>
          {departments.filter((d) => d.type === t && (d.active || d.id === value)).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </optgroup>
      ))}
    </Select>
  );
}

function UserDialog({ user, departments, onClose }: { user: AdminUser | null; departments: Department[]; onClose: () => void }) {
  const save = useSaveUser();
  const toast = useToast();
  const [form, setForm] = useState<UserForm>({
    name: user?.name ?? "", email: user?.email ?? "", department_id: user?.department_id ?? null, role: user?.role ?? "practice",
  });
  const set = <K extends keyof UserForm>(k: K, v: UserForm[K]) => setForm((f) => ({ ...f, [k]: v }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ id: user?.id, body: { ...form, name: form.name.trim(), email: form.email.trim() } }, {
      onSuccess: () => { toast(user ? "User updated." : "User added."); onClose(); },
      onError: (err) => toast(err.message, { tone: "danger" }),
    });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={user ? `Edit ${user.name}` : "Add user"}
      description="Name, email, department and role. The role decides what the person can edit.">
      <form onSubmit={submit} className="item-form">
        <Field label="Name" htmlFor="u-name"><Input id="u-name" value={form.name} onChange={(e) => set("name", e.target.value)} required autoFocus /></Field>
        <Field label="Email" htmlFor="u-email"><Input id="u-email" type="email" value={form.email} onChange={(e) => set("email", e.target.value)} required /></Field>
        <Field label="Department" htmlFor="u-dept">
          <DepartmentSelect id="u-dept" value={form.department_id ?? ""} departments={departments} onChange={(v) => set("department_id", v || null)} />
        </Field>
        <Field label="Role" htmlFor="u-role">
          <Select id="u-role" value={form.role} onChange={(e) => set("role", e.target.value as Role)}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
          </Select>
        </Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
