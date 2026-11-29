import { Briefcase, Globe2, Pencil, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";

import { Can, useAuth } from "../../auth/AuthContext";
import { Badge, Button, Card, Dialog, DialogActions, EmptyState, Field, Input, Loading, Notice, Table, useToast } from "../../components";
import { DEPT_TYPE_LABEL, useAdminUsers, useDeleteDepartment, useDepartments, useSaveDepartment, type Department, type DepartmentType } from "./api";

const ICON: Record<DepartmentType, ReactNode> = { practice: <Briefcase />, delivery: <Globe2 /> };
const DESC: Record<DepartmentType, string> = {
  practice: "Service lines that shape the solution",
  delivery: "Regions that deliver the work",
};

/** Setup › Departments (spec §12.6): practice and delivery departments, maintained by hand (Bid Team). */
export function DepartmentsTab() {
  const q = useDepartments();
  const users = useAdminUsers();
  const [editing, setEditing] = useState<{ type: DepartmentType; dept?: Department } | null>(null);
  if (q.error) return <Notice tone="danger">{q.error.message}</Notice>;
  if (!q.data) return <Loading />;
  const people = (id: string) => (users.data ?? []).filter((u) => u.department_id === id && u.active).length;
  return (
    <div className="grid-2 setup-grid">
      {(["practice", "delivery"] as DepartmentType[]).map((type) => (
        <DeptCard key={type} type={type} depts={q.data.filter((d) => d.type === type)} people={people}
          onAdd={() => setEditing({ type })} onEdit={(dept) => setEditing({ type, dept })} />
      ))}
      {editing && <DeptDialog type={editing.type} dept={editing.dept} onClose={() => setEditing(null)} />}
    </div>
  );
}

function DeptCard({ type, depts, people, onAdd, onEdit }: {
  type: DepartmentType; depts: Department[]; people: (id: string) => number; onAdd: () => void; onEdit: (d: Department) => void;
}) {
  const { can } = useAuth();
  const save = useSaveDepartment();
  const del = useDeleteDepartment();
  const toast = useToast();
  const editable = can("setup.departments");
  const onError = (e: Error) => toast(e.message, { tone: "danger" });
  return (
    <Card icon={ICON[type]} title={`${DEPT_TYPE_LABEL[type]} departments`} description={DESC[type]} flush
      actions={<Can permission="setup.departments"><Button size="sm" onClick={onAdd}><Plus aria-hidden /> Add</Button></Can>}>
      {depts.length === 0 ? <EmptyState title={`No ${type} departments`}>Add the first one.</EmptyState> : (
        <Table head={["Department", "People", "Status", ...(editable ? [""] : [])]}>
          {depts.map((d) => {
            const n = people(d.id);
            return (
              <tr key={d.id}>
                <td><strong>{d.name}</strong></td>
                <td className="num">{n}</td>
                <td>{d.active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}</td>
                {editable && (
                  <td className="row-actions">
                    <Button variant="ghost" size="sm" aria-label={`Rename ${d.name}`} onClick={() => onEdit(d)}><Pencil aria-hidden /></Button>
                    <Button variant="link" onClick={() => save.mutate({ id: d.id, active: !d.active }, { onError })}>
                      {d.active ? "Deactivate" : "Activate"}</Button>
                    {n === 0 && <Button variant="ghost" size="sm" aria-label={`Delete ${d.name}`}
                      onClick={() => del.mutate(d.id, { onSuccess: () => toast(`${d.name} deleted.`), onError })}><Trash2 aria-hidden /></Button>}
                  </td>
                )}
              </tr>
            );
          })}
        </Table>
      )}
    </Card>
  );
}

function DeptDialog({ type, dept, onClose }: { type: DepartmentType; dept?: Department; onClose: () => void }) {
  const save = useSaveDepartment();
  const toast = useToast();
  const [name, setName] = useState(dept?.name ?? "");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ id: dept?.id, name: name.trim(), type }, {
      onSuccess: () => { toast(dept ? "Department renamed." : "Department added."); onClose(); },
      onError: (err) => toast(err.message, { tone: "danger" }),
    });
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={dept ? "Rename department" : `Add ${type} department`}
      description={dept ? "The new name shows everywhere the department is used." : `A ${type} department people and proposals can belong to.`}>
      <form onSubmit={submit}>
        <Field label="Name" htmlFor="dept-name"><Input id="dept-name" value={name} onChange={(e) => setName(e.target.value)} required autoFocus /></Field>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!name.trim() || save.isPending}>Save</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
