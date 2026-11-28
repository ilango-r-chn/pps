import { PageHeader } from "../../components";
import { SearchPanel } from "./SearchPanel";

/** Global search (spec §12.4): all non-archived proposals; saving asks which proposal. */
export function GlobalSearchPage() {
  return (
    <>
      <PageHeader title="Global search" description="Search across all non-archived proposals." />
      <SearchPanel />
    </>
  );
}
