import { createContext, lazy, Suspense, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";

import { Drawer, Loading } from "../../components";
import type { ViewerTarget } from "./PdfViewer";

const PdfViewer = lazy(() => import("./PdfViewer").then((m) => ({ default: m.PdfViewer })));

const Ctx = createContext<(t: ViewerTarget) => void>(() => {});

/** App-wide citation viewer: any CitationChip or document link calls `useOpenViewer()(target)`. */
export function ViewerProvider({ children }: { children: ReactNode }) {
  const [target, setTarget] = useState<ViewerTarget | null>(null);
  const navigate = useNavigate();
  const open = useCallback((t: ViewerTarget) => setTarget(t), []);
  const title = target ? `${target.label ? target.label + " · " : ""}${target.filename ?? "Document"}` : "Document";
  const fullPageUrl = useMemo(() => {
    if (!target) return "";
    const q = new URLSearchParams({ page: String(target.page ?? 1) });
    if (target.quote) q.set("q", target.quote);
    if (target.label) q.set("label", target.label);
    if (target.filename) q.set("name", target.filename);
    return `/documents/${target.documentId}/view?${q}`;
  }, [target]);
  return (
    <Ctx.Provider value={open}>
      {children}
      <Drawer open={!!target} onOpenChange={(o) => !o && setTarget(null)} title="Source evidence" subtitle={title}>
        {target && (
          <Suspense fallback={<Loading>Loading viewer…</Loading>}>
            <PdfViewer target={target} onOpenFullPage={target.pdfUrl ? undefined : () => { setTarget(null); navigate(fullPageUrl); }} />
          </Suspense>
        )}
      </Drawer>
    </Ctx.Provider>
  );
}

export const useOpenViewer = () => useContext(Ctx);
