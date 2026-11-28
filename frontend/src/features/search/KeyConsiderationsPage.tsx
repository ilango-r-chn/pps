import { useOutletContext } from "react-router";

import type { Proposal } from "../proposals/api";
import { KeyConsiderationsCard } from "./KeyConsiderationsCard";

/** Key Considerations of a proposal, as their own workspace section (FR-14, FR-36 to FR-38). */
export function KeyConsiderationsPage() {
  const p = useOutletContext<Proposal>();
  return <KeyConsiderationsCard proposalId={p.id} />;
}
