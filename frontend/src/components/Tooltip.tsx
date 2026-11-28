import * as RT from "@radix-ui/react-tooltip";
import type { ReactNode } from "react";

/** Tooltip (P-Tooltip). Supplementary only — never the sole place for essential information. */
export function Tooltip({ content, children, side }: {
  content: ReactNode; children: ReactNode; side?: "top" | "right" | "bottom" | "left";
}) {
  return (
    <RT.Root delayDuration={300}>
      <RT.Trigger asChild>{children}</RT.Trigger>
      <RT.Portal>
        <RT.Content className="tooltip" side={side} sideOffset={6}>
          {content}
          <RT.Arrow className="tooltip-arrow" />
        </RT.Content>
      </RT.Portal>
    </RT.Root>
  );
}

export const TooltipProvider = RT.Provider;
