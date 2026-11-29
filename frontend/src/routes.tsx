import { createBrowserRouter, Navigate } from "react-router";

import { DevToolsPage } from "./dev/DevToolsPage";
import { DocumentsTab } from "./features/documents/DocumentsTab";
import { DocumentViewerPage } from "./features/viewer/DocumentViewerPage";
import { StyleGuidePage } from "./dev/StyleGuidePage";
import { LibraryPage } from "./features/library/LibraryPage";
import { ProposalsPage } from "./features/proposals/ProposalsPage";
import { EvaluationScreen } from "./features/extracted/EvaluationScreen";
import { OverviewScreen } from "./features/extracted/OverviewScreen";
import { RolesScreen } from "./features/extracted/RolesScreen";
import { TimelinesScreen } from "./features/extracted/TimelinesScreen";
import { EligibilityScreen } from "./features/extracted/EligibilityScreen";
import { PenaltiesScreen, PricingScreen, ScopeScreen, SlasScreen } from "./features/extracted/SectionScreens";
import { ProposalWorkspace, WorkspaceTabPlaceholder } from "./features/proposals/ProposalWorkspace";
import { QaScreen } from "./features/qa/QaScreen";
import { GlobalSearchPage } from "./features/search/GlobalSearchPage";
import { KeyConsiderationsPage } from "./features/search/KeyConsiderationsPage";
import { ProposalSearchPage } from "./features/search/ProposalSearchPage";
import { SetupPage } from "./features/setup/SetupPage";
import { AppShell } from "./layout/AppShell";

const tabs = ["case-studies"] as const;

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Navigate to="/proposals" replace /> },
      { path: "proposals", element: <ProposalsPage /> },
      {
        path: "proposals/:proposalId",
        element: <ProposalWorkspace />,
        children: [
          { index: true, element: <Navigate to="overview" replace /> },
          ...tabs.map((t) => ({ path: t, element: <WorkspaceTabPlaceholder tab={t} /> })),
          { path: "overview", element: <OverviewScreen /> },
          { path: "qa", element: <QaScreen /> },
          { path: "key-considerations", element: <KeyConsiderationsPage /> },
          { path: "evaluation", element: <EvaluationScreen /> },
          { path: "timelines", element: <TimelinesScreen /> },
          { path: "roles", element: <RolesScreen /> },
          { path: "scope", element: <ScopeScreen /> },
          { path: "eligibility", element: <EligibilityScreen /> },
          { path: "pricing", element: <PricingScreen /> },
          { path: "penalties", element: <PenaltiesScreen /> },
          { path: "slas", element: <SlasScreen /> },
          { path: "documents", element: <DocumentsTab /> },
          { path: "search", element: <ProposalSearchPage /> },
        ],
      },
      { path: "documents/:documentId/view", element: <DocumentViewerPage /> },
      { path: "search", element: <GlobalSearchPage /> },
      { path: "library/*", element: <LibraryPage /> },
      { path: "setup/*", element: <SetupPage /> },
      { path: "dev", element: <DevToolsPage /> },
      { path: "dev/styleguide", element: <StyleGuidePage /> },
      { path: "*", element: <Navigate to="/proposals" replace /> },
    ],
  },
]);
