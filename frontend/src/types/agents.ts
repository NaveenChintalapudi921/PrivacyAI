export type AgentConfiguration = {
  name: string;
  description: string;
  agent_type: 'PRIVACY_ASSISTANT' | 'COMPLIANCE_ASSISTANT';
  trust_level: 'RESTRICTED' | 'TRUSTED';
  allowed_operations: string[];
  allowed_classifications: string[];
  allowed_sources: string[];
  allowed_providers: string[];
  permitted_purposes: string[];
  allowed_fields: string[];
  rate_limit: number;
};

export type RegisteredAgent = AgentConfiguration & {
  id: string;
  default_code?: string | null;
  organization: string;
  owner: string | number;
  status: 'ACTIVE' | 'DISABLED' | 'SUSPENDED' | 'REQUIRES_REVIEW';
  created_at: string;
  last_execution_at: string | null;
};

export type AgentPolicyConfiguration = {
  name: string;
  permitted_purposes: string[];
  allowed_providers: string[];
  allowed_classifications: string[];
  allowed_fields: string[];
  protection_action: string;
  risk_threshold: number;
  require_approval: boolean;
  max_document_age_days: number;
  response_retention_minutes: number;
};
export type AgentPolicy = AgentPolicyConfiguration & { id: string; organization: string };

export type AgentExecution = {
  id: string;
  organization_id: string;
  agent_id: string;
  document_id: string | null;
  document_ids?: string[];
  requested_by_id: string | number;
  operation: string;
  purpose: string;
  default_task_id?: string;
  agent_name?: string;
  document_name?: string;
  requester_name?: string;
  organization_name?: string;
  provider: string;
  privacy_mode: string;
  state: string;
  decision: string;
  error_code: string;
  response_text: string;
  response_expires_at: string | null;
  step_count: number;
  retry_count: number;
  created_at: string;
  completed_at: string | null;
  summary: {
    classification?: string;
    finding_count?: number;
    risk?: { risk_score: number; reasoning: string; contextual_points: Record<string, number> };
    findings?: Array<{ entity_type: string; confidence: number; safe_reference: string; explanation: string }>;
    verification_status?: string;
    residual_risk_score?: number;
    response_verification?: string;
    protection_actions?: string[];
    policy_evaluation?: { result: string; explanations: string[]; violations: string[] };
    approval_reasons?: string[];
    sources?: ExecutionSource[];
  };
  messages: Array<{
    id: string; sequence: number; sender_agent_id: string; receiver_agent_id: string;
    task_type: string; input_reference: string; output_reference: string;
    status: string; timestamp: string; evidence_references: string[];
  }>;
  approval: {
    id: string; status: string; expires_at: string;
    reviewer_id: string | number | null; reason: string; decided_at: string | null;
  } | null;
};

export type GatewayOverview = {
  mode: string; external_forwarding: string; registered_agents: number; active_agents: number;
  executions: number; blocked_requests: number; pending_approvals: number;
  privacy_violations: number; allowed: number; protected: number; failed: number;
  execution_limitations: string;
};

export type AgentAuditRecord = {
  id: string; event_type: string; resource_reference: string; result: string;
  timestamp: string; integrity_hash: string;
};

export type ExecutionSource = {
  document_id: string;
  title: string;
  department?: string;
};

export type ExecuteAgentRequest = {
  agent_id: string; document_id?: string; document_ids?: string[]; operation: string; purpose: string;
  provider: 'ollama'; privacy_mode: 'LOCAL_ONLY'; fields: string[]; idempotency_key: string; task?: string;
};

export type SupportedAgentTask = { task: string; operation: string; purpose: string };

export type DefaultTask = {
  id: string; name: string; description: string; operation: string; purpose: string;
  provider_requirement: 'none' | 'ollama'; required_inputs: string[]; document_types: string[];
  required_permissions: string[]; privacy_requirements: string[]; output_format: string;
};
export type DefaultProfile = { code: string; agent: RegisteredAgent; tasks: DefaultTask[] };
