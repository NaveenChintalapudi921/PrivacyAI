import { apiClient } from './axios';
import type {
  AuditRecord,
  CopilotResponse,
  DocumentReview,
  EnterpriseAnalytics,
  Membership,
  Organization,
  OrganizationInvitation,
  OrganizationRole,
  PolicyEvaluation,
  PrivacyIncident,
  PrivacyPolicy,
} from '../../types/enterprise';

type AuditFilters = {
  event_type?: string;
  start?: string;
  end?: string;
};

export type AnalyticsFilters = {
  start?: string;
  end?: string;
  risk_level?: string;
  verification_status?: string;
  processing_status?: string;
  entity_category?: string;
};

function queryString(values: object) {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (typeof value === 'string' && value) params.set(key, value);
  });
  const query = params.toString();
  return query ? `?${query}` : '';
}

export const enterpriseApi = {
  dashboard: () => apiClient.get('/enterprise/dashboard/'),
  analytics: (filters: AnalyticsFilters = {}) =>
    apiClient.get<EnterpriseAnalytics>(`/enterprise/analytics/${queryString(filters)}`),
  exportAnalytics: (filters: AnalyticsFilters = {}) =>
    apiClient.get<Blob>(`/enterprise/analytics/${queryString({ ...filters, export: 'csv' })}`, { responseType: 'blob' }),
  copilot: (question: string) =>
    apiClient.post<CopilotResponse>('/enterprise/copilot/', { question }),
  organizations: () => apiClient.get<{ results: Organization[] }>('/enterprise/organizations/'),
  createOrganization: (name: string, slug: string) =>
    apiClient.post<Organization>('/enterprise/organizations/', { name, slug, profile: {} }),
  memberships: (organizationId: string) =>
    apiClient.get<{ results: Membership[] }>(`/enterprise/organizations/${organizationId}/memberships/`),
  updateMembership: (organizationId: string, membershipId: string, role: OrganizationRole) =>
    apiClient.patch<Membership>(
      `/enterprise/organizations/${organizationId}/memberships/${membershipId}/`,
      { role },
    ),
  removeMembership: (organizationId: string, membershipId: string) =>
    apiClient.delete(`/enterprise/organizations/${organizationId}/memberships/${membershipId}/`),
  policies: () => apiClient.get<{ results: PrivacyPolicy[] }>('/enterprise/policies/'),
  createPolicy: (name: string, description: string, rules: Record<string, unknown>) =>
    apiClient.post<PrivacyPolicy>('/enterprise/policies/', { name, description, rules }),
  evaluatePolicy: (id: string, snapshot: Record<string, unknown>) =>
    apiClient.post<PolicyEvaluation>(`/enterprise/policies/${id}/evaluate/`, snapshot),
  simulatePolicy: (id: string, snapshot: Record<string, unknown>) =>
    apiClient.post<PolicyEvaluation>(`/enterprise/policies/${id}/simulate/`, snapshot),
  incidents: () => apiClient.get<{ results: PrivacyIncident[] }>('/enterprise/incidents/'),
  createIncident: (title: string, severity: string, description: string) =>
    apiClient.post<PrivacyIncident>('/enterprise/incidents/', { title, severity, description, evidence_references: [] }),
  audit: (filters: AuditFilters = {}) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    const query = params.toString();
    return apiClient.get<{ results: AuditRecord[] }>(`/enterprise/audit/${query ? `?${query}` : ''}`);
  },
  exportAudit: (filters: AuditFilters = {}) => {
    const query = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value) query.set(key, value);
    });
    query.set('export', 'csv');
    return apiClient.get<Blob>(`/enterprise/audit/?${query.toString()}`, { responseType: 'blob' });
  },
  verifyAudit: () => apiClient.get<{ verified: boolean; tampered_record_ids: string[] }>('/enterprise/audit/verify/'),
  reviews: (status?: 'all') => apiClient.get<{ results: DocumentReview[] }>(`/enterprise/reviews/${status ? '?status=all' : ''}`),
  decideReview: (id: string, decision: 'APPROVED' | 'REJECTED', reason = '') =>
    apiClient.post<DocumentReview>(`/enterprise/reviews/${id}/decision/`, { decision, reason }),
  compliance: () => apiClient.get<{ frameworks: Array<Record<string, unknown>>; evidence: Array<Record<string, unknown>> }>('/enterprise/compliance/'),
  invitations: () => apiClient.get<{ results: OrganizationInvitation[] }>('/enterprise/invitations/'),
  createInvitation: (invitedEmail: string, role: OrganizationRole) =>
    apiClient.post<{ invitation: OrganizationInvitation; accept_token: string }>(
      '/enterprise/invitations/',
      { invited_email: invitedEmail, role },
    ),
  acceptInvitation: (token: string) =>
    apiClient.post<Membership>('/enterprise/invitations/accept/', { token }),
  revokeInvitation: (id: string) =>
    apiClient.post<OrganizationInvitation>(`/enterprise/invitations/${id}/revoke/`, {}),
  collections: () => apiClient.get<{ results: Array<Record<string, unknown>> }>('/enterprise/documents/collections/'),
};
