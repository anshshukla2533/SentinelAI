import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '../auth';
import { DashboardLayout } from '../components/layout';
import { LandingPage } from '../pages/Landing';
import { LoginPage } from '../pages/Login';
import { SignupPage } from '../pages/Signup';
import { DashboardPage } from '../pages/Dashboard';
import { DevicesPage } from '../pages/Devices';
import { ServicePage } from '../pages/Service';
import { MonitoringPage } from '../pages/Monitoring';
import { LogsPage } from '../pages/Logs';
import { AlertsPage } from '../pages/Alerts';
import { ReportsPage } from '../pages/Reports';
import { SettingsPage } from '../pages/Settings';
import { WorkspaceProvider } from '../workspace';
import { WorkspaceDataProvider } from '../hooks/useWorkspaceData';
import { WorkspaceFilterProvider } from '../workspaceFilter';
import { InvitePage } from '../pages/Invite';
import { StatusPage } from '../pages/Status';
import { TeamPage } from '../pages/Team';
import { NotFoundPage } from '../pages/NotFound';
import { DocsPage } from '../pages/Docs';
import { AddSystemPage } from '../pages/AddSystem';
import { PrivateRoute } from './PrivateRoute';

export function AppRoutes() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route
            path="/login/*"
            element={<LoginPage />}
          />
          <Route
            path="/signup/*"
            element={<SignupPage />}
          />
          <Route path="/invite" element={<InvitePage />} />
          <Route path="/docs" element={<DocsPage />} />
          <Route path="/status/:slug" element={<StatusPage />} />
          <Route
            path="/dashboard"
            element={
              <PrivateRoute>
                <WorkspaceProvider>
                  <WorkspaceFilterProvider>
                    <WorkspaceDataProvider>
                      <DashboardLayout />
                    </WorkspaceDataProvider>
                  </WorkspaceFilterProvider>
                </WorkspaceProvider>
              </PrivateRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="add-system" element={<AddSystemPage />} />
            <Route path="devices" element={<DevicesPage />} />
            <Route path="services/:serviceId" element={<ServicePage />} />
            <Route path="monitoring" element={<MonitoringPage />} />
            <Route path="logs" element={<LogsPage />} />
            <Route path="alerts" element={<AlertsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="team" element={<TeamPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

