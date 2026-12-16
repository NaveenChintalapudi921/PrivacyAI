import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { DocumentLibraryPage } from '@modules/ai/DocumentLibraryPage';
import { DemoDocumentsPage } from '@modules/ai/DemoDocumentsPage';
import { ApprovalsPage } from '@modules/enterprise/ApprovalsPage';
import { ActivityPage } from '@modules/enterprise/ActivityPage';
import { aiApi } from '@services/api/aiApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { agentApi } from '@services/api/agentApi';
import type { ReactNode } from 'react';

vi.mock('@hooks/useAuth', () => ({
  useCurrentUser: () => ({ data: { data: { id: 1 } } }),
  useEffectivePermissions: () => ({ data: { roles: ['ORGANIZATION_ADMIN'], permissions: [] }, isLoading: false, isError: false, refetch: vi.fn() }),
}));
vi.mock('@services/api/aiApi', () => ({ aiApi: { listOrganizationDocuments: vi.fn(), startJob: vi.fn(), download: vi.fn(), demoDocuments: vi.fn(), createDemoDocuments: vi.fn() } }));
vi.mock('@services/api/enterpriseApi', () => ({ enterpriseApi: { memberships: vi.fn(), reviews: vi.fn(), decideReview: vi.fn(), audit: vi.fn() } }));
vi.mock('@services/api/agentApi', () => ({ agentApi: { approvals: vi.fn(), approval: vi.fn(), decide: vi.fn() } }));

const response = (data: unknown) => ({ data }) as never;
const document = {
  id: 'doc', original_filename: 'synthetic-finance.txt', file_type: 'TXT',
  job_id: 'job', job_status: 'COMPLETED', risk_level: 'High', verification_status: 'PASSED',
};
const review = {
  id: 'review', document_id: 'doc', requester_id: '2', risk_level: 'High', risk_score: 80,
  policy_hold_codes: ['HUMAN_REVIEW_REQUIRED'], separation_of_duties_required: true,
  status: 'PENDING',
};

function show(page: ReactNode, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}>{page}</MemoryRouter></QueryClientProvider>);
}

function CurrentPath() {
  const location = useLocation();
  return <output aria-label="Current path">{location.pathname}{location.search}</output>;
}

