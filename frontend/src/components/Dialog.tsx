import * as RD from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./Button";

export function Dialog({ open, onOpenChange, title, description, wide, children }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; description?: ReactNode; wide?: boolean; children: ReactNode;
}) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Overlay className="dialog-overlay" />
        <RD.Content className={"dialog-content" + (wide ? " wide" : "")}>
          <RD.Title asChild><h2>{title}</h2></RD.Title>
          {description
            ? <RD.Description className="muted">{description}</RD.Description>
            : <RD.Description className="sr-only">{title}</RD.Description>}
          {children}
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}

export function DialogActions({ children }: { children: ReactNode }) {
  return <div className="dialog-actions">{children}</div>;
}

/** Side panel (P-Drawer) — used for the citation viewer. Focus is trapped while open; Esc closes. */
export function Drawer({ open, onOpenChange, title, subtitle, children }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; subtitle?: ReactNode; children: ReactNode;
}) {
  return (
    <RD.Root open={open} onOpenChange={onOpenChange}>
      <RD.Portal>
        <RD.Content className="drawer" aria-label={title}>
          <div className="drawer-head">
            <RD.Title asChild><h2>{title}</h2></RD.Title>
            <RD.Close asChild><Button variant="ghost" aria-label="Close"><X aria-hidden /> Close</Button></RD.Close>
          </div>
          {subtitle ? <RD.Description className="muted">{subtitle}</RD.Description> : <RD.Description className="sr-only">{title}</RD.Description>}
          {children}
        </RD.Content>
      </RD.Portal>
    </RD.Root>
  );
}
