import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { EnterpriseWorkspacePage } from '@modules/enterprise/EnterpriseWorkspacePage';
import { enterpriseApi } from '@services/api/enterpriseApi';

vi.mock('@services/api/enterpriseApi', () => ({
  enterpriseApi: {
    organizations: vi.fn().mockResolvedValue({
      data: { results: [{ id: 'synthetic-org', name: 'Synthetic Org', slug: 'synthetic-org', profile: {}, created_at: '' }] },
    }),
    createOrganization: vi.fn(),
    dashboard: vi.fn().mockResolvedValue({ data: {
      total_documents: 2,
      jobs_processed: 2,
      sensitive_entities: 3,
      high_risk_documents: 1,
      active_incidents: 1,
      policy_violations: 0,
      verification_failures: 0,
      risk_trends: [],
    } }),
    analytics: vi.fn().mockResolvedValue({ data: {
      total_documents: 2,
      processed_documents: 2,
      successful_protections: 2,
      failed_jobs: 0,
      awaiting_approval: 0,
      selected_analyses: 2,
      sensitive_entities: 3,
      risk_distribution: { HIGH: 1, LOW: 1 },
      entity_distribution: { EMAIL: 2, PHONE: 1 },
      entity_category_distribution: { personal: 3 },
      verification_distribution: { PASSED: 2 },
      verification_failures: 0,
      risk_trends: [],
      processing_trends: [{ status: 'COMPLETED', count: 2 }],
      policy_violations: 0,
      active_incidents: 1,
      incident_severity_distribution: { MEDIUM: 1 },
      filters_applied: {},
      privacy_note: 'Aggregated metadata only.',
    } }),
    exportAnalytics: vi.fn(),
    copilot: vi.fn(),
    memberships: vi.fn().mockResolvedValue({ data: { results: [
      { id: 'membership-1', organization: 'synthetic-org', user: 'user-1', role: 'ORGANIZATION_ADMIN', is_active: true, created_at: '' },
    ] } }),
    updateMembership: vi.fn(),
    removeMembership: vi.fn(),
    policies: vi.fn().mockResolvedValue({ data: { results: [] } }),
    createPolicy: vi.fn(),
    evaluatePolicy: vi.fn(),
    simulatePolicy: vi.fn(),
    incidents: vi.fn().mockResolvedValue({ data: { results: [] } }),
    createIncident: vi.fn(),
    audit: vi.fn().mockResolvedValue({ data: { results: [] } }),
    exportAudit: vi.fn(),
    verifyAudit: vi.fn().mockResolvedValue({ data: { verified: true, tampered_record_ids: [] } }),
    reviews: vi.fn().mockResolvedValue({ data: { results: [] } }),
    decideReview: vi.fn(),
    compliance: vi.fn().mockResolvedValue({ data: { frameworks: [], evidence: [] } }),
    invitations: vi.fn().mockResolvedValue({ data: { results: [] } }),
    createInvitation: vi.fn(),
    acceptInvitation: vi.fn(),
    revokeInvitation: vi.fn(),
  },
}));

vi.mock('@services/api/endpoints', () => ({
  authAPI: {
    getCurrentUser: vi.fn().mockResolvedValue({ data: { id: 'user-1' } }),
  },
}));

function renderWorkspace() {
  return render(React.createElement(MemoryRouter, null, React.createElement(EnterpriseWorkspacePage)));
}

