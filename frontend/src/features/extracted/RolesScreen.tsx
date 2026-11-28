import { Users } from "lucide-react";
import { useOutletContext } from "react-router";

import type { Proposal } from "../proposals/api";
import { useSection } from "./api";
import { GroupCard, ItemTable, RunBanner, SectionProvider, SectionState, fmt } from "./components";
import { DEPLOYMENT, PHASE } from "./labels";

/** Mandatory roles (spec §12.2): key personnel and minimum team. Backed by the Overview extraction. */
export function RolesScreen() {
  const p = useOutletContext<Proposal>();
  const q = useSection(p.id, "overview");
  if (!q.data) return <SectionState isLoading={q.isLoading} error={q.error} />;
  return (
    <SectionProvider proposalId={p.id} section="overview" view={q.data} label="Mandatory roles">
      <RunBanner section="overview" />
      <GroupCard group="mandatory_roles" icon={<Users />} description="Roles the bidder must deploy, with experience and qualifications" title="Mandatory roles and key personnel">
        <ItemTable path="mandatory_roles" group="mandatory_roles" noun="role" columns={[
          { label: "Role", render: (it) => <><strong>{String(it.title)}</strong>{!it.mandatory && <small className="muted">Optional</small>}</> },
          { label: "Count", render: (it) => fmt(it.count), className: "num" },
          { label: "Deployment", render: (it) => fmt(it.deployment, DEPLOYMENT) },
          { label: "Min. experience", render: (it) => (it.min_experience_years ? `${fmt(it.min_experience_years)} years` : "—") },
          { label: "Qualifications / certifications", render: (it) => fmt([...(it.qualifications as string[] ?? []), ...(it.certifications as string[] ?? [])]) },
          { label: "Phase", render: (it) => fmt(it.phase, PHASE) },
        ]} fields={[
          { name: "title", label: "Role", required: true }, { name: "count", label: "Count", type: "int" },
          { name: "deployment", label: "Deployment", type: "select", options: DEPLOYMENT },
          { name: "min_experience_years", label: "Minimum experience (years)", type: "number" },
          { name: "phase", label: "Phase", type: "select", options: { implementation: "Implementation", om: "O&M", both: "Both" } },
          { name: "mandatory", label: "Mandatory", type: "bool" },
          { name: "qualifications", label: "Qualifications", type: "list" }, { name: "certifications", label: "Certifications", type: "list" },
        ]} />
      </GroupCard>

    </SectionProvider>
  );
}
