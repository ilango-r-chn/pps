import { Upload } from "lucide-react";
import { useState } from "react";
import { Navigate, Route, Routes } from "react-router";

import { Can } from "../../auth/AuthContext";
import { Button } from "../../components";
import { TopBarActions } from "../../layout/AppShell";
import { BatchDetail, BatchesList, UploadZipDialog } from "./Batches";
import { CaseStudyDetail } from "./CaseStudyDetail";
import { LibraryList } from "./LibraryList";
import "./library.css";

/** Case study library (spec §12 screen 5). Sections are the Library menu in the left nav (D16). */
export function LibraryPage() {
  const [uploading, setUploading] = useState(false);
  return (
    <>
      <TopBarActions>
        <Can permission="library.manage">
          <Button size="sm" variant="primary" onClick={() => setUploading(true)}><Upload aria-hidden /> Upload ZIP</Button>
        </Can>
      </TopBarActions>
      <Routes>
        <Route index element={<Navigate to="cases" replace />} />
        <Route path="cases" element={<LibraryList />} />
        <Route path="cases/:caseStudyId" element={<CaseStudyDetail />} />
        <Route path="batches" element={<BatchesList />} />
        <Route path="batches/:batchId" element={<BatchDetail />} />
        <Route path="*" element={<Navigate to="cases" replace />} />
      </Routes>
      {uploading && <UploadZipDialog onClose={() => setUploading(false)} />}
    </>
  );
}
