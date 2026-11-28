import { lazy, Suspense } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";

import { fetchFile } from "../../api/client";
import { Button, Loading, PageHeader } from "../../components";

const PdfViewer = lazy(() => import("./PdfViewer").then((m) => ({ default: m.PdfViewer })));

/** Full-page document viewer (spec §12.3): /documents/:id/view?page=&q= */
export function DocumentViewerPage() {
  const { documentId = "" } = useParams();
  const [sp] = useSearchParams();
  const navigate = useNavigate();
  const label = sp.get("label") ?? "";
  const name = sp.get("name") ?? "Document";
  return (
    <>
      <PageHeader title={`${label ? label + " · " : ""}${name}`}
        actions={<>
          <Button onClick={() => navigate(-1)}>Back</Button>
          <Button onClick={() => fetchFile(`/api/v1/documents/${documentId}/pdf`, { open: true })}>Open PDF in new tab</Button>
        </>} />
      <Suspense fallback={<Loading>Loading viewer…</Loading>}>
        <PdfViewer fullPage target={{ documentId, page: Number(sp.get("page") || 1), quote: sp.get("q"), label, filename: name }} />
      </Suspense>
    </>
  );
}
