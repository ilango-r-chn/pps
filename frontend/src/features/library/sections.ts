import { BookOpen, Package } from "lucide-react";

import type { NavSection } from "../../layout/sections";

/** Case study library sections — the Library menu in the left nav (D16; spec §12 screen 5). */
export const LIBRARY_SECTIONS: NavSection[] = [
  { path: "cases", label: "Library", icon: BookOpen },
  { path: "batches", label: "Batches", icon: Package },
];