describe('product workflows', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    localStorage.setItem('organizationId', 'org');
    vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue(response({ results: [document] }));
    vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [
      { user: 1, role: 'PRIVACY_OFFICER', is_active: true },
    ] }));
    vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [review] }));
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [] }));
  });

  it('opens existing authorized document reports without another upload', async () => {
    show(<DocumentLibraryPage />);
    expect(await screen.findByText('synthetic-finance.txt')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View report' })).toHaveAttribute('href', '/ai-processing?job=job');
    expect(aiApi.listOrganizationDocuments).toHaveBeenCalledWith('org');
    fireEvent.change(screen.getByPlaceholderText('Search by filename'), { target: { value: 'absent' } });
    expect(screen.getByText('No matching documents')).toBeInTheDocument();
  });

  it('does not present unprocessed uploads as privacy reports', async () => {
    vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue(response({ results: [{ ...document, verification_status: null }] }));
    show(<DocumentLibraryPage reportsOnly />);
    expect(await screen.findByText('No privacy reports yet')).toBeInTheDocument();
    expect(screen.queryByText('synthetic-finance.txt')).not.toBeInTheDocument();
  });

  it('shows processed documents and enforces server authorization when downloading', async () => {
    vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue(response({ results: [
      { ...document, detected_categories: { EMAIL_ADDRESS: 1 }, report_created_at: '2026-01-01T00:00:00Z' },
      { ...document, id: 'unverified', original_filename: 'unverified.txt', verification_status: 'REVIEW_REQUIRED' },
      { ...document, id: 'queued', original_filename: 'queued.txt', verification_status: null },
    ] }));
    vi.mocked(aiApi.download).mockRejectedValue(new Error('Release blocked'));
    show(<DocumentLibraryPage protectedOnly />);
    expect(await screen.findByText('EMAIL_ADDRESS')).toBeInTheDocument();
    expect(screen.getByText('unverified.txt')).toBeInTheDocument();
    expect(screen.queryByText('queued.txt')).not.toBeInTheDocument();
    const buttons = screen.getAllByRole('button', { name: 'Download protected file' });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(aiApi.download).toHaveBeenCalledWith('doc', 'org'));
    expect(await screen.findByText(/could not be downloaded/)).toBeInTheDocument();
  });

  it('starts analysis for an existing queued document and opens its Studio job', async () => {
    vi.mocked(aiApi.listOrganizationDocuments).mockResolvedValue(response({ results: [
      { ...document, job_status: 'QUEUED', verification_status: null, risk_level: null },
    ] }));
    vi.mocked(aiApi.startJob).mockResolvedValue(response({ id: 'existing-job' }));
    show(<><DocumentLibraryPage /><CurrentPath /></>);
    fireEvent.click(await screen.findByRole('button', { name: 'Analyze document' }));
    await waitFor(() => expect(screen.getByLabelText('Current path')).toHaveTextContent('/ai-processing?job=existing-job'));
    expect(aiApi.startJob).toHaveBeenCalledWith('doc', 'LOCAL_ONLY', 'ollama', false);
  });

  it('requires a decision reason and records a real document review request', async () => {
    vi.mocked(enterpriseApi.decideReview).mockResolvedValue(response({}));
    show(<ApprovalsPage />);
    expect(await screen.findByRole('button', { name: 'Approve Request' })).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Reviewed verified protection.' } });
    fireEvent.click(screen.getByRole('button', { name: 'Approve Request' }));
    await waitFor(() => expect(enterpriseApi.decideReview).toHaveBeenCalledWith('review', 'APPROVED', 'Reviewed verified protection.'));
  });

  it('prevents prohibited self-approval in both review queues', async () => {
    vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [{ ...review, requester_id: '1' }] }));
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [{
      id: 'execution', state: 'WAITING_FOR_APPROVAL', document_id: 'agent-doc', requested_by_id: 1,
      summary: {}, approval: { id: 'agent-review', status: 'PENDING', expires_at: '2099-01-01T00:00:00Z' },
    }] }));
    show(<ApprovalsPage />);
    await screen.findByText('Agent task approval');
    expect(screen.queryByRole('button', { name: 'Approve Request' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reject Request' })).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.getAllByText('You cannot review your own request')).toHaveLength(2);
    expect(enterpriseApi.decideReview).not.toHaveBeenCalled();
    expect(agentApi.decide).not.toHaveBeenCalled();
  });

  it.each(['APPROVED', 'REJECTED'] as const)('records an independent reviewer decision: %s', async (decision) => {
    vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [] }));
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [{
      id: 'execution', state: 'WAITING_FOR_APPROVAL', document_id: 'agent-doc', requested_by_id: 2,
      summary: {}, approval: { id: 'agent-review', status: 'PENDING', expires_at: '2099-01-01T00:00:00Z' },
    }] }));
    vi.mocked(agentApi.decide).mockResolvedValue(response({}));
    show(<ApprovalsPage />);
    const reason = await screen.findByRole('textbox', { name: 'Decision reason (at least 8 characters)' });
    expect(reason).toBeEnabled();
    fireEvent.change(reason, { target: { value: 'Reviewed the protected document.' } });
    expect(reason).toHaveValue('Reviewed the protected document.');
    fireEvent.click(screen.getByRole('button', { name: decision === 'APPROVED' ? 'Approve Request' : 'Reject Request' }));
    await waitFor(() => expect(agentApi.decide).toHaveBeenCalledWith('agent-review', decision, 'Reviewed the protected document.'));
  });

  it('replaces an expired decision form with recovery guidance and filters out locked requests', async () => {
    vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [] }));
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [{
      id: 'execution', state: 'WAITING_FOR_APPROVAL', document_id: 'agent-doc', requested_by_id: 1,
      summary: {}, approval: { id: 'agent-review', status: 'PENDING', expires_at: '2020-01-01T00:00:00Z' },
    }] }));
    show(<ApprovalsPage />);
    expect(await screen.findByText('This approval has expired and cannot be granted.')).toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve Request' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reject Request' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Return to Agent Workspace' })).toHaveAttribute('href', '/workspace');
    fireEvent.click(screen.getByRole('button', { name: 'Ready for your review (0)' }));
    expect(screen.getByText('No requests you can decide')).toBeInTheDocument();
    expect(agentApi.decide).not.toHaveBeenCalled();
  });

  it('removes decision actions at expiry without waiting for changed API data', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-15T08:00:00Z'));
    try {
      vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [] }));
      vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [{
        id: 'execution', state: 'WAITING_FOR_APPROVAL', document_id: 'agent-doc', requested_by_id: 2,
        summary: {}, approval: { id: 'agent-review', status: 'PENDING', expires_at: '2026-12-15T08:00:01Z' },
      }] }));
      const view = show(<ApprovalsPage />);
      await act(async () => { await vi.advanceTimersByTimeAsync(50); });
      await act(async () => { await vi.advanceTimersByTimeAsync(50); });
      fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Reviewed the protected document.' } });
      expect(screen.getByRole('button', { name: 'Approve Request' })).toBeEnabled();
      await act(async () => { await vi.advanceTimersByTimeAsync(900); });
      expect(screen.getByText('This approval has expired and cannot be granted.')).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Approve Request' })).not.toBeInTheDocument();
      expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Ready for your review (0)' })).toBeInTheDocument();
      expect(agentApi.decide).not.toHaveBeenCalled();
      view.unmount();
    } finally {
      vi.useRealTimers();
    }
  });

  it('lets ordinary members read their own agent requests but not document reviewer queues', async () => {
    vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [{ user: 1, is_active: true, role: 'STANDARD_USER' }] }));
    show(<ApprovalsPage />);
    expect(await screen.findByText('Reviews are handled by your privacy team')).toBeInTheDocument();
    expect(agentApi.approvals).toHaveBeenCalledOnce();
    expect(enterpriseApi.reviews).not.toHaveBeenCalled();
  });

  it('opens the exact backend request for its requester without enabling review actions', async () => {
    vi.mocked(enterpriseApi.memberships).mockResolvedValue(response({ results: [{ user: 1, is_active: true, role: 'STANDARD_USER' }] }));
    const request = {
      id: 'execution', state: 'WAITING_FOR_APPROVAL', document_id: 'doc', requested_by_id: 1,
      requester_name: 'Synthetic requester', agent_name: 'HR Assistant', document_name: 'synthetic-hr.txt',
      organization_name: 'Synthetic demo', operation: 'INSPECT', created_at: '2026-01-01T00:00:00Z',
      summary: { approval_reasons: ['Agent policy requires independent human approval.'] },
      approval: { id: 'linked-request', status: 'PENDING', expires_at: '2099-01-01T00:00:00Z' },
    };
    vi.mocked(agentApi.approval).mockResolvedValue(response(request));
    show(<ApprovalsPage />, '/approvals?request=linked-request');
    expect(await screen.findByText('synthetic-hr.txt')).toBeInTheDocument();
    expect(agentApi.approval).toHaveBeenCalledWith('linked-request');
    expect(screen.getByText('HR Assistant')).toBeInTheDocument();
    expect(screen.getByText('Agent policy requires independent human approval.')).toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve Request' })).not.toBeInTheDocument();
  });

  it('keeps approved, rejected and expired agent requests available in separate history filters', async () => {
    vi.mocked(enterpriseApi.reviews).mockResolvedValue(response({ results: [] }));
    const request = { document_id: 'doc', requested_by_id: 2, summary: {}, state: 'WAITING_FOR_APPROVAL' };
    vi.mocked(agentApi.approvals).mockResolvedValue(response({ results: [
      { ...request, id: 'approved', approval: { id: 'a', status: 'APPROVED', reason: 'Approved synthetic review', expires_at: '2099-01-01T00:00:00Z' } },
      { ...request, id: 'rejected', state: 'BLOCKED', approval: { id: 'b', status: 'REJECTED', reason: 'Rejected synthetic review', expires_at: '2099-01-01T00:00:00Z' } },
      { ...request, id: 'expired', approval: { id: 'c', status: 'PENDING', expires_at: '2020-01-01T00:00:00Z' } },
    ] }));
    show(<ApprovalsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approved' }));
    expect(screen.getByText('Reviewer reason: Approved synthetic review')).toBeInTheDocument();
    expect(screen.queryByText('Reviewer reason: Rejected synthetic review')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Rejected' }));
    expect(screen.getByText('Reviewer reason: Rejected synthetic review')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Expired' }));
    expect(screen.getByText('This approval has expired and cannot be granted.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve Request' })).not.toBeInTheDocument();
  });

  it('creates demo documents only after an explicit action and displays returned authorized records', async () => {
    vi.mocked(aiApi.demoDocuments).mockResolvedValue(response({ results: [
      { code: 'hr', name: 'demo-hr-employee.txt', file_type: 'TXT', document: null },
    ] }));
    vi.mocked(aiApi.createDemoDocuments).mockImplementation(async () => {
      vi.mocked(aiApi.demoDocuments).mockResolvedValue(response({ results: [
        { code: 'hr', name: 'demo-hr-employee.txt', file_type: 'TXT', document },
      ] }));
      return response({});
    });
    show(<DemoDocumentsPage />);
    expect(await screen.findByText('Not created for your account', { exact: false })).toBeInTheDocument();
    expect(aiApi.createDemoDocuments).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Create or verify my demo documents' }));
    expect(await screen.findByText('Uploaded to your private document library', { exact: false })).toBeInTheDocument();
    expect(aiApi.createDemoDocuments).toHaveBeenCalledWith('org');
  });

  it('does not claim successful demo setup when storage fails', async () => {
    vi.mocked(aiApi.demoDocuments).mockResolvedValue(response({ results: [] }));
    vi.mocked(aiApi.createDemoDocuments).mockRejectedValue(new Error('Synthetic storage outage'));
    show(<DemoDocumentsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Create or verify my demo documents' }));
    expect(await screen.findByText(/Demo documents could not be verified/)).toBeInTheDocument();
    expect(screen.queryByText(/^Synthetic documents were verified/)).not.toBeInTheDocument();
  });

  it('shows backend-recorded activity and supports filtering', async () => {
    vi.mocked(enterpriseApi.audit).mockResolvedValue(response({ results: [{
      id: 'event', event_type: 'AGENT_EXECUTION_STOPPED', result: 'DENY',
      resource_reference: 'agent-execution:synthetic', timestamp: '2026-01-01T00:00:00Z',
    }] }));
    show(<ActivityPage />);
    expect(await screen.findByText('agent execution stopped')).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText('Search events or results'), { target: { value: 'approval' } });
    expect(screen.getByText('No matching activity')).toBeInTheDocument();
  });
});
