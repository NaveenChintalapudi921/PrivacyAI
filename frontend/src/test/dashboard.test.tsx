import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DashboardPage } from '@modules/dashboard/DashboardPage';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { agentApi } from '@services/api/agentApi';
import { aiApi } from '@services/api/aiApi';

vi.mock('@services/api/enterpriseApi', () => ({ enterpriseApi: { analytics: vi.fn(), audit: vi.fn() } }));
vi.mock('@services/api/agentApi', () => ({ agentApi: { overview: vi.fn() } }));
vi.mock('@services/api/aiApi', () => ({ aiApi: { listOrganizationDocuments: vi.fn() } }));

function renderDashboard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter><DashboardPage /></MemoryRouter></QueryClientProvider>);
}

describe('privacy dashboard', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    localStorage.setItem('organizationId', 'org');
    vi.mocked(enterpriseApi.analytics).mockResolvedValue({ data: {
      processed_documents: 12, sensitive_entities: 23, successful_protections: 8,
      awaiting_approval: 2, risk_distribution: { LOW: 6, HIGH: 4, CRITICAL: 2 },
    } } as never);
    vi.mocked(agentApi.overview).mockResolvedValue({ data: { executions: 17, blocked_requests: 3, pending_approvals: 1 } } as never);
    vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue({ data: { results: [] } } as never);
    vi.mocked(enterpriseApi.audit).mockResolvedValue({ data: { results: [{
      id: 'synthetic-audit', event_type: 'DOCUMENT_PROTECTED', result: 'ALLOW', timestamp: '2026-01-01T00:00:00Z',
    }] } } as never);
  });

  it('shows real privacy metrics and product actions without infrastructure details', async () => {
    renderDashboard();
    expect(await screen.findByText('23')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(await screen.findByText('17')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Upload and analyze document' })).toHaveAttribute('href', '/ai-processing');
    expect(screen.getByRole('link', { name: 'Choose a privacy-aware agent' })).toHaveAttribute('href', '/workspace');
    expect(await screen.findByText('Your first protected document starts here')).toBeInTheDocument();
    expect(await screen.findByText('document protected')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Activity history' })).toHaveAttribute('href', '/activity');
    expect(screen.queryByText('Operational services')).not.toBeInTheDocument();
    expect(screen.queryByText(/Redis|Celery|API connection|Database/)).not.toBeInTheDocument();
  });

  it('reports missing data rather than fabricating zero totals', async () => {
    vi.mocked(enterpriseApi.analytics).mockRejectedValue(new Error('unavailable'));
    renderDashboard();
    expect(await screen.findByText('Privacy overview unavailable')).toBeInTheDocument();
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0);
    expect(screen.queryByText('No privacy analyses yet. Start in Privacy Studio.')).not.toBeInTheDocument();
  });
});
