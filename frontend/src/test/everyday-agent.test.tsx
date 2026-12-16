import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EverydayAgentPage } from '@modules/agents/EverydayAgentPage';
import { agentApi } from '@services/api/agentApi';
import { aiApi } from '@services/api/aiApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { setActiveOrganization } from '@services/organization';
import type { AgentExecution, DefaultProfile } from '../types/agents';

vi.mock('@services/api/agentApi', () => ({ agentApi: {
  provisionDefaults: vi.fn(), defaultExecutions: vi.fn(), executeDefault: vi.fn(),
  defaultAction: vi.fn(), localProviderStatus: vi.fn(), execution: vi.fn(),
} }));
vi.mock('@services/api/enterpriseApi', () => ({ enterpriseApi: { organizations: vi.fn(), memberships: vi.fn() } }));
vi.mock('@services/api/aiApi', () => ({ aiApi: { listOrganizationDocuments: vi.fn(), upload: vi.fn() } }));
vi.mock('@hooks/useAuth', () => ({
  useCurrentUser: () => ({ data: { data: { id: 1 } } }),
  useEffectivePermissions: () => ({ data: { roles: ['STANDARD_USER'], permissions: [] }, isLoading: false, isError: false, refetch: vi.fn() }),
}));

function response<T>(data: T): AxiosResponse<T> {
  return { data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() } };
}
const names = ['HR Assistant', 'Customer Support Agent', 'Finance Assistant', 'Legal Document Agent', 'Privacy Guardian'];
const codes = ['default-hr-assistant', 'default-customer-support', 'default-finance-assistant', 'default-legal-document', 'default-privacy-guardian'];
const profiles: DefaultProfile[] = names.map((name, index) => ({
  code: codes[index],
  agent: {
    id: `agent-${index}`, organization: 'org', owner: 2, default_code: codes[index], name,
    description: 'Synthetic document assistant', agent_type: 'PRIVACY_ASSISTANT', status: 'ACTIVE',
    trust_level: 'RESTRICTED', allowed_operations: ['INSPECT'], allowed_classifications: ['INTERNAL'],
    allowed_sources: ['UPLOADED_DOCUMENT'], allowed_providers: ['ollama'], permitted_purposes: ['privacy_analysis'],
    allowed_fields: ['text'], rate_limit: 10, created_at: '', last_execution_at: null,
  },
  tasks: [{
    id: `${codes[index]}-inspect`, name: 'Inspect document', description: 'Run privacy inspection.',
    operation: 'INSPECT', purpose: 'privacy_analysis', provider_requirement: 'none',
    required_inputs: ['document'], document_types: ['TXT'], required_permissions: ['owned document'],
    privacy_requirements: ['LOCAL_ONLY'], output_format: 'privacy_report',
  }],
}));
const execution: AgentExecution = {
  id: 'execution', organization_id: 'org', agent_id: 'agent-0', document_id: 'doc', requested_by_id: 1,
  operation: 'INSPECT', purpose: 'privacy_analysis', default_task_id: 'default-hr-assistant-inspect',
  provider: 'ollama', privacy_mode: 'LOCAL_ONLY', state: 'COMPLETED', decision: 'ALLOW',
  error_code: '', response_text: '', response_expires_at: null, step_count: 1, retry_count: 0,
  created_at: '2026-01-01T00:00:00Z', completed_at: null,
  summary: { classification: 'INTERNAL', verification_status: 'PASSED', residual_risk_score: 5 },
  messages: [{ id: 'message', sequence: 1, sender_agent_id: 'orchestrator', receiver_agent_id: 'access_control',
    task_type: 'AUTHENTICATE_AUTHORIZE', input_reference: 'document:doc', output_reference: 'execution:execution',
    status: 'AUTHENTICATING', timestamp: '2026-01-01T00:00:00Z', evidence_references: [] }],
  approval: null,
};
const document = { id: 'doc', original_filename: 'synthetic.txt', file_type: 'TXT', file_size: 10, checksum: '', created_at: '' };
const uploaded: Awaited<ReturnType<typeof aiApi.upload>>['data'] = {
  document: { ...document, id: 'uploaded' },
  job: { id: 'job', status: 'QUEUED', provider: 'ollama', model_name: '', privacy_mode: 'LOCAL_ONLY', external_processing_consent: false, progress_stage: '', error_code: '', created_at: '', completed_at: null },
};

