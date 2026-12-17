import { Navigate } from 'react-router-dom';
import { LoginPage } from '@modules/authentication/LoginPage';
import { RegisterPage } from '@modules/authentication/RegisterPage';
import { DashboardPage } from '@modules/dashboard/DashboardPage';
import { SystemStatusPage } from '@modules/system-status/SystemStatusPage';
import { AIProcessingPage } from '@modules/ai/AIProcessingPage';
import { ProviderManagementPage } from '@modules/ai/ProviderManagementPage';
import { ProfileSettingsPage } from '@modules/accounts/ProfileSettingsPage';
import { EnterpriseWorkspacePage } from '@modules/enterprise/EnterpriseWorkspacePage';
import { ProtectedRoute } from '@components/shared/ProtectedRoute';
import { AppLayout } from './App';
import { AgentWorkspacePage } from '@modules/agents/AgentWorkspacePage';
import { EverydayAgentPage } from '@modules/agents/EverydayAgentPage';
import { LandingPage } from '@modules/landing/LandingPage';
import { DocumentLibraryPage } from '@modules/ai/DocumentLibraryPage';
import { ApprovalsPage } from '@modules/enterprise/ApprovalsPage';
import { ActivityPage } from '@modules/enterprise/ActivityPage';
import { DemoDocumentsPage } from '@modules/ai/DemoDocumentsPage';

export const routes = [
  ...[
    { path: '/documents', page: <DocumentLibraryPage /> },
    { path: '/protected-documents', page: <DocumentLibraryPage protectedOnly /> },
    { path: '/demo-documents', page: <DemoDocumentsPage /> },
    { path: '/reports', page: <DocumentLibraryPage reportsOnly /> },
    { path: '/approvals', page: <ApprovalsPage /> },
    { path: '/activity', page: <ActivityPage /> },
  ].map(({ path, page }) => ({ path, element: <ProtectedRoute><AppLayout>{page}</AppLayout></ProtectedRoute> })),
  {
    path: '/workspace',
    element: <ProtectedRoute><AppLayout><EverydayAgentPage /></AppLayout></ProtectedRoute>,
  },
  {
    path: '/agents',
    element: <ProtectedRoute><AppLayout><AgentWorkspacePage /></AppLayout></ProtectedRoute>,
  },
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/register',
    element: <RegisterPage />,
  },
  {
    path: '/dashboard',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <DashboardPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/system-status',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <SystemStatusPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/ai-processing',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <AIProcessingPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/ai-providers',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <ProviderManagementPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/profile',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <ProfileSettingsPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/settings',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <ProfileSettingsPage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/enterprise',
    element: (
      <ProtectedRoute>
        <AppLayout>
          <EnterpriseWorkspacePage />
        </AppLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/',
    element: <LandingPage />,
  },
  {
    path: '*',
    element: <Navigate to="/workspace" replace />,
  },
];
