import {
  Award, Calculator, CalendarRange, ClipboardCheck, FileText, Gauge, LayoutDashboard, Lightbulb, ListTree,
  MessagesSquare, Scale, Search, Target, Users,
} from "lucide-react";

import type { NavSection } from "../../layout/sections";

/** Proposal workspace sections — the proposal menu in the left nav (D16), one route each. */
export const PROPOSAL_SECTIONS: NavSection[] = [
  { path: "overview", label: "Overview", icon: LayoutDashboard },
  { path: "key-considerations", label: "Key Considerations", icon: Lightbulb },
  { path: "evaluation", label: "Evaluation", icon: Target },
  { path: "timelines", label: "Timelines", icon: CalendarRange },
  { path: "roles", label: "Mandatory Roles", icon: Users },
  { path: "scope", label: "Scope", icon: ListTree },
  { path: "eligibility", label: "Eligibility", icon: ClipboardCheck },
  { path: "pricing", label: "Pricing", icon: Calculator },
  { path: "penalties", label: "Penalties", icon: Scale },
  { path: "slas", label: "SLAs", icon: Gauge },
  { path: "qa", label: "Q&A", icon: MessagesSquare },
  { path: "case-studies", label: "Case Studies", icon: Award },
  { path: "documents", label: "Documents", icon: FileText },
  { path: "search", label: "Search", icon: Search },
];
