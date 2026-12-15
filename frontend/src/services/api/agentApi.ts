import { apiClient } from './axios';
import type {
  AgentAuditRecord, AgentConfiguration, AgentExecution, AgentPolicy,
  AgentPolicyConfiguration, DefaultProfile, ExecuteAgentRequest, GatewayOverview, RegisteredAgent, SupportedAgentTask,
} from '../../types/agents';

const credentialHeader = (credential: string) => ({ headers: { 'X-Agent-Credential': credential } });

export const agentApi = {
  overview: () => apiClient.get<GatewayOverview>('/privacy-gateway/overview/'),
  tasks: () => apiClient.get<{ results: SupportedAgentTask[] }>('/privacy-gateway/tasks/'),
  agents: () => apiClient.get<{ results: RegisteredAgent[] }>('/agents/'),
  register: (data: AgentConfiguration) =>
    apiClient.post<{ agent: RegisteredAgent; credential: string }>('/agents/', data),
  update: (id: string, data: Partial<AgentConfiguration> & { status?: RegisteredAgent['status'] }) =>
    apiClient.patch<RegisteredAgent>(`/agents/${id}/`, data),
  disable: (id: string) => apiClient.post<{ agent: RegisteredAgent }>(`/agents/${id}/disable/`, {}),
  rotate: (id: string) =>
    apiClient.post<{ agent: RegisteredAgent; credential?: string }>(`/agents/${id}/rotate-credential/`, {}),
  provisionDefaults: (organizationId: string) =>
    apiClient.post<{ results: DefaultProfile[] }>('/default-agents/', {}, { headers: { 'X-Organization-ID': organizationId } }),
  localProviderStatus: (organizationId: string) =>
    apiClient.get<{ available: boolean; error: string | null }>('/privacy-gateway/provider-status/', { headers: { 'X-Organization-ID': organizationId } }),
  defaultExecutions: (organizationId: string) =>
    apiClient.get<{ results: AgentExecution[] }>('/agent-executions/', { headers: { 'X-Organization-ID': organizationId } }),
  executeDefault: (organizationId: string, agentId: string, documentIdOrIds: string | string[], taskId: string, idempotencyKey: string) => {
    const docPayload = Array.isArray(documentIdOrIds)
      ? (documentIdOrIds.length > 1 ? { document_ids: documentIdOrIds } : { document_id: documentIdOrIds[0] })
      : { document_id: documentIdOrIds };
    return apiClient.post<AgentExecution>(`/default-agents/${agentId}/execute/`, {
      ...docPayload, task_id: taskId, idempotency_key: idempotencyKey,
    }, { headers: { 'X-Organization-ID': organizationId } });
  },
  defaultAction: (organizationId: string, executionId: string, action: 'cancel' | 'resume' | 'retry') =>
    apiClient.post<AgentExecution>(`/default-executions/${executionId}/${action}/`, {}, { headers: { 'X-Organization-ID': organizationId } }),
  policies: () => apiClient.get<{ results: AgentPolicy[] }>('/agent-policies/'),
  createPolicy: (data: AgentPolicyConfiguration) => apiClient.post<AgentPolicy>('/agent-policies/', data),
  updatePolicy: (id: string, data: AgentPolicyConfiguration) =>
    apiClient.patch<AgentPolicy>(`/agent-policies/${id}/`, data),
  executions: () => apiClient.get<{ results: AgentExecution[] }>('/agent-executions/'),
  execution: (id: string) => apiClient.get<AgentExecution>(`/agent-executions/${id}/`),
  execute: (data: ExecuteAgentRequest, credential: string) =>
    apiClient.post<AgentExecution>(`/agents/${data.agent_id}/execute/`, data, credentialHeader(credential)),
  action: (id: string, action: 'cancel' | 'resume' | 'retry', credential: string) =>
    apiClient.post<AgentExecution>(`/agent-executions/${id}/${action}/`, {}, credentialHeader(credential)),
  approvals: () => apiClient.get<{ results: AgentExecution[] }>('/agent-approvals/'),
  approval: (id: string) => apiClient.get<AgentExecution>(`/agent-approvals/${id}/`),
  decide: (id: string, decision: 'APPROVED' | 'REJECTED', reason: string) =>
    apiClient.post<AgentExecution>(`/agent-approvals/${id}/decision/`, { decision, reason }),
  audit: () => apiClient.get<{ results: AgentAuditRecord[] }>('/agent-audit/'),
};
