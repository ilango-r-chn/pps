import clsx from "clsx";
import type { ReactNode } from "react";

/** Inline notice (P-Notice): the issue and the next action, in plain language. */
export function Notice({ tone = "warning", children }: { tone?: "warning" | "danger" | "info" | "success"; children: ReactNode }) {
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={clsx("notice", tone !== "warning" && `notice-${tone}`)}>
      {children}
    </div>
  );
}
