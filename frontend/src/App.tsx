import type { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { getToken } from './api.ts'
import { Shell } from './layout/Shell.tsx'
import { CasesPage } from './pages/CasesPage.tsx'
import { EndpointDetailPage } from './pages/EndpointDetailPage.tsx'
import { EndpointsPage } from './pages/EndpointsPage.tsx'
import { ImportPage } from './pages/ImportPage.tsx'
import { LoginPage } from './pages/LoginPage.tsx'
import { ModelPage } from './pages/ModelPage.tsx'
import { DefectsPage } from './pages/DefectsPage.tsx'
import { LaterPage } from './pages/LaterPage.tsx'
import { ReportsPage } from './pages/ReportsPage.tsx'
import { RunsPage } from './pages/RunsPage.tsx'
import { ScriptsPage } from './pages/ScriptsPage.tsx'
import { OverviewPage } from './pages/OverviewPage.tsx'
import { ProjectDetailPage } from './pages/ProjectDetailPage.tsx'
import { ProjectsPage } from './pages/ProjectsPage.tsx'
import { RegisterPage } from './pages/RegisterPage.tsx'

function Private({ children }: { children: ReactNode }) {
  if (!getToken()) {
    return <Navigate to="/login" replace />
  }
  return children
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        element={
          <Private>
            <Shell />
          </Private>
        }
      >
        <Route index element={<OverviewPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="import" element={<ImportPage />} />
        <Route path="endpoints" element={<EndpointsPage />} />
        <Route path="endpoints/:projectId/:endpointId" element={<EndpointDetailPage />} />
        <Route path="cases" element={<CasesPage />} />
        <Route path="scripts" element={<ScriptsPage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="defects" element={<DefectsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="model" element={<ModelPage />} />
        <Route path="later/:topic" element={<LaterPage />} />
      </Route>
    </Routes>
  )
}
