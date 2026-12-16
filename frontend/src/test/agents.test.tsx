import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AxiosHeaders, type AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { agentApi } from '@services/api/agentApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { aiApi } from '@services/api/aiApi';
import { AgentWorkspacePage } from '@modules/agents/AgentWorkspacePage';
import type { AgentExecution, RegisteredAgent } from '../types/agents';

vi.mock('@services/api/agentApi', () => ({ agentApi: {
  overview: vi.fn(), agents: vi.fn(), register: vi.fn(), update: vi.fn(), disable: vi.fn(),
  rotate: vi.fn(), policies: vi.fn(), createPolicy: vi.fn(), updatePolicy: vi.fn(),
  executions: vi.fn(), execute: vi.fn(), action: vi.fn(), approvals: vi.fn(), decide: vi.fn(), audit: vi.fn(),
} }));
vi.mock('@services/api/enterpriseApi', () => ({ enterpriseApi: { organizations: vi.fn(), memberships: vi.fn() } }));
vi.mock('@services/api/aiApi', () => ({ aiApi: { listDocuments: vi.fn() } }));
vi.mock('@hooks/useAuth', () => ({
  useCurrentUser: () => ({ data: { data: { id: 1 } } }),
  useEffectivePermissions: () => ({ data: { roles: ['ORGANIZATION_ADMIN'], permissions: [] }, isLoading: false, isError: false, refetch: vi.fn() }),
}));

function response<T>(data: T): AxiosResponse<T> {
  return { data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() } };
}
const organization = { id: 'synthetic-org', name: 'Synthetic Tenant', slug: 'synthetic-tenant', profile: {}, created_at: '' };
const agent: RegisteredAgent = {
  id: 'synthetic-agent', organization: organization.id, owner: 1, name: 'Scoped synthetic agent',
  description: '', agent_type: 'PRIVACY_ASSISTANT', status: 'ACTIVE', trust_level: 'RESTRICTED',
  allowed_operations: ['INSPECT'], allowed_classifications: ['INTERNAL', 'CONFIDENTIAL'],
  allowed_sources: ['UPLOADED_DOCUMENT'], allowed_providers: ['ollama'],
  permitted_purposes: ['privacy_analysis'], allowed_fields: ['text'], rate_limit: 10,
  created_at: '', last_execution_at: null,
};
const execution: AgentExecution = {
  id: 'synthetic-execution', organization_id: organization.id, agent_id: agent.id,
  document_id: 'synthetic-document', requested_by_id: 1, operation: 'INSPECT', purpose: 'privacy_analysis',
  provider: 'ollama', privacy_mode: 'LOCAL_ONLY', state: 'BLOCKED', decision: 'DENY',
  error_code: 'AGENT_POLICY_UNAVAILABLE', response_text: '', response_expires_at: null, step_count: 4, retry_count: 0,
  created_at: '2026-01-01T00:00:00Z', completed_at: null, summary: {}, messages: [], approval: null,
};

function renderWorkspace(tab: string, cachedClient?: QueryClient) {
  const client = cachedClient || new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[`/agents?tab=${encodeURIComponent(tab)}`]}><AgentWorkspacePage /></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks(); localStorage.clear();
  vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [organization] }));
  vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [
    { id: 'membership', organization: organization.id, user: 1, role: 'ORGANIZATION_ADMIN', is_active: true, created_at: '' },
  ] }));
  vi.mocked(agentApi.overview).mockResolvedValue(response({
    mode: 'LOCAL_ONLY', external_forwarding: 'BLOCKED_BY_POLICY', registered_agents: 7, active_agents: 3,
    executions: 12, blocked_requests: 4, pending_approvals: 2, privacy_violations: 1,
    allowed: 2, protected: 5, failed: 1, execution_limitations: 'Local threads are not durable workers.',
  }));
  vi.mocked(agentApi.agents).mockResolvedValue(response({ results: [agent] }));
  vi.mocked(agentApi.executions).mockResolvedValue(response({ results: [] }));
  vi.mocked(agentApi.policies).mockResolvedValue(response({ results: [] }));
  vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [] }));
  vi.mocked(agentApi.audit).mockResolvedValue(response({ results: [] }));
  vi.mocked(aiApi.listDocuments).mockResolvedValue(response({ results: [
    { id: 'synthetic-document', original_filename: 'synthetic.txt', file_type: 'TXT', file_size: 30, checksum: '', created_at: '' },
  ] }));
});

