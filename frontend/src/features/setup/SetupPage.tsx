import { useQuery } from "@tanstack/react-query";
import { MessagesSquare, Plus, Tags } from "lucide-react";
import { Navigate, Route, Routes } from "react-router";

import { api, unwrap, type Schemas } from "../../api/client";
import { Can, ROLE_LABEL } from "../../auth/AuthContext";
import { AiModelsTab } from "./AiModelsTab";
import { Badge, Button, Card, Disclosure, EmptyState, Loading, Notice, Table } from "../../components";

type Category = Schemas["ServiceCategoryOut"];

function CommonQuestions() {
  const q = useQuery({ queryKey: ["common-questions"], queryFn: () => unwrap(api.GET("/api/v1/setup/common-questions")) });
  return (
    <Card icon={<MessagesSquare />} description="Asked of every proposal" title="Common questions" actions={<Can permission="setup.common_questions">
      <Button variant="primary" disabled title="Editing arrives in phase 7"><Plus aria-hidden /> Add common question</Button>
    </Can>}>
      {q.isLoading && <Loading />}
      {q.error && <Notice tone="danger">{q.error.message}</Notice>}
      {q.data && q.data.length === 0 && <EmptyState title="No common questions">Run <code>python -m app.seed</code> to load the starter set.</EmptyState>}
      {q.data && q.data.length > 0 && (
        <Table head={["Order", "Question", "Category", "Owner", "Guidance", "Status"]}>
          {q.data.map((c, i) => (
            <tr key={c.id}>
              <td>{String(i + 1).padStart(2, "0")}</td>
              <td>{c.text}</td>
              <td>{c.category}</td>
              <td>{ROLE_LABEL[c.owner_role]}</td>
              <td className="muted">{c.guidance}</td>
              <td>{c.active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}</td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}

function ServiceCategories() {
  const q = useQuery({ queryKey: ["service-categories"], queryFn: () => unwrap(api.GET("/api/v1/setup/service-categories")) });
  const roots = (q.data ?? []).filter((c) => !c.parent_id);
  const children = (id: string): Category[] => (q.data ?? []).filter((c) => c.parent_id === id);
  return (
    <Card icon={<Tags />} title="Service categories" actions={<Can permission="setup.service_categories">
      <Button variant="primary" disabled title="Editing arrives in phase 7"><Plus aria-hidden /> Add category</Button>
    </Can>}>
      {q.error && <Notice tone="danger">{q.error.message}</Notice>}
      {roots.map((r) => (
        <Disclosure key={r.id} open summary={<>{r.name} <small className="muted">· {children(r.id).length} sub-categories</small></>}>
          {children(r.id).map((c) => <div key={c.id}>{c.name}</div>)}
        </Disclosure>
      ))}
    </Card>
  );
}

export function SetupPage() {
  // Sections are the Setup menu in the left nav (D16); the top bar shows "Setup — <section>".
  return (
    <Routes>
      <Route index element={<Navigate to="common-questions" replace />} />
      <Route path="common-questions" element={<CommonQuestions />} />
      <Route path="service-categories" element={<ServiceCategories />} />
      <Route path="ai-models" element={<AiModelsTab />} />
      <Route path="*" element={<Navigate to="common-questions" replace />} />
    </Routes>
  );
}
