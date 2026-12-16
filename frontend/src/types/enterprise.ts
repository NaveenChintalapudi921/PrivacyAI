export type Organization = {
  id: string;
  name: string;
  slug: string;
  profile: Record<string, unknown>;
  created_at: string;
};

export type OrganizationRole =
  | 'ORGANIZATION_ADMIN'
  | 'PRIVACY_OFFICER'
  | 'SECURITY_ANALYST'
  | 'STANDARD_USER'
  | 'READ_ONLY_AUDITOR';

export type Membership = {
  id: string;
  organization: string;
  user: string | number;
  user_email?: string;
  user_name?: string;
  department?: string;
  role: OrganizationRole;
  is_active: boolean;
  created_at: string;
};

export type OrganizationInvitation = {
  id: string;
  invited_email: string;
  role: OrganizationRole;
  status: 'PENDING' | 'ACCEPTED' | 'REVOKED' | 'EXPIRED';
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
};

export type PrivacyPolicy = {
  id: string;
  name: string;
  description: string;
  rules: Record<string, unknown>;
  active: boolean;
  version: number;
  created_at: string;
  updated_at: string;
};

export type PrivacyIncident = {
  id: string;
  title: string;
  description: string;
  severity: string;
  status: string;
  created_at: string;
};

export type AuditRecord = {
  id: string;
  event_type: string;
  result: string;
  timestamp: string;
  resource_reference: string;
};

export type PolicyEvaluation = {
  result: 'COMPLIANT' | 'VIOLATION';
  violations: string[];
  policy_id: string;
  policy_version: number;
  simulation?: boolean;
  explanations?: string[];
  conflicts?: Array<{ code: string; explanation: string }>;
};

export type EnterpriseAnalytics = {
  total_documents: number;
  processed_documents: number;
  successful_protections: number;
  failed_jobs: number;
  awaiting_approval: number;
  selected_analyses: number;
  sensitive_entities: number;
  risk_distribution: Record<string, number>;
  entity_distribution: Record<string, number>;
  entity_category_distribution: Record<string, number>;
  verification_distribution: Record<string, number>;
  verification_failures: number;
  risk_trends: Array<{ date: string; average_risk: number; maximum_risk: number; documents: number }>;
  processing_trends: Array<{ status: string; count: number }>;
  policy_violations: number;
  active_incidents: number;
  incident_severity_distribution: Record<string, number>;
  filters_applied: Record<string, string | null>;
  privacy_note: string;
};

export type CopilotResponse = {
  response: string;
  mode: 'DETERMINISTIC';
  provider: 'none';
  raw_document_transmitted: false;
  sensitive_values_in_prompt: false;
};

export type DocumentReview = {
  id: string;
  job_id: string;
  document_id: string;
  requester_id: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  requested_at: string;
  risk_score: number;
  risk_level: string;
  verification_status: string;
  entity_summary: Record<string, number>;
  policy_hold_codes: string[];
  policy_version: number | null;
  separation_of_duties_required: boolean;
  reviewer_id: string | null;
  reviewer_role: OrganizationRole | null;
  decided_at: string | null;
  decision_reason: string;
};
