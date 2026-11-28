import { useOutletContext } from "react-router";

import type { Proposal } from "../proposals/api";
import { SearchPanel } from "./SearchPanel";

/** Proposal search section (spec §12.2f). */
export function ProposalSearchPage() {
  const p = useOutletContext<Proposal>();
  return <SearchPanel proposalId={p.id} proposalName={p.name} />;
}
