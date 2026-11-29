import { Briefcase, Globe2, Network, UserRound, UsersRound } from "lucide-react";
import { useState, type ReactNode } from "react";

import { useAuth } from "../../auth/AuthContext";
import { Button, Card, Checkbox, Dialog, DialogActions, EmptyState, Loading, Notice, useToast } from "../../components";
import {
  DEPT_TYPE_LABEL, useAdminUsers, useDepartments, useProposalDepartments, useSaveProposalDepartments, type DepartmentType,
} from "../setup/api";

const TYPE_ICON: Record<DepartmentType, ReactNode> = { practice: <Briefcase aria-hidden />, delivery: <Globe2 aria-hidden /> };

/** Departments and team on the Overview (spec §12.2): which departments work on this bid, and who. Informational;
 *  the Bid Team assigns them. */
export function ProposalDepartmentsCard({ proposalId }: { proposalId: string }) {
  const q = useProposalDepartments(proposalId);
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const items = q.data ?? [];
  return (
    <Card icon={<Network />} title="Departments and team" description="Who works on this bid (for information)"
      actions={can("proposal.manage") && <Button size="sm" onClick={() => setOpen(true)}><UsersRound aria-hidden /> Assign</Button>}>
      {q.error && <Notice tone="danger">{q.error.message}</Notice>}
      {q.isLoading && <Loading />}
      {q.data && items.length === 0 && (
        <EmptyState icon={<Network />} title="No departments assigned">
          {can("proposal.manage") ? "Use Assign to add the practice and delivery departments working on this bid, and their people."
            : "The Bid Team assigns departments and people."}
        </EmptyState>
      )}
      {items.length > 0 && (
        <div className="dept-grid">
          {(["practice", "delivery"] as DepartmentType[]).map((t) => {
            const group = items.filter((d) => d.type === t);
            if (!group.length) return null;
            return (
              <div key={t} className="dept-col">
                <span className="dept-col-title">{TYPE_ICON[t]} {DEPT_TYPE_LABEL[t]}</span>
                {group.map((d) => (
                  <div key={d.department_id} className="dept-item">
                    <strong>{d.name}</strong>
                    {d.users.length ? (
                      <span className="person-chips">
                        {d.users.map((u) => <span key={u.id} className="person-chip"><UserRound aria-hidden />{u.name}</span>)}
                      </span>
                    ) : <small className="muted">No people chosen</small>}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}
      {open && <AssignDialog proposalId={proposalId} current={items.map((d) => ({ department_id: d.department_id, user_ids: d.users.map((u) => u.id) }))}
        onClose={() => setOpen(false)} />}
    </Card>
  );
}

function AssignDialog({ proposalId, current, onClose }: {
  proposalId: string; current: { department_id: string; user_ids: string[] }[]; onClose: () => void;
}) {
  const depts = useDepartments();
  const users = useAdminUsers();
  const save = useSaveProposalDepartments(proposalId);
  const toast = useToast();
  const [chosen, setChosen] = useState<Record<string, string[]>>(() => Object.fromEntries(current.map((c) => [c.department_id, c.user_ids])));
  const toggleDept = (id: string, on: boolean) => setChosen((s) => {
    const next = { ...s };
    if (on) next[id] = next[id] ?? []; else delete next[id];
    return next;
  });
  const togglePerson = (dept: string, uid: string, on: boolean) => setChosen((s) => ({
    ...s, [dept]: on ? [...(s[dept] ?? []), uid] : (s[dept] ?? []).filter((x) => x !== uid),
  }));
  const submit = () => {
    const order = (depts.data ?? []).map((d) => d.id);
    const body = Object.entries(chosen).sort(([a], [b]) => order.indexOf(a) - order.indexOf(b))
      .map(([department_id, user_ids]) => ({ department_id, user_ids }));
    save.mutate(body, { onSuccess: () => { toast("Departments and team saved."); onClose(); }, onError: (e) => toast(e.message, { tone: "danger" }) });
  };
  return (
    <Dialog wide open onOpenChange={(o) => !o && onClose()} title="Assign departments and team"
      description="Tick the departments working on this bid, then the people from each. For information only.">
      {!depts.data || !users.data ? <Loading /> : (
        <div className="assign-grid">
          {(["practice", "delivery"] as DepartmentType[]).map((t) => (
            <fieldset key={t} className="assign-col">
              <legend>{TYPE_ICON[t]} {DEPT_TYPE_LABEL[t]}</legend>
              {depts.data.filter((d) => d.type === t && (d.active || d.id in chosen)).map((d) => {
                const on = d.id in chosen;
                const people = users.data.filter((u) => u.department_id === d.id && (u.active || (chosen[d.id] ?? []).includes(u.id)));
                return (
                  <div key={d.id} className={"assign-dept" + (on ? " is-on" : "")}>
                    <Checkbox label={<strong>{d.name}</strong>} checked={on} onChange={(e) => toggleDept(d.id, e.target.checked)} />
                    {on && (
                      <div className="assign-people">
                        {people.length ? people.map((u) => (
                          <Checkbox key={u.id} label={u.name} checked={(chosen[d.id] ?? []).includes(u.id)}
                            onChange={(e) => togglePerson(d.id, u.id, e.target.checked)} />
                        )) : <small className="muted">Nobody is in {d.name} yet (Setup › Users).</small>}
                      </div>
                    )}
                  </div>
                );
              })}
            </fieldset>
          ))}
        </div>
      )}
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" onClick={submit} disabled={save.isPending}>Save</Button>
      </DialogActions>
    </Dialog>
  );
}
