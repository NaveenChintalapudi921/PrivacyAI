import { apiClient } from './axios';
import type { AIJob, AIReport, CopilotResponse, ProtectedDocument, ProviderAvailability } from '../../types/ai';

export const aiApi = {
  demoDocuments: (organizationId: string) =>
    apiClient.get<{ results: Array<{ code: string; name: string; file_type: string; document: ProtectedDocument | null }> }>(
      '/ai/demo-documents/', { headers: { 'X-Organization-ID': organizationId } },
    ),
  createDemoDocuments: (organizationId: string) =>
    apiClient.post('/ai/demo-documents/', {}, { headers: { 'X-Organization-ID': organizationId } }),
  health: () => apiClient.get('/ai/health/'),
  availability: (provider?: string) =>
    apiClient.get<ProviderAvailability>(`/ai/providers/availability/${provider ? `?provider=${provider}` : ''}`),
  config: () => apiClient.get('/ai/config/'),
  upload: (file: File, onProgress?: (percent: number) => void, organizationId?: string, department?: string) => {
    const form = new FormData();
    form.append('file', file);
    if (department) form.append('department', department);
    return apiClient.post<{ document: ProtectedDocument; job: AIJob }>('/ai/documents/upload/', form, {
      headers: { 'Content-Type': 'multipart/form-data', ...(organizationId ? { 'X-Organization-ID': organizationId } : {}) },
      onUploadProgress: (event: { loaded: number; total?: number }) => {
        if (event.total && event.total > 0) {
          onProgress?.(Math.min(100, Math.round(event.loaded / event.total * 100)));
        }
      },
    });
  },
  startJob: (documentId: string, privacyMode: string, provider: string, consent: boolean) =>
    apiClient.post<AIJob>('/ai/jobs/', {
      document_id: documentId,
      privacy_mode: privacyMode,
      provider,
      external_processing_consent: consent,
      consent_version: 'v1',
    }),
  listJobs: () => apiClient.get<{ results: AIJob[] }>('/ai/jobs/'),
  listDocuments: () => apiClient.get<{ results: ProtectedDocument[] }>('/ai/documents/'),
  listOrganizationDocuments: (organizationId: string) =>
    apiClient.get<{ results: ProtectedDocument[] }>('/ai/documents/', { headers: { 'X-Organization-ID': organizationId } }),
  updateDepartment: (documentId: string, department: string, organizationId: string) =>
    apiClient.patch<ProtectedDocument>(`/ai/documents/${documentId}/`, { department }, { headers: { 'X-Organization-ID': organizationId } }),
  getJob: (jobId: string) => apiClient.get<AIJob>(`/ai/jobs/${jobId}/`),
  cancelJob: (jobId: string) => apiClient.post<AIJob>(`/ai/jobs/${jobId}/cancel/`, {}),
  report: (jobId: string) => apiClient.get<AIReport>(`/ai/jobs/${jobId}/report/`),
  copilot: (jobId: string, question: string) =>
    apiClient.post<CopilotResponse>(`/ai/jobs/${jobId}/copilot/`, { question }),
  download: (documentId: string, organizationId?: string) =>
    apiClient.get<Blob>(`/ai/documents/${documentId}/download/`, {
      responseType: 'blob',
      ...(organizationId ? { headers: { 'X-Organization-ID': organizationId } } : {}),
    }),
  restore: (documentId: string, placeholder: string) =>
    apiClient.post<{ entity_type: string; restored_value: string }>(
      `/ai/documents/${documentId}/restore/`,
      { placeholder },
    ),
  listProviders: (organizationId: string) =>
    apiClient.get<{ providers: string[]; configured: string; results: LLMProviderConfig[] }>(
      '/ai/providers/', { headers: { 'X-Organization-ID': organizationId } },
    ),
  createProvider: (organizationId: string, payload: LLMProviderInput) =>
    apiClient.post<LLMProviderConfig>('/ai/providers/', payload, { headers: { 'X-Organization-ID': organizationId } }),
  updateProvider: (organizationId: string, providerId: string, payload: Partial<LLMProviderInput>) =>
    apiClient.patch<LLMProviderConfig>(`/ai/providers/${providerId}/`, payload, { headers: { 'X-Organization-ID': organizationId } }),
  deleteProvider: (organizationId: string, providerId: string) =>
    apiClient.delete(`/ai/providers/${providerId}/`, { headers: { 'X-Organization-ID': organizationId } }),
  testProvider: (organizationId: string, providerId: string) =>
    apiClient.post<{ available: boolean; provider: string; model: string; latency_ms: number; error: string | null }>(
      `/ai/providers/${providerId}/test/`, {}, { headers: { 'X-Organization-ID': organizationId } },
    ),
  activateProvider: (organizationId: string, providerId: string, payload: { is_active?: boolean; is_default?: boolean }) =>
    apiClient.post<LLMProviderConfig>(
      `/ai/providers/${providerId}/activate/`, payload, { headers: { 'X-Organization-ID': organizationId } },
    ),
  usageSummary: (organizationId: string) =>
    apiClient.get<{ total_requests: number; total_input_tokens: number; total_output_tokens: number; total_tokens: number; avg_latency_ms: number }>(
      '/ai/usage/summary/', { headers: { 'X-Organization-ID': organizationId } },
    ),
};

export interface LLMProviderConfig {
  id: string;
  organization: string;
  name: string;
  provider_type: 'openai' | 'azure_openai' | 'gemini' | 'claude' | 'ollama' | 'custom';
  base_url: string;
  model: string;
  has_api_key: boolean;
  is_active: boolean;
  is_default: boolean;
  is_local: boolean;
  capabilities: string[];
  timeout_seconds: number;
  max_tokens: number;
  retry_count: number;
  fallback_provider: string | null;
  last_health_status: boolean | null;
  last_health_error: string;
  last_health_checked_at: string | null;
}

export interface LLMProviderInput {
  name: string;
  provider_type: 'openai' | 'azure_openai' | 'gemini' | 'claude' | 'ollama' | 'custom';
  base_url?: string;
  model: string;
  api_key?: string;
  is_active?: boolean;
  is_default?: boolean;
  is_local?: boolean;
  timeout_seconds?: number;
  max_tokens?: number;
  retry_count?: number;
  fallback_provider?: string | null;
}
