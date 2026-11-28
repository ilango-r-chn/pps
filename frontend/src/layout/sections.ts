import type { LucideIcon } from "lucide-react";

/** A page's sub-sections, shown as the context menu in the left nav (D16) instead of a tab strip. */
export type NavSection = { path: string; label: string; icon: LucideIcon };

export const sectionLabel = (sections: NavSection[], path: string | undefined) =>
  sections.find((s) => s.path === path)?.label;
