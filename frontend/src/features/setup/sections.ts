import { Building2, Cpu, ListChecks, Users } from "lucide-react";

import type { NavSection } from "../../layout/sections";

/** Setup sections — the Setup menu in the left nav (D16). */
export const SETUP_SECTIONS: NavSection[] = [
  { path: "common-questions", label: "Common questions", icon: ListChecks },
  { path: "departments", label: "Departments", icon: Building2 },
  { path: "users", label: "Users", icon: Users },
  { path: "ai-models", label: "AI models", icon: Cpu },
];