function renderWorkspace(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><EverydayAgentPage /></MemoryRouter></QueryClientProvider>);
}
async function selectTask() {
  fireEvent.click(await screen.findByRole('button', { name: 'Use HR Assistant' }));
  fireEvent.change(screen.getByLabelText('2. Choose a task'), { target: { value: 'default-hr-assistant-inspect' } });
}

beforeEach(() => {
  vi.resetAllMocks(); localStorage.clear();
  vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [{ id: 'org', name: 'Synthetic', slug: 'synthetic', profile: {}, created_at: '' }] }));
  vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [{ id: 'm', organization: 'org', user: 1, role: 'STANDARD_USER', is_active: true, created_at: '' }] }));
  vi.mocked(agentApi.provisionDefaults).mockResolvedValue(response({ results: profiles }));
  vi.mocked(agentApi.localProviderStatus).mockResolvedValue(response({ available: false, error: 'MODEL_NOT_FOUND' }));
  vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue(response({ results: [document] }));
  vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [] }));
});

describe('default agent workspace', () => {
  it('shows five shared defaults without registration or credential controls', async () => {
    renderWorkspace();
    for (const name of names) expect(await screen.findByRole('button', { name: `Use ${name}` })).toBeInTheDocument();
    expect(screen.queryByLabelText('Agent credential')).not.toBeInTheDocument();
    expect(screen.queryByText('Open agent management')).not.toBeInTheDocument();
    expect(screen.getByText(/Local AI is unavailable/)).toBeInTheDocument();
    expect(agentApi.provisionDefaults).toHaveBeenCalledWith('org');
  });

  it('guides agent selection and keeps execution disabled until a document and task are selected', async () => {
    renderWorkspace();
    expect(await screen.findByRole('heading', { name: 'Agent Workspace' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Run Agent' })).toBeDisabled();
    await selectTask();
    expect(screen.getByRole('button', { name: 'Use HR Assistant' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Run Agent' })).toBeDisabled();
    fireEvent.change(screen.getByLabelText('1. Choose an uploaded document'), { target: { value: 'doc' } });
    expect(screen.getByRole('button', { name: 'Run Agent' })).toBeEnabled();
    expect(screen.getByRole('heading', { name: 'Your task result will appear here' })).toBeInTheDocument();
    expect(agentApi.executeDefault).not.toHaveBeenCalled();
  });

  it('submits the selected task and document without a browser-held agent secret', async () => {
    vi.mocked(agentApi.executeDefault).mockImplementation(async () => {
      vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [execution] }));
      return response(execution);
    });
    renderWorkspace();
    await selectTask();
    fireEvent.change(screen.getByLabelText('1. Choose an uploaded document'), { target: { value: 'doc' } });
    fireEvent.click(screen.getByRole('button', { name: 'Run Agent' }));
    expect(await screen.findByText(/deterministic result, not an AI-generated summary/)).toBeInTheDocument();
    expect(screen.getByText('Identity and permission checks')).toBeInTheDocument();
    expect(screen.getByText(/Residual risk: 5.*not a guarantee of anonymity/)).toBeInTheDocument();
    expect(agentApi.executeDefault).toHaveBeenCalledWith('org', 'agent-0', 'doc', 'default-hr-assistant-inspect', expect.any(String));
    expect(screen.queryByText('Verified local model response')).not.toBeInTheDocument();
  });

  it('uploads once and submits the returned document id', async () => {
    vi.mocked(aiApi.upload).mockResolvedValue(response(uploaded));
    vi.mocked(agentApi.executeDefault).mockResolvedValue(response({ ...execution, document_id: 'uploaded' }));
    renderWorkspace();
    await selectTask();
    fireEvent.change(screen.getByLabelText('Or attach a new document'), { target: { files: [new File(['test'], 'synthetic.txt', { type: 'text/plain' })] } });
    fireEvent.click(screen.getByRole('button', { name: 'Run Agent' }));
    await waitFor(() => expect(agentApi.executeDefault).toHaveBeenCalledWith('org', 'agent-0', 'uploaded', 'default-hr-assistant-inspect', expect.any(String)));
    expect(aiApi.upload).toHaveBeenCalledTimes(1);
    expect(screen.getByLabelText('Or attach a new document')).toHaveValue('');
  });

  it('shows a real provider failure without inventing a model response', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'FAILED', operation: 'SUMMARIZE', error_code: 'PROVIDER_UNAVAILABLE', summary: {}, messages: [],
    }] }));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*FAILED/ }));
    expect(within(screen.getByRole('article', { name: 'Task result' })).getByText(/local AI model is unavailable or timed out/)).toBeInTheDocument();
    expect(screen.queryByText('Verified local model response')).not.toBeInTheDocument();
  });

  it('does not present the default fail-closed decision as a completed authorization denial', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'AUTHENTICATING', decision: 'DENY', summary: {},
    }] }));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*AUTHENTICATING/ }));
    const protection = within(screen.getByRole('complementary', { name: 'Privacy protection status' }));
    expect(protection.getByText('AUTHENTICATING · Decision pending')).toBeInTheDocument();
    expect(protection.queryByText(/· DENY/)).not.toBeInTheDocument();
    expect(protection.getByText('Identity and permission checks')).toBeInTheDocument();
  });

  it('shows the recorded verification denial as a user-friendly explanation', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'BLOCKED', decision: 'DENY', error_code: 'OUTBOUND_VERIFICATION_FAILED', summary: {},
    }] }));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*BLOCKED/ }));
    const protection = within(screen.getByRole('complementary', { name: 'Privacy protection status' }));
    expect(protection.getByRole('status')).toHaveTextContent('Protection verification failed. Sensitive content may remain, so the gateway did not release this result.');
    expect(protection.getByText('BLOCKED · DENY')).toBeInTheDocument();
    expect(screen.getByText('OUTBOUND_VERIFICATION_FAILED')).toBeInTheDocument();
    expect(screen.queryByText('Verified local model response')).not.toBeInTheDocument();
  });

  it('uses the backend error code to explain a rejected execution request', async () => {
    vi.mocked(agentApi.executeDefault).mockRejectedValue(new AxiosError(
      'Forbidden', 'ERR_BAD_REQUEST', undefined, undefined,
      { ...response({ error_code: 'AGENT_SCOPE_DENIED' }), status: 403 },
    ));
    renderWorkspace();
    await selectTask();
    fireEvent.change(screen.getByLabelText('1. Choose an uploaded document'), { target: { value: 'doc' } });
    fireEvent.click(screen.getByRole('button', { name: 'Run Agent' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This agent is not permitted to perform the selected operation with these inputs.');
    expect(screen.queryByRole('article', { name: 'Task result' })).not.toBeInTheDocument();
  });

  it('explains when policies permit no tasks', async () => {
    vi.mocked(agentApi.provisionDefaults).mockResolvedValue(response({
      results: profiles.map((profile) => ({ ...profile, tasks: [] })),
    }));
    renderWorkspace();
    expect((await screen.findAllByText(/No permitted tasks; ask an administrator to review policies/))).toHaveLength(5);
    expect(screen.getByRole('button', { name: 'Use HR Assistant' })).toBeDisabled();
  });

  it('shows approval status and resumes using the server-managed identity', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'WAITING_FOR_APPROVAL', decision: 'REQUIRE_HUMAN_APPROVAL',
      approval: { id: 'approval', status: 'APPROVED', reviewer_id: 3, reason: 'Reviewed', expires_at: '', decided_at: null },
    }] }));
    vi.mocked(agentApi.defaultAction).mockResolvedValue(response(execution));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*WAITING FOR APPROVAL/ }));
    expect(screen.getByText(/Approval: APPROVED/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Resume approved task' }));
    await waitFor(() => expect(agentApi.defaultAction).toHaveBeenCalledWith('org', 'execution', 'resume'));
  });

  it('opens an exact linked task with the real approval reason and a request-specific action', async () => {
    vi.mocked(agentApi.execution).mockResolvedValue(response({
      ...execution, state: 'WAITING_FOR_APPROVAL', decision: 'REQUIRE_HUMAN_APPROVAL',
      summary: { approval_reasons: ['Privacy risk 90 meets the configured review threshold 75.'] },
      approval: { id: 'linked-approval', status: 'PENDING', reviewer_id: null, reason: '', expires_at: '2099-01-01T00:00:00Z', decided_at: null },
    }));
    renderWorkspace('/workspace?execution=execution');
    expect(await screen.findByRole('heading', { name: 'Human Approval Required' })).toBeInTheDocument();
    expect(agentApi.execution).toHaveBeenCalledWith('execution');
    expect(screen.getByText('Privacy risk 90 meets the configured review threshold 75.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Approval Request' })).toHaveAttribute('href', '/approvals?request=linked-approval');
    expect(screen.queryByRole('button', { name: 'Resume approved task' })).not.toBeInTheDocument();
  });

  it('shows a real rejection reason without offering resume', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'BLOCKED', decision: 'DENY', error_code: 'HUMAN_REVIEW_REJECTED',
      approval: { id: 'rejected-approval', status: 'REJECTED', reviewer_id: 3, reason: 'Rejected because the synthetic request needs revision.', expires_at: '2099-01-01T00:00:00Z', decided_at: '2026-01-01T01:00:00Z' },
    }] }));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*BLOCKED/ }));
    expect(screen.getByRole('heading', { name: 'Request Rejected' })).toBeInTheDocument();
    expect(screen.getByText('Reviewer reason: Rejected because the synthetic request needs revision.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Resume approved task' })).not.toBeInTheDocument();
  });

  it('explains expired approvals and offers a new task instead of allowing resume', async () => {
    vi.mocked(agentApi.defaultExecutions).mockResolvedValue(response({ results: [{
      ...execution, state: 'WAITING_FOR_APPROVAL', decision: 'REQUIRE_HUMAN_APPROVAL',
      approval: { id: 'approval', status: 'APPROVED', reviewer_id: 3, reason: 'Reviewed', expires_at: '2020-01-01T00:00:00Z', decided_at: null },
    }] }));
    renderWorkspace();
    fireEvent.click(await screen.findByRole('button', { name: /HR Assistant.*WAITING FOR APPROVAL/ }));
    expect(screen.getByText(/This approval has expired. Start a new task/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Resume approved task' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Start a new task' }));
    expect(screen.queryByRole('article', { name: 'Task result' })).not.toBeInTheDocument();
    expect(agentApi.defaultAction).not.toHaveBeenCalled();
  });

  it('does not execute an upload after the active organization changes', async () => {
    vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [
      { id: 'org', name: 'Synthetic', slug: 'synthetic', profile: {}, created_at: '' },
      { id: 'other', name: 'Other', slug: 'other', profile: {}, created_at: '' },
    ] }));
    let finishUpload!: (result: Awaited<ReturnType<typeof aiApi.upload>>) => void;
    vi.mocked(aiApi.upload).mockImplementation(() => new Promise((resolve) => { finishUpload = resolve; }));
    renderWorkspace();
    await selectTask();
    fireEvent.change(screen.getByLabelText('Or attach a new document'), { target: { files: [new File(['test'], 'synthetic.txt')] } });
    fireEvent.click(screen.getByRole('button', { name: 'Run Agent' }));
    await waitFor(() => expect(aiApi.upload).toHaveBeenCalledTimes(1));
    setActiveOrganization('other');
    finishUpload(response(uploaded));
    expect(await screen.findByText(/active organization changed/)).toBeInTheDocument();
    expect(agentApi.executeDefault).not.toHaveBeenCalled();
  });

  it('does not provision or request tenant data for a stale saved organization', async () => {
    localStorage.setItem('organizationId', 'stale');
    vi.mocked(enterpriseApi.organizations).mockResolvedValue(response({ results: [] }));
    renderWorkspace();
    expect(await screen.findByText('Start with an organization')).toBeInTheDocument();
    expect(agentApi.provisionDefaults).not.toHaveBeenCalled();
    expect(agentApi.defaultExecutions).not.toHaveBeenCalled();
    expect(aiApi.listOrganizationDocuments).not.toHaveBeenCalled();
  });
});
