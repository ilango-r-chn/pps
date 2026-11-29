import { Navigate, Route, Routes } from "react-router";

import { AiModelsTab } from "./AiModelsTab";
import { CommonQuestionsTab } from "./CommonQuestionsTab";
import { DepartmentsTab } from "./DepartmentsTab";
import { UsersTab } from "./UsersTab";

export function SetupPage() {
  // Sections are the Setup menu in the left nav (D16); the top bar shows "Setup — <section>".
  return (
    <Routes>
      <Route index element={<Navigate to="common-questions" replace />} />
      <Route path="common-questions" element={<CommonQuestionsTab />} />
      <Route path="departments" element={<DepartmentsTab />} />
      <Route path="users" element={<UsersTab />} />
      <Route path="ai-models" element={<AiModelsTab />} />
      <Route path="*" element={<Navigate to="common-questions" replace />} />
    </Routes>
  );
}