describe('enterprise workspace', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    vi.mocked(enterpriseApi.organizations).mockResolvedValue({
      data: { results: [{ id: 'synthetic-org', name: 'Synthetic Org', slug: 'synthetic-org', profile: {}, created_at: '' }] },
    } as never);
    vi.mocked(enterpriseApi.dashboard).mockResolvedValue({ data: {
      total_documents: 2,
      jobs_processed: 2,
      sensitive_entities: 3,
      high_risk_documents: 1,
      active_incidents: 1,
      policy_violations: 0,
      verification_failures: 0,
      risk_trends: [],
    } } as never);
    vi.mocked(enterpriseApi.analytics).mockResolvedValue({ data: {
      total_documents: 2,
      processed_documents: 2,
      successful_protections: 2,
      failed_jobs: 0,
      awaiting_approval: 0,
      selected_analyses: 2,
      sensitive_entities: 3,
      risk_distribution: { HIGH: 1, LOW: 1 },
      entity_distribution: { EMAIL: 2, PHONE: 1 },
      entity_category_distribution: { personal: 3 },
      verification_distribution: { PASSED: 2 },
      verification_failures: 0,
      risk_trends: [],
      processing_trends: [{ status: 'COMPLETED', count: 2 }],
      policy_violations: 0,
      active_incidents: 1,
      incident_severity_distribution: { MEDIUM: 1 },
      filters_applied: {},
      privacy_note: 'Aggregated metadata only.',
    } } as never);
    vi.mocked(enterpriseApi.memberships).mockResolvedValue({ data: { results: [
      { id: 'membership-1', organization: 'synthetic-org', user: 'user-1', role: 'ORGANIZATION_ADMIN', is_active: true, created_at: '' },
    ] } } as never);
    vi.mocked(enterpriseApi.reviews).mockResolvedValue({ data: { results: [] } } as never);
  });

  it('renders actual dashboard values and functional enterprise tabs', async () => {
    renderWorkspace();
    expect(await screen.findByText('Enterprise Privacy Management')).toBeInTheDocument();
    expect(screen.getByText('Sensitive entities')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByText('No risk analysis data matches these filters.')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Active organization' })).toHaveValue('synthetic-org');
  });

  it('shows a useful organization empty state without disabled workspace controls', async () => {
    vi.mocked(enterpriseApi.organizations).mockResolvedValueOnce({ data: { results: [] } } as never);
    renderWorkspace();
    expect(await screen.findByText('Build your governance workspace')).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Active organization' })).not.toBeInTheDocument();
    expect(screen.queryByRole('tablist')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Create organization' }));
    expect(screen.getByLabelText('Organization name')).toBeInTheDocument();
    expect(screen.getByLabelText('URL slug')).toBeInTheDocument();
  });

  it('requires confirmation before removing another organization member', async () => {
    vi.mocked(enterpriseApi.memberships).mockResolvedValueOnce({ data: { results: [
      { id: 'membership-1', organization: 'synthetic-org', user: 'user-1', role: 'ORGANIZATION_ADMIN', is_active: true, created_at: '' },
      { id: 'membership-2', organization: 'synthetic-org', user: 'user-2', role: 'STANDARD_USER', is_active: true, created_at: '' },
    ] } } as never);
    vi.mocked(enterpriseApi.removeMembership).mockResolvedValueOnce({ data: {} } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Members' }));
    expect(screen.getByRole('table', { name: 'Organization members' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Remove$/ }));
    expect(screen.getByRole('dialog', { name: 'Remove organization member?' })).toBeInTheDocument();
    expect(enterpriseApi.removeMembership).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /^Remove member$/ }));
    await waitFor(() => expect(enterpriseApi.removeMembership).toHaveBeenCalledWith('synthetic-org', 'membership-2'));
    expect(await screen.findByText('Organization membership removed.')).toBeInTheDocument();
  });

  it('lets a user without an organization accept an invitation', async () => {
    const organization = {
      id: 'synthetic-org',
      name: 'Synthetic Org',
      slug: 'synthetic-org',
      profile: {},
      created_at: '',
    };
    vi.mocked(enterpriseApi.organizations)
      .mockResolvedValueOnce({ data: { results: [] } } as never)
      .mockResolvedValueOnce({ data: { results: [organization] } } as never);
    vi.mocked(enterpriseApi.acceptInvitation).mockResolvedValue({
      data: { organization: 'synthetic-org' },
    } as never);

    renderWorkspace();
    expect(await screen.findByRole('heading', { name: 'Accept an organization invitation' })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('One-time invitation token'), {
      target: { value: 'synthetic-invitation-token' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Accept invitation' }));

    await waitFor(() => expect(enterpriseApi.acceptInvitation).toHaveBeenCalledWith(
      'synthetic-invitation-token',
    ));
    expect(await screen.findByText('Invitation accepted. You now have access to the organization.')).toBeInTheDocument();
  });

  it('loads the organization review queue and records an explicit release decision', async () => {
    const pendingReview = {
      id: 'review-1',
      job_id: 'job-1',
      document_id: 'document-1',
      requester_id: 'requester-1',
      status: 'PENDING' as const,
      requested_at: '2026-01-01T10:00:00Z',
      risk_score: 82,
      risk_level: 'HIGH',
      verification_status: 'PASSED',
      entity_summary: { EMAIL: 1 },
      policy_hold_codes: ['HUMAN_REVIEW_REQUIRED'],
      policy_version: 2,
      separation_of_duties_required: true,
      reviewer_id: null,
      reviewer_role: null,
      decided_at: null,
      decision_reason: '',
    };
    vi.mocked(enterpriseApi.reviews).mockResolvedValue({
      data: { results: [pendingReview] },
    } as never);
    vi.mocked(enterpriseApi.decideReview).mockResolvedValue({
      data: {
        ...pendingReview,
        status: 'APPROVED',
        reviewer_id: 'user-1',
        reviewer_role: 'ORGANIZATION_ADMIN',
        decided_at: '2026-01-01T10:05:00Z',
      },
    } as never);

    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Reviews' }));
    expect(await screen.findByText('Release request · job job-1')).toBeInTheDocument();
    expect(screen.getByText(/Review holds: HUMAN_REVIEW_REQUIRED/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Approve release' }));

    await waitFor(() => expect(enterpriseApi.decideReview).toHaveBeenCalledWith(
      'review-1',
      'APPROVED',
      '',
    ));
    expect(await screen.findByText(/Last decision: APPROVED by reviewer user-1 at/)).toBeInTheDocument();
    expect(screen.getByText('No eligible document releases are awaiting review for this organization.')).toBeInTheDocument();
  });

  it('prevents a requester from self-approving when separation of duties is required', async () => {
    vi.mocked(enterpriseApi.reviews).mockResolvedValue({
      data: { results: [{
        id: 'review-self',
        job_id: 'job-self',
        document_id: 'document-self',
        requester_id: 'user-1',
        status: 'PENDING',
        requested_at: '2026-01-01T10:00:00Z',
        risk_score: 80,
        risk_level: 'HIGH',
        verification_status: 'PASSED',
        entity_summary: {},
        policy_hold_codes: ['HUMAN_REVIEW_REQUIRED'],
        policy_version: 1,
        separation_of_duties_required: true,
        reviewer_id: null,
        reviewer_role: null,
        decided_at: null,
        decision_reason: '',
      }] },
    } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Reviews' }));
    expect(await screen.findByText(/requester cannot approve this request/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Approve release' })).toBeDisabled();
  });

  it('configures human review and separation of duties in policy rules', async () => {
    vi.mocked(enterpriseApi.createPolicy).mockResolvedValue({
      data: {
        id: 'review-policy',
        name: 'Review policy',
        description: '',
        rules: {},
        active: true,
        version: 1,
        created_at: '',
        updated_at: '',
      },
    } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Policies' }));
    fireEvent.change(screen.getByLabelText('Policy name'), { target: { value: 'Review policy' } });
    fireEvent.click(screen.getByLabelText('Require a different reviewer from the document requester'));
    fireEvent.click(screen.getByRole('button', { name: 'Create policy' }));
    await waitFor(() => expect(enterpriseApi.createPolicy).toHaveBeenCalledWith(
      'Review policy',
      '',
      expect.objectContaining({
        require_human_review: true,
        require_separation_of_duties: true,
      }),
    ));
  });

  it('creates a policy and simulates it using visible synthetic inputs', async () => {
    vi.mocked(enterpriseApi.createPolicy).mockResolvedValue({
      data: {
        id: 'policy-1',
        name: 'Local policy',
        description: '',
        rules: { require_local_only: true },
        active: true,
        version: 1,
        created_at: '',
        updated_at: '',
      },
    } as never);
    vi.mocked(enterpriseApi.simulatePolicy).mockResolvedValue({
      data: {
        result: 'COMPLIANT',
        violations: [],
        explanations: ['The supplied snapshot satisfies the configured policy rules.'],
        conflicts: [],
        policy_id: 'policy-1',
        policy_version: 1,
        simulation: true,
      },
    } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Policies' }));
    fireEvent.change(screen.getByLabelText('Policy name'), { target: { value: 'Local policy' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create policy' }));
    expect(enterpriseApi.createPolicy).toHaveBeenCalled();
    expect(await screen.findByRole('heading', { name: 'Local policy' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Simulate policy' }));
    await waitFor(() => expect(enterpriseApi.simulatePolicy).toHaveBeenCalledWith('policy-1', {
      risk_score: 0,
      privacy_mode: 'LOCAL_ONLY',
      verification_status: 'PENDING',
    }));
    expect(await screen.findByText('Simulation result:')).toBeInTheDocument();
    expect(await screen.findByText('Policy "Local policy" simulated using the displayed synthetic inputs.')).toBeInTheDocument();
  });

  it('applies tenant analytics filters and labels the copilot as deterministic', async () => {
    vi.mocked(enterpriseApi.analytics)
      .mockResolvedValueOnce({ data: {
        total_documents: 2,
        processed_documents: 2,
        successful_protections: 2,
        failed_jobs: 0,
        awaiting_approval: 0,
        selected_analyses: 2,
        sensitive_entities: 3,
        risk_distribution: { HIGH: 1 },
        entity_distribution: { EMAIL: 3 },
        entity_category_distribution: { personal: 3 },
        verification_distribution: { PASSED: 2 },
        verification_failures: 0,
        risk_trends: [],
        processing_trends: [],
        policy_violations: 0,
        active_incidents: 0,
        incident_severity_distribution: {},
        filters_applied: {},
        privacy_note: 'Aggregated metadata only.',
      } } as never)
      .mockResolvedValueOnce({ data: {
        total_documents: 1,
        processed_documents: 1,
        successful_protections: 1,
        failed_jobs: 0,
        awaiting_approval: 0,
        selected_analyses: 1,
        sensitive_entities: 1,
        risk_distribution: { HIGH: 1 },
        entity_distribution: { EMAIL: 1 },
        entity_category_distribution: { personal: 1 },
        verification_distribution: { PASSED: 1 },
        verification_failures: 0,
        risk_trends: [],
        processing_trends: [],
        policy_violations: 0,
        active_incidents: 0,
        incident_severity_distribution: {},
        filters_applied: { risk_level: 'HIGH' },
        privacy_note: 'Aggregated metadata only.',
      } } as never);
    vi.mocked(enterpriseApi.copilot).mockResolvedValue({
      data: {
        response: 'The selected organization data contains 1 document.',
        mode: 'DETERMINISTIC',
        provider: 'none',
        raw_document_transmitted: false,
        sensitive_values_in_prompt: false,
      },
    } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.change(screen.getByLabelText('Analytics risk level'), { target: { value: 'HIGH' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }));
    await waitFor(() => expect(enterpriseApi.analytics).toHaveBeenLastCalledWith({ risk_level: 'HIGH' }));
    fireEvent.change(screen.getByLabelText('Ask enterprise privacy copilot'), {
      target: { value: 'Summarize privacy risks' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
    expect(await screen.findByText(/The selected organization data contains 1 document/i)).toBeInTheDocument();
    expect(enterpriseApi.copilot).toHaveBeenCalledWith('Summarize privacy risks');
  });

  it('shows role-based read-only behavior and exposes audit filtering', async () => {
    vi.mocked(enterpriseApi.memberships).mockResolvedValue({ data: { results: [
      { id: 'membership-1', organization: 'synthetic-org', user: 'user-1', role: 'READ_ONLY_AUDITOR', is_active: true, created_at: '' },
    ] } } as never);
    renderWorkspace();
    await screen.findByText('Enterprise Privacy Management');
    fireEvent.click(screen.getByRole('tab', { name: 'Policies' }));
    expect(screen.getByText(/Your role can view policies but cannot create or evaluate them/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Create policy' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Audit Logs' }));
    expect(screen.getByLabelText('Event type')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Export CSV' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Incidents' }));
    expect(screen.queryByRole('button', { name: 'Create incident' })).not.toBeInTheDocument();
    expect(screen.getByText('Your role is read-only for incident creation and investigation changes.')).toBeInTheDocument();
  });
});
