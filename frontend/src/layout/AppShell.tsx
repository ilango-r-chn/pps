import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft, BookOpen, ChevronsLeft, ChevronsRight, FolderKanban, Palette, Search, Settings, Wrench, type LucideIcon,
} from "lucide-react";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link, Outlet, useLocation, useMatch } from "react-router";

import { api, unwrap } from "../api/client";
import { Badge, Tooltip } from "../components";
import { UserSwitcher } from "../auth/UserSwitcher";
import { useProposal } from "../features/proposals/api";
import { daysLeft, formatDate } from "../features/proposals/format";
import { LIBRARY_SECTIONS } from "../features/library/sections";
import { PROPOSAL_SECTIONS } from "../features/proposals/sections";
import { SETUP_SECTIONS } from "../features/setup/sections";
import { ViewerProvider } from "../features/viewer/ViewerContext";
import { sectionLabel, type NavSection } from "./sections";
import "./shell.css";

/* Left nav (D16): icon-only by default with tooltips; the expand toggle shows labels and is remembered per browser.
   Landing menu by default; inside a proposal, Setup or the Library it becomes a context menu: Back + that page's sections. */

const NAV_KEY = "rfpw.nav.expanded";
const readExpanded = () => { try { return localStorage.getItem(NAV_KEY) === "1"; } catch { return false; } };
const writeExpanded = (v: boolean) => { try { localStorage.setItem(NAV_KEY, v ? "1" : "0"); } catch { /* ignore */ } };

const LANDING: { group: string; items: { to: string; label: string; icon: LucideIcon; end?: boolean }[] }[] = [
  { group: "Workspace", items: [
    { to: "/proposals", label: "Proposals", icon: FolderKanban },
    { to: "/search", label: "Global search", icon: Search },
    { to: "/library", label: "Case study library", icon: BookOpen },
  ] },
  { group: "Administration", items: [
    { to: "/setup", label: "Setup", icon: Settings },
    { to: "/dev/styleguide", label: "Design system", icon: Palette },
    { to: "/dev", label: "Developer tools", icon: Wrench, end: true },
  ] },
];

const PAGE_TITLES: [string, string][] = [
  ["/proposals", "Proposals"], ["/search", "Global search"], ["/library", "Case study library"], ["/setup", "Setup"],
  ["/dev/styleguide", "Design system"], ["/dev", "Developer tools"], ["/documents", "Document viewer"],
];

/** Lets a page put its actions into the top bar (e.g. the proposal's status, Processing details, Reprocess). */
const ActionsSlot = createContext<HTMLElement | null>(null);
export function TopBarActions({ children }: { children: ReactNode }) {
  const node = useContext(ActionsSlot);
  return node ? createPortal(children, node) : null;
}

function NavItem({ to, label, icon: Icon, end, expanded }: {
  to: string; label: string; icon: LucideIcon; end?: boolean; expanded: boolean;
}) {
  // Active state computed here, not via NavLink's className function: the Radix tooltip trigger merges className as a string.
  const active = !!useMatch({ path: to, end: !!end });
  const link = (
    <Link to={to} aria-label={expanded ? undefined : label} aria-current={active ? "page" : undefined}
      className={"navlink" + (active ? " active" : "")}>
      <Icon aria-hidden /><span className="navtext">{label}</span>
    </Link>
  );
  return expanded ? link : <Tooltip content={label} side="right">{link}</Tooltip>;
}