describe('agentic workspace', () => {
  it('requires an organization instead of inventing agents or metrics', async () => {
    vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [] }));
    renderWorkspace('Command Center');
    expect(await screen.findByText('An organization is required')).toBeInTheDocument();
    expect(agentApi.agents).not.toHaveBeenCalled();
    expect(agentApi.overview).not.toHaveBeenCalled();
  });

  it('renders actual backend metrics and truthful processing restrictions', async () => {
    renderWorkspace('Command Center');
    expect(await screen.findByText('7', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText('Local threads are not durable workers.')).toBeInTheDocument();
    expect(screen.getByText(/External forwarding: BLOCKED_BY_POLICY/)).toBeInTheDocument();
  });

  it('shows a one-time registration credential without browser persistence', async () => {
    vi.mocked(agentApi.register).mockResolvedValue(response({ agent, credential: 'synthetic-credential-for-tests-only' }));
    renderWorkspace('Registry');
    await screen.findByRole('button', { name: /^Register agent$/ });
    fireEvent.change(screen.getByLabelText('Agent name'), { target: { value: 'New synthetic identity' } });
    fireEvent.click(screen.getByRole('button', { name: /^Register agent$/ }));
    expect(await screen.findByLabelText('New agent credential')).toHaveValue('synthetic-credential-for-tests-only');
    expect(screen.getByLabelText('New agent credential')).toHaveAttribute('type', 'password');
    fireEvent.click(screen.getByRole('button', { name: 'Show one-time credential' }));
    expect(screen.getByLabelText('New agent credential')).toHaveAttribute('type', 'text');
    expect(agentApi.register).toHaveBeenCalledWith(expect.objectContaining({ name: 'New synthetic identity', allowed_fields: ['text'] }));
    expect(JSON.stringify(localStorage)).not.toContain('synthetic-credential-for-tests-only');
    fireEvent.click(screen.getByRole('button', { name: 'Use for this session and dismiss' }));
    expect(screen.queryByLabelText('New agent credential')).not.toBeInTheDocument();
  });

  it('submits a real scoped execution and shows its backend denial without a fake release', async () => {
    vi.mocked(agentApi.execute).mockResolvedValue(response(execution));
    vi.mocked(agentApi.executions).mockResolvedValue(response({ results: [execution] }));
    renderWorkspace('Gateway');
    await screen.findByRole('option', { name: 'Scoped synthetic agent' });
    fireEvent.change(screen.getByLabelText('Registered agent'), { target: { value: agent.id } });
    fireEvent.change(screen.getByLabelText('Uploaded document'), { target: { value: 'synthetic-document' } });
    fireEvent.change(screen.getByLabelText('Agent credential (page memory only)'), { target: { value: 'synthetic-runtime-credential' } });
    expect(screen.queryByRole('option', { name: 'Summarize through local Ollama' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Execute Through Privacy Gateway' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('AGENT_POLICY_UNAVAILABLE');
    expect(agentApi.execute).toHaveBeenCalledWith(expect.objectContaining({
      agent_id: agent.id, document_id: 'synthetic-document', fields: ['text'], privacy_mode: 'LOCAL_ONLY',
    }), 'synthetic-runtime-credential');
    expect(screen.queryByText('Verified local model response')).not.toBeInTheDocument();
  });

  it('requires confirmation before revoking a previous credential through rotation', async () => {
    vi.mocked(agentApi.rotate).mockResolvedValue(response({ agent, credential: 'replacement-credential' }));
    renderWorkspace('Registry');
    fireEvent.click(await screen.findByRole('button', { name: agent.name }));
    fireEvent.click(screen.getByRole('button', { name: 'Rotate credential' }));
    expect(agentApi.rotate).not.toHaveBeenCalled();
    const dialog = screen.getByRole('dialog', { name: 'Rotate this agent credential?' });
    expect(dialog).toHaveTextContent('previous credential will stop working');
  });

  it('explains unavailable providers without inventing a response', async () => {
    vi.mocked(agentApi.executions).mockResolvedValue(response({ results: [{ ...execution, state: 'FAILED', error_code: 'PROVIDER_UNAVAILABLE' }] }));
    renderWorkspace('Workflows');
    fireEvent.click(await screen.findByRole('button', { name: 'syntheti' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Your document was not sent to another provider.');
    expect(screen.queryByText('Verified local model response')).not.toBeInTheDocument();
  });

  it('clears credentials on organization changes', async () => {
    const second = { ...organization, id: 'second-org', name: 'Second Synthetic Tenant' };
    vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [organization, second] }));
    renderWorkspace('Gateway');
    const credential = await screen.findByLabelText('Agent credential (page memory only)');
    fireEvent.change(credential, { target: { value: 'synthetic-runtime-credential' } });
    fireEvent.change(screen.getByLabelText('Agent organization'), { target: { value: second.id } });
    expect(credential).toHaveValue('');
    await waitFor(() => expect(localStorage.getItem('organizationId')).toBe(second.id));
    expect(JSON.stringify(localStorage)).not.toContain('synthetic-runtime-credential');
  });

  it('hides administrative actions for an ordinary user', async () => {
    vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [
      { id: 'membership', organization: organization.id, user: 1, role: 'STANDARD_USER', is_active: true, created_at: '' },
    ] }));
    renderWorkspace('Registry');
    expect(await screen.findByText('Only organization administrators can register or configure agents.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Register agent$/ })).not.toBeInTheDocument();
  });

  it('does not expose self-approval controls to the requester', async () => {
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [{
      ...execution, state: 'WAITING_FOR_APPROVAL', approval: {
        id: 'synthetic-approval', status: 'PENDING', expires_at: '2099-01-01T00:00:00Z',
        reviewer_id: null, reason: '', decided_at: null,
      },
    }] }));
    renderWorkspace('Approvals');
    expect(await screen.findByText('A different authorized reviewer is required.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Approve$/ })).not.toBeInTheDocument();
    expect(agentApi.decide).not.toHaveBeenCalled();
  });

  it('refreshes document choices instead of retaining the global five-minute stale cache', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0, staleTime: 300_000 } } });
    client.setQueryData(['agentDocuments', organization.id], response({ results: [] }));
    renderWorkspace('Gateway', client);
    expect(await screen.findByRole('option', { name: 'synthetic.txt · TXT' })).toBeInTheDocument();
    expect(aiApi.listDocuments).toHaveBeenCalled();
  });
});
