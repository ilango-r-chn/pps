import { Cpu, FolderTree, ListChecks } from "lucide-react";

import type { NavSection } from "../../layout/sections";

/** Setup sections — the Setup menu in the left nav (D16). */
export const SETUP_SECTIONS: NavSection[] = [
  { path: "common-questions", label: "Common questions", icon: ListChecks },
  { path: "service-categories", label: "Service categories", icon: FolderTree },
  { path: "ai-models", label: "AI models", icon: Cpu },
];
