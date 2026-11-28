import * as RT from "@radix-ui/react-toast";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

interface ToastItem { id: number; text: ReactNode; tone: "default" | "danger"; action?: { label: string; onClick: () => void } }
type Notify = (text: ReactNode, opts?: { tone?: "default" | "danger"; action?: ToastItem["action"] }) => void;

const ToastContext = createContext<Notify>(() => {});

/** Toasts (P-Toast): short confirmations bottom-right; errors stay longer. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const notify = useCallback<Notify>((text, opts) => {
    setItems((xs) => [...xs, { id: Date.now() + Math.random(), text, tone: opts?.tone ?? "default", action: opts?.action }]);
  }, []);
  return (
    <ToastContext.Provider value={notify}>
      <RT.Provider swipeDirection="right">
        {children}
        {items.map((t) => (
          <RT.Root key={t.id} className={"toast" + (t.tone === "danger" ? " toast-danger" : "")}
            duration={t.tone === "danger" ? 8000 : 3000}
            onOpenChange={(o) => !o && setItems((xs) => xs.filter((x) => x.id !== t.id))}>
            <RT.Description>{t.text}</RT.Description>
            {t.action && (
              <RT.Action altText={t.action.label} asChild>
                <button type="button" className="btn btn-link" onClick={t.action.onClick}>{t.action.label}</button>
              </RT.Action>
            )}
          </RT.Root>
        ))}
        <RT.Viewport className="toast-viewport" />
      </RT.Provider>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
