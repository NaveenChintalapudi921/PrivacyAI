export type ProviderAvailability = {
  configured_provider: string;
  model_name: string;
  provider_available: boolean;
  classification: 'local' | 'cloud';
  external_processing_enabled: boolean;
  safe_error: string | null;
};

export type ProtectedDocument = {
  id: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  checksum: string;
  department?: string;
  created_at: string;
  job_id?: string;
  job_status?: AIJob['status'];
  risk_level?: string | null;
  verification_status?: string | null;
  report_created_at?: string | null;
  detected_categories?: Record<string, number> | null;
};

export type AIJob = {
  id: string;
  status: 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'CANCELLED' | 'FAILED' | 'REVIEW_REQUIRED';
  provider: string;
  model_name: string;
  privacy_mode: string;
  external_processing_consent: boolean;
  progress_stage: string;
  error_code: string;
  created_at: string;
  completed_at: string | null;
};

export type AIReport = {
  document_id: string;
  job_id: string;
  total_detected_entities: number;
  entity_summary: Record<string, number>;
  risk_score: number;
  risk_level: string;
  risk_band?: string;
  risk_contributors?: Array<{
    code: string;
    entity_type?: string;
    sensitivity_category?: string;
    confidence?: number;
    points: number;
    explanation: string;
  }>;
  findings?: Array<{
    finding_id: string;
    entity_type: string;
    safe_reference: string;
    start_position: number;
    end_position: number;
    confidence: number;
    confidence_class: string;
    sensitivity_category: string;
    detection_method: string;
    explanation: string;
    recommended_protection: string;
    relationships: Array<{
      relationship_id: string;
      relationship_type: string;
      confidence: number;
      evidence: string[];
      inferred: boolean;
      explanation: string;
    }>;
  }>;
  relationships?: Array<{
    relationship_id: string;
    source_finding_id: string;
    target_finding_id: string;
    relationship_type: string;
    confidence: number;
    evidence: string[];
    inferred: boolean;
    explanation: string;
  }>;
  protection_methods: string[];
  protection_decisions?: Array<{
    finding_id: string;
    entity_type: string;
    action: string;
    replacement: string;
  }>;
  verification_status: string;
  remaining_sensitive_entities: string[];
  verification?: {
    verification_explanation?: string;
    failed_checks?: string[];
    recommended_actions?: string[];
    residual_risk_score?: number;
    residual_risk_level?: string;
    residual_risk?: {
      risk_band?: string;
      risk_level?: string;
      risk_contributors?: Array<Record<string, unknown>>;
    };
    reidentification_risk?: {
      score: number;
      level: string;
      explanation: string;
      combinations: Array<Record<string, unknown>>;
      recommended_actions: string[];
    };
    evidence_references?: string[];
  };
  residual_risk_score?: number;
  residual_risk_level?: string;
  reidentification_risk?: {
    score: number;
    level: string;
    explanation: string;
    combinations: Array<Record<string, unknown>>;
    recommended_actions: string[];
  };
  policy_evaluation?: {
    result: string;
    violations: string[];
    explanations: string[];
    recommended_actions: string[];
  };
  release_status?: 'READY' | 'REVIEW_REQUIRED' | 'REJECTED';
  approval?: {
    status: 'PENDING' | 'APPROVED' | 'REJECTED';
    requested_at: string;
    reviewer_id?: string;
    reviewer_role?: string;
    decided_at?: string;
    separation_of_duties_required: boolean;
  };
  restoration_available?: boolean;
  anonymity_guarantee?: boolean;
  recommendations: string[];
  processing_summary: string;
  created_at: string;
};

export type CopilotResponse = {
  response: string;
  mode: 'DETERMINISTIC' | 'LOCAL_MODEL';
  provider: string;
  raw_document_transmitted: boolean;
  sensitive_values_in_prompt: boolean;
};