export function AppShell() {
  const [expanded, setExpanded] = useState(readExpanded);
  const [actionsNode, setActionsNode] = useState<HTMLElement | null>(null);
  useEffect(() => writeExpanded(expanded), [expanded]);

  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => unwrap(api.GET("/api/v1/health")),
    refetchInterval: 30_000,
  });
  const ok = health.data?.status === "ok";
  const healthText = health.isLoading ? "Checking services…" : ok ? "All services up" : "Some services unavailable";

  const { pathname } = useLocation();
  const inProposal = useMatch("/proposals/:proposalId/*");
  const inSetup = useMatch("/setup/*");
  const inLibrary = useMatch("/library/*");
  const proposalId = inProposal?.params.proposalId ?? "";
  const proposal = useProposal(proposalId, false, !!proposalId);

  const p = proposal.data;
  const meta = p && [p.client_name ?? "Client not set",
    p.submission_date ? `Submission ${formatDate(p.submission_date)} · ${daysLeft(p.submission_date)}` : "Submission date not set"].join(" · ");
  const context: { base: string; title: string; back: { to: string; label: string }; sections: NavSection[]; section?: string } | null =
    inProposal ? { base: `/proposals/${proposalId}`, title: p?.name ?? "Proposal", back: { to: "/proposals", label: "Back to proposals" },
                   sections: PROPOSAL_SECTIONS, section: inProposal.params["*"]?.split("/")[0] }
    : inSetup ? { base: "/setup", title: "Setup", back: { to: "/", label: "Back to main menu" },
                  sections: SETUP_SECTIONS, section: inSetup.params["*"]?.split("/")[0] }
    : inLibrary ? { base: "/library", title: "Case study library", back: { to: "/", label: "Back to main menu" },
                    sections: LIBRARY_SECTIONS, section: inLibrary.params["*"]?.split("/")[0] }
    : null;
  const view = context && sectionLabel(context.sections, context.section);
  const pageTitle = PAGE_TITLES.find(([p]) => pathname === p || pathname.startsWith(p + "/"))?.[1] ?? "RFP Workbench";
  const toggleLabel = expanded ? "Collapse menu" : "Expand menu";
  const ToggleIcon = expanded ? ChevronsLeft : ChevronsRight;
  const toggle = (
    <button type="button" className="navlink navtoggle" aria-expanded={expanded} aria-label={expanded ? undefined : toggleLabel}
      onClick={() => setExpanded((v) => !v)}>
      <ToggleIcon aria-hidden /><span className="navtext">{toggleLabel}</span>
    </button>
  );

  return (
    <div className={"shell" + (expanded ? " nav-expanded" : "")}>
      <aside className="sidenav" aria-label="Main navigation">
        <Link to="/" className="brand" aria-label="RFP Workbench home">
          <span className="logo" aria-hidden>R</span><span className="navtext">RFP Workbench</span>
        </Link>
        {context ? (
          <nav aria-label={`${context.title} sections`}>
            <NavItem to={context.back.to} label={context.back.label} icon={ArrowLeft} end expanded={expanded} />
            <hr className="navsep" />
            {expanded && <div className="navlabel" title={context.title}>{context.title}</div>}
            {context.sections.map((s) => (
              <NavItem key={s.path} to={`${context.base}/${s.path}`} label={s.label} icon={s.icon} expanded={expanded} />
            ))}
          </nav>
        ) : (
          LANDING.map((g, i) => (
            <nav key={g.group} aria-label={g.group}>
              {expanded ? <div className="navlabel">{g.group}</div> : i > 0 && <hr className="navsep" />}
              {g.items.map((it) => <NavItem key={it.to} {...it} expanded={expanded} />)}
            </nav>
          ))
        )}
        <div className="sidefoot">
          {expanded ? (
            <div className="health">
              LOCAL WORKSPACE<br />
              <span className={"dot" + (ok ? "" : " bad")} aria-hidden>●</span> {healthText}
            </div>
          ) : (
            <Tooltip content={healthText} side="right">
              <span className="health" role="status" aria-label={healthText}>
                <span className={"dot" + (ok ? "" : " bad")} aria-hidden>●</span>
              </span>
            </Tooltip>
          )}
          {expanded ? toggle : <Tooltip content={toggleLabel} side="right">{toggle}</Tooltip>}
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          {context ? (
            <div className="topbar-title">
              <strong className="topbar-name" title={meta ? `${context.title} · ${meta}` : context.title}>{context.title}</strong>
              {view && <span className="topbar-view">— {view}</span>}
              {meta && <span className="topbar-meta" title={meta}>{meta}</span>}
            </div>
          ) : (
            <div className="topbar-title"><strong className="topbar-name">{pageTitle}</strong></div>
          )}
          <div className="row topbar-actions">
            <div className="row" ref={setActionsNode} />
            <Badge tone="info">Dev identity</Badge>
            <UserSwitcher />
          </div>
        </header>
        <main className="content">
          <ActionsSlot.Provider value={actionsNode}>
            <ViewerProvider>
              <Outlet />
            </ViewerProvider>
          </ActionsSlot.Provider>
        </main>
      </div>
    </div>
  );
}
