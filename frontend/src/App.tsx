import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { DashboardLayout } from './layouts/DashboardLayout';
import { OverviewPage } from './pages/OverviewPage';
import { AssetsPage } from './pages/AssetsPage';
import { VulnerabilityPage } from './pages/VulnerabilityPage';
import { AssessmentsPage } from './pages/AssessmentsPage';
import { WaterPage } from './pages/WaterPage';
import { ElectricityPage } from './pages/ElectricityPage';
import { NetworkSecurityPage } from './pages/NetworkSecurityPage';
import { RiskPage } from './pages/RiskPage';
import { MitigationPage } from './pages/MitigationPage';
import { AssistantPage } from './pages/AssistantPage';
import { AuditPage } from './pages/AuditPage';
import { ReportsPage } from './pages/ReportsPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { SettingsPage } from './pages/SettingsPage';
import { MLAnalyticsPage } from './pages/MLAnalyticsPage';
import { SimulationsPage } from './pages/SimulationsPage';
import { LoginPage } from './pages/LoginPage';

const ProtectedRoute = ({ children }: { children: JSX.Element }) => {
  const token = localStorage.getItem('tara_token');
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route
          path="/"
          element={
            <ProtectedRoute>
              <DashboardLayout />
            </ProtectedRoute>
          }
        >
          <Route index element={<OverviewPage />} />
          <Route path="assets" element={<AssetsPage />} />
          <Route path="intelligence" element={<VulnerabilityPage />} />
          <Route path="assessments" element={<AssessmentsPage />} />
          <Route path="water" element={<WaterPage />} />
          <Route path="electricity" element={<ElectricityPage />} />
          <Route path="network-security" element={<NetworkSecurityPage />} />
          <Route path="risk" element={<RiskPage />} />
          <Route path="mitigations" element={<MitigationPage />} />
          <Route path="assistant" element={<AssistantPage />} />
          <Route path="audit" element={<AuditPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="integrations" element={<IntegrationsPage />} />
          <Route path="models" element={<MLAnalyticsPage />} />
          <Route path="simulations" element={<SimulationsPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
};
