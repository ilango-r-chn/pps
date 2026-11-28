import { BookOpen, Package, Upload } from "lucide-react";
import { Navigate, Route, Routes } from "react-router";

import { Can } from "../../auth/AuthContext";
import { Button, Card, EmptyState } from "../../components";
import { TopBarActions } from "../../layout/AppShell";

/** Case study library (spec §12 screen 5). Sections are the Library menu in the left nav (D16). */
export function LibraryPage() {
  return (
    <>
      <TopBarActions>
        <Can permission="library.manage">
          <Button size="sm" variant="primary" disabled title="Arrives in phase 8"><Upload aria-hidden /> Upload ZIP</Button>
        </Can>
      </TopBarActions>
      <Routes>
        <Route index element={<Navigate to="cases" replace />} />
        <Route path="cases" element={
          <Card><EmptyState icon={<BookOpen />} title="Arrives in phase 8">
            Practice uploads a zip of case studies; cards are built automatically and listed here with filters.
          </EmptyState></Card>} />
        <Route path="batches" element={
          <Card><EmptyState icon={<Package />} title="Arrives in phase 8">
            Each uploaded zip appears here with per-file status, errors, retry and version-conflict resolution.
          </EmptyState></Card>} />
        <Route path="*" element={<Navigate to="cases" replace />} />
      </Routes>
    </>
  );
}
