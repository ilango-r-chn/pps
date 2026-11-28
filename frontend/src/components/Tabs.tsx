import * as RT from "@radix-ui/react-tabs";
import type { ReactNode } from "react";
import { NavLink } from "react-router";

/** Route-backed tabs for pages whose tabs are URLs (workspace, setup). */
export function RouteTabs({ tabs, label }: { tabs: { to: string; label: ReactNode; end?: boolean }[]; label: string }) {
  return (
    <nav className="tabs-list" aria-label={label}>
      {tabs.map((t) => (
        <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => "tab-trigger" + (isActive ? " active" : "")}>
          {t.label}
        </NavLink>
      ))}
    </nav>
  );
}

/** In-page tabs (Radix: arrow-key navigation, ARIA tabs pattern). */
export function Tabs({ tabs, value, defaultValue, onValueChange, label }: {
  tabs: { value: string; label: ReactNode; content: ReactNode }[];
  value?: string; defaultValue?: string; onValueChange?: (v: string) => void; label: string;
}) {
  return (
    <RT.Root value={value} defaultValue={defaultValue ?? tabs[0]?.value} onValueChange={onValueChange}>
      <RT.List className="tabs-list" aria-label={label}>
        {tabs.map((t) => <RT.Trigger key={t.value} value={t.value} className="tab-trigger">{t.label}</RT.Trigger>)}
      </RT.List>
      {tabs.map((t) => <RT.Content key={t.value} value={t.value}>{t.content}</RT.Content>)}
    </RT.Root>
  );
}
