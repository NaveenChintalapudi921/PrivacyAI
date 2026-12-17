import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { ArrowRight, ArrowUp, Bot, Briefcase, Check, ChevronDown, Clock3, FileCheck2, FileText, Headphones, History, Landmark, Paperclip, Pin, Play, Scale, ShieldCheck, UploadCloud, type LucideIcon } from 'lucide-react';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { Button } from '@components/ui/button';
import { EmptyState } from '@components/shared/EmptyState';
import { ErrorState } from '@components/shared/ErrorState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { WorkspaceChat, type WorkspaceMessage } from './workspace/WorkspaceChat';
import { useCurrentUser, useEffectivePermissions } from '@hooks/useAuth';
import { agentApi } from '@services/api/agentApi';
import { aiApi } from '@services/api/aiApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { setActiveOrganization, useActiveOrganization } from '@services/organization';
import type { AgentExecution } from '../../types/agents';

const icons: Record<string, LucideIcon> = {
  'default-hr-assistant': Briefcase, 'default-customer-support': Headphones,
  'default-finance-assistant': Landmark, 'default-legal-document': Scale,
  'default-privacy-guardian': ShieldCheck,
};
const finished = ['COMPLETED', 'BLOCKED', 'FAILED', 'CANCELLED'];
const stepNames: Record<string, string> = {
  AUTHENTICATE_AUTHORIZE: 'Identity and permission checks',
  DETECT_CLASSIFY_RISK: 'Sensitive data inspection', ASSESS_RISK: 'Privacy risk assessment',
  EVALUATE_POLICY: 'Policy evaluation', PROTECT: 'Data protection',
  VERIFY_OUTBOUND: 'Protected data verification', FORWARD: 'Local model processing',
  FINALIZE: 'Execution recorded',
};
const denialReasons: Record<string, string> = {
  AGENT_AUTHENTICATION_FAILED: 'The agent identity could not be verified. Ask an organization administrator to check its status and credential.',
  AGENT_IDENTITY_REVOKED: 'The agent was disabled or its identity changed. Choose an active agent and start a new task.',
  USER_AUTHORIZATION_DENIED: 'Your active organization membership does not permit this operation.',
  ORGANIZATION_ACCESS_DENIED: 'You do not have the required active membership in this organization.',
  DEPARTMENT_ACCESS_DENIED: 'Your department membership does not permit access to this agent or document.',
  AGENT_EMPTY_ALLOWED_DEPARTMENTS: 'This agent has no permitted department access.',
  AGENT_DEPARTMENT_DENIED: 'This agent cannot access the selected department.',
  AGENT_UNASSIGNED_DOCUMENT_DENIED: 'This document has not been assigned to a department.',
  UNASSIGNED_DOCUMENT_DENIED: 'This document has not been assigned to a department.',
  PERMISSION_DENIED: 'You do not have permission to perform this operation.',
  AGENT_OPERATION_DENIED: 'This agent is not permitted to perform the requested operation.',
  AGENT_CLASSIFICATION_DENIED: 'This agent is not permitted to process the document classification.',
  AGENT_PROVIDER_DENIED: 'This agent is not permitted to use the selected AI provider.',
  AGENT_PURPOSE_DENIED: 'This agent is not permitted for the requested purpose.',
  RESOURCE_ACCESS_DENIED: 'This document is not accessible to you in the active organization.',
  DOCUMENT_NOT_FOUND: 'This document is not accessible to you in the active organization.',
  DOCUMENT_REFERENCE_INVALID: 'The original private file could not be found or its reference is invalid. Upload the document again; legacy local files require an administrator-approved migration.',
  STORAGE_UNAVAILABLE: 'Private document storage could not be reached or is not configured correctly. No document was released.',
  AGENT_SCOPE_DENIED: 'This agent is not permitted to perform the selected operation with these inputs.',
  DEFAULT_TASK_UNSUPPORTED: 'The selected task is not supported by this agent. Choose one of its available tasks.',
  AGENT_POLICY_UNAVAILABLE: 'No agent policy is configured for this organization. Ask an authorized administrator to review its policies.',
  AGENT_POLICY_DENIED: 'The organization agent policy does not permit this request.',
  ENTERPRISE_POLICY_DENIED: 'An organization privacy policy blocks this request. Review the policy with your privacy team.',
  CLASSIFICATION_DENIED: 'This agent is not permitted to process the document classification.',
  OUTBOUND_VERIFICATION_FAILED: 'Protection verification failed. Sensitive content may remain, so the gateway did not release this result.',
  RESPONSE_VERIFICATION_FAILED: 'The model response failed privacy verification and was not released.',
};

function executionDecision(execution: AgentExecution) {
  return execution.decision === 'DENY' && !execution.error_code &&
    !finished.includes(execution.state) && execution.state !== 'WAITING_FOR_APPROVAL'
    ? 'Decision pending'
    : execution.decision.replace(/_/g, ' ');
}

function describeError(error: unknown) {
  if (isAxiosError<{ error_code?: unknown }>(error)) {
    const code = error.response?.data?.error_code;
    if (typeof code === 'string' && denialReasons[code]) return denialReasons[code];
    if (error.response?.status === 403) return 'This action is not permitted for your organization membership.';
    if (error.response?.status === 404) return 'The selected agent or document is not available in this organization.';
    if (error.response?.status === 409) return 'The request conflicts with existing setup or task state. Contact an administrator if this persists.';
    if (error.response?.status === 429) return 'Too many requests. Wait a moment and try again.';
    if (error.response?.status === 400) return 'The gateway rejected this task. Choose an available task and try again.';
    if (!error.response) return 'The backend could not be reached. Check the connection and try again.';
  }
  return 'The request could not be completed. No unverified result was released.';
}

function formatInspectSummary(execution: AgentExecution): string {
  const s = execution.summary as Record<string, unknown> | undefined;
  const risk = (s?.risk as Record<string, unknown> | undefined) || {};
  const categories = Array.isArray(risk.identified_risks) ? (risk.identified_risks as string[]) : [];
  const actions = Array.isArray(s?.protection_actions) ? (s.protection_actions as string[]) : [];
  const lines = [
    `Privacy Inspection Report (${execution.decision.replace(/_/g, ' ')})`,
    `• Risk Level: ${risk.risk_level ?? 'Unknown'} (Score: ${risk.risk_score ?? 'N/A'}/100)`,
    `• Classification: ${String(s?.classification ?? 'N/A')}`,
    `• Findings Detected: ${String(s?.finding_count ?? 0)}${categories.length ? ` (${categories.join(', ')})` : ''}`,
    `• Protection Actions: ${actions.length ? actions.join(', ') : 'None'}`,
    `• Outbound Verification: ${String(s?.verification_status ?? 'N/A')} | Residual Risk: ${String(s?.residual_risk_score ?? 'N/A')}`,
  ];
  if (execution.approval?.status) {
    lines.push(`• Approval: ${execution.approval.status}`);
  }
  return lines.join('\n');
}

function executionMessage(execution: AgentExecution) {
  if (execution.error_code === 'PROVIDER_UNAVAILABLE' || execution.error_code === 'PROVIDER_TIMEOUT') return 'The local AI model is unavailable or timed out. No cloud provider was used. Try an inspection task.';
  if (denialReasons[execution.error_code]) return denialReasons[execution.error_code];
  if (execution.state === 'WAITING_FOR_APPROVAL') {
    if (execution.approval?.expires_at && Date.parse(execution.approval.expires_at) <= Date.now()) return 'This approval has expired. Start a new task and ask a different authorized reviewer to review the new request.';
    if (execution.approval?.status === 'APPROVED') return 'An independent reviewer approved this task. Resume it to rerun the gateway checks and continue processing.';
    return 'A different authorized reviewer must approve this request before you can resume it.';
  }
  if (execution.state === 'BLOCKED') return 'The gateway blocked this request. Review the policy and security details below.';
  if (execution.state === 'FAILED') return 'The task failed; no unverified model response was released.';
  if (execution.state === 'CANCELLED') return 'This task was cancelled.';
  if (execution.state === 'COMPLETED' && execution.operation === 'INSPECT') return 'Privacy inspection finished. This is a deterministic result, not an AI-generated summary.';
  if (execution.state === 'COMPLETED') return 'The gateway completed this local AI task.';
  return 'The gateway is processing this task. Only recorded steps appear below.';
}

function statusStyle(state: string) {
  if (state === 'COMPLETED') return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200';
  if (state === 'BLOCKED' || state === 'FAILED') return 'border-rose-500/30 bg-rose-500/10 text-rose-200';
  if (state === 'WAITING_FOR_APPROVAL') return 'border-amber-500/30 bg-amber-500/10 text-amber-200';
  return 'border-slate-600 bg-slate-700/40 text-slate-200';
}

export function EverydayAgentPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const linkedExecutionId = searchParams.get('execution');
  const queryClient = useQueryClient();
  const user = useCurrentUser();
  const organizations = useQuery({ queryKey: ['workspaceOrganizations'], queryFn: enterpriseApi.organizations });
  const organizationId = useActiveOrganization();
  const [agentId, setAgentId] = useState('');
  const [documentId, setDocumentId] = useState('');
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const submittingRef = useRef(false);
  const [taskId, setTaskId] = useState('');
  const [executionId, setExecutionId] = useState('');
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setAgentId(''); setDocumentId(''); setSelectedDocumentIds([]); setFile(null); setTaskId('');
    setExecutionId(''); setError(''); setRequestKey(crypto.randomUUID());
  }, [organizationId]);
  useEffect(() => {
    if (!file && fileInput.current) fileInput.current.value = '';
  }, [file]);
  useEffect(() => {
    if (!organizations.data) return;
    const available = organizations.data.data.results;
    if (!available.some((org) => org.id === organizationId)) {
      setActiveOrganization(available[0]?.id || '');
    }
  }, [organizations.data, organizationId]);

  const validOrganization = !!organizations.data?.data.results.some((org) => org.id === organizationId);
  const profiles = useQuery({
    queryKey: ['defaultAgents', organizationId], queryFn: () => agentApi.provisionDefaults(organizationId),
    enabled: validOrganization, retry: false, refetchOnWindowFocus: false, staleTime: 30_000,
  });
  const documents = useQuery({
    queryKey: ['workspaceDocuments', organizationId], queryFn: () => aiApi.listOrganizationDocuments(organizationId), enabled: validOrganization,
  });
  const executions = useQuery({
    queryKey: ['workspaceExecutions', organizationId], queryFn: () => agentApi.defaultExecutions(organizationId),
    enabled: validOrganization, refetchInterval: 5000,
  });
  const provider = useQuery({
    queryKey: ['gatewayProvider', organizationId], queryFn: () => agentApi.localProviderStatus(organizationId),
    enabled: validOrganization, retry: false, staleTime: 60_000,
  });
  const effectivePerms = useEffectivePermissions(validOrganization && !!user.data?.data.id);
  const linkedExecution = useQuery({
    queryKey: ['workspaceExecution', organizationId, linkedExecutionId],
    queryFn: () => agentApi.execution(linkedExecutionId!),
    enabled: validOrganization && !!linkedExecutionId, refetchInterval: 5000, retry: false,
  });
  const [rightPanelOpen, setRightPanelOpen] = useState(true);
  const [queryText, setQueryText] = useState('');
  const [agentPopupOpen, setAgentPopupOpen] = useState(false);
  const [attachPopupOpen, setAttachPopupOpen] = useState(false);
  const [selectedDepartment, setSelectedDepartment] = useState('');
  const [updatingDepartment, setUpdatingDepartment] = useState(false);
  const [conversation, setConversation] = useState<WorkspaceMessage[]>([]);
  const role = effectivePerms.data?.roles?.[0];
  const canManage = role && ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'SECURITY_ANALYST', 'READ_ONLY_AUDITOR'].includes(role);
  const profile = profiles.data?.data.results.find((item) => item.agent.id === agentId);
  const availableDepartments = Array.from(
    new Set(
      (profiles.data?.data.results || [])
        .flatMap((item) => ((item.agent as { allowed_departments?: string[] }).allowed_departments || []))
        .map((d) => d.trim().toLowerCase())
        .filter(Boolean),
    ),
  );
  const selectedDocumentRecord = documents.data?.data.results.find(
    (doc) => doc.id === (selectedDocumentIds[0] || documentId),
  );
  const task = profile?.tasks.find((item) => item.id === taskId);
  const detail = linkedExecution.data?.data;
  const executionItems = detail
    ? [...(executions.data?.data.results || []).filter((item) => item.id !== detail.id), detail]
    : executions.data?.data.results || [];
  const myExecutions = executionItems.filter((item) => String(item.requested_by_id) === String(user.data?.data.id) && item.default_task_id);
  useEffect(() => {
    if (detail && String(detail.requested_by_id) === String(user.data?.data.id) && detail.default_task_id) setExecutionId(detail.id);
  }, [detail, user.data?.data.id]);
  const execution = myExecutions.find((item) => item.id === executionId);
  const approvalExpired = !!execution?.approval?.expires_at && Date.parse(execution.approval.expires_at) <= Date.now();
  const errorQuery = [profiles, documents, executions].find((item) => item.isError);
  const providerLabel = provider.data ? (provider.data.data.available ? 'Local AI available' : 'Local AI unavailable') : 'Local AI status unavailable';

  useEffect(() => {
    if (!execution) return;
    const terminal = ['COMPLETED', 'FAILED', 'REJECTED', 'BLOCKED', 'CANCELLED'].includes(execution.state);
    const isError = ['FAILED', 'REJECTED', 'BLOCKED'].includes(execution.state);
    setConversation((prev) =>
      prev.map((m) =>
        m.executionId === execution.id
          ? {
              ...m,
              status: isError ? 'error' : terminal ? 'done' : 'loading',
              content:
                (execution.state === 'COMPLETED' && execution.response_text) ||
                (execution.state === 'COMPLETED' && execution.operation === 'INSPECT' && execution.summary
                  ? formatInspectSummary(execution)
                  : '') ||
                execution.summary?.risk?.reasoning ||
                (execution.state === 'WAITING_FOR_APPROVAL'
                  ? 'Waiting for authorized human approval before releasing output.'
                  : execution.state === 'BLOCKED' && execution.approval?.status === 'REJECTED'
                    ? 'Request was rejected by an authorized reviewer.'
                    : `Execution state: ${execution.state}`),
              approval: execution.approval
                ? {
                    id: execution.approval.id,
                    status: execution.approval.status,
                    expiresAt: execution.approval.expires_at,
                    canDecide:
                      (effectivePerms.data?.permissions ?? []).includes('agent.approve') &&
                      String(execution.requested_by_id) !== String(user.data?.data.id),
                  }
                : m.approval,
            }
          : m,
      ),
    );
  }, [execution, effectivePerms.data?.permissions, user.data?.data.id]);

  const resetTask = () => {
    setSearchParams({});
    setDocumentId(''); setFile(null); setTaskId(''); setExecutionId(''); setError('');
    setRequestKey(crypto.randomUUID());
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    if (!profile || profile.agent.status !== 'ACTIVE' || !task || (!documentId && selectedDocumentIds.length === 0 && !file) || busy) return;
    const userPrompt = queryText.trim() || task.name;
    const assistantMsgId = crypto.randomUUID();
    const nowIso = new Date().toLocaleTimeString();
    setConversation((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: 'user', content: userPrompt, timestamp: nowIso },
      { id: assistantMsgId, role: 'assistant', content: '', agentName: profile.agent.name, status: 'loading', timestamp: nowIso },
    ]);
    setQueryText('');
    setBusy(true); setError('');
    try {
      let selectedDocument = documentId;
      let effectiveSelectedIds = selectedDocumentIds;
      if (file) {
        const allowedDepts = ((profile.agent as { allowed_departments?: string[] }).allowed_departments || []).filter((d: string) => Boolean(d && d.trim()));
        const uploadDept = selectedDepartment || (allowedDepts.length === 1 ? allowedDepts[0] : undefined);
        const upload = await aiApi.upload(file, undefined, organizationId, uploadDept);
        if (localStorage.getItem('organizationId') !== organizationId) {
          setError('The active organization changed. Select the document and task again.');
          return;
        }
        selectedDocument = upload.data.document.id;
        effectiveSelectedIds = [selectedDocument];
        setDocumentId(selectedDocument);
        setSelectedDocumentIds([selectedDocument]);
        setFile(null);
        await queryClient.invalidateQueries({ queryKey: ['workspaceDocuments', organizationId] });
      }
      if (localStorage.getItem('organizationId') !== organizationId) {
        setError('The active organization changed. Select the document and task again.');
        return;
      }
      const docTarget = effectiveSelectedIds.length > 1
        ? effectiveSelectedIds
        : (effectiveSelectedIds[0] || selectedDocument);
      const result = await agentApi.executeDefault(organizationId, profile.agent.id, docTarget, task.id, requestKey);
      if (localStorage.getItem('organizationId') !== organizationId) {
        setError('The active organization changed. Check the original organization for the task result.');
        return;
      }
      setExecutionId(result.data.id);
      setRequestKey(crypto.randomUUID());
      setConversation((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                status: ['PENDING', 'QUEUED', 'PROCESSING'].includes(result.data.state) ? 'loading' : 'done',
                executionId: result.data.id,
                content: result.data.summary?.risk?.reasoning || `Execution state: ${result.data.state}`,
                approval: result.data.approval
                  ? {
                      id: result.data.approval.id,
                      status: result.data.approval.status,
                      expiresAt: result.data.approval.expires_at,
                      canDecide:
                        (effectivePerms.data?.permissions ?? []).includes('agent.approve') &&
                        String(result.data.requested_by_id) !== String(user.data?.data.id),
                    }
                  : undefined,
              }
            : m,
        ),
      );
      await queryClient.invalidateQueries({ queryKey: ['workspaceExecutions', organizationId] });
    } catch (caught) {
      const msg = describeError(caught);
      setError(msg);
      setConversation((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                status: 'error',
                content: msg,
                unassignedDocumentId: msg.includes('not been assigned to a department') ? (selectedDocumentIds[0] || documentId) : undefined,
              }
            : m,
        ),
      );
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };
  const action = async (kind: 'cancel' | 'resume') => {
    if (!execution) return;
    setBusy(true); setError('');
    try {
      await agentApi.defaultAction(organizationId, execution.id, kind);
      await queryClient.invalidateQueries({ queryKey: ['workspaceExecutions', organizationId] });
      await queryClient.invalidateQueries({ queryKey: ['workspaceExecution', organizationId] });
    } catch (caught) {
      setError(describeError(caught));
    } finally {
      submittingRef.current = false;
      setBusy(false);
    }
  };

  if (organizations.isLoading) return <PageContainer><LoadingSpinner text="Loading your workspace..." /></PageContainer>;
  if (organizations.isError) return <PageContainer><ErrorState message="Organizations could not be loaded." retry={() => void organizations.refetch()} /></PageContainer>;
  if (!organizations.data?.data.results.length) return <PageContainer><PageHeader title="Your AI agents are ready to help." subtitle="Start with an organization to use protected document tasks." /><div className="page-content"><EmptyState title="Start with an organization" description="Create an organization or accept an invitation to use scoped agents and documents." /><Link className="text-emerald-300" to="/enterprise?tab=Members">Create or join an organization</Link></div></PageContainer>;

  const isHomeState = (!execution && !linkedExecutionId) || conversation.length > 0;
  const displayName = user.data?.data?.first_name || user.data?.data?.username || user.data?.data?.email;

  if (isHomeState) {
    return (
      <PageContainer>
        <div className="mx-auto flex min-h-[calc(100vh-88px)] max-w-3xl flex-col justify-center px-4 py-10 sm:px-6">
          <div className="mb-8 text-center">
            <div className="mx-auto mb-4 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
              <ShieldCheck aria-hidden="true" className="h-3.5 w-3.5" />
              <span>PrivacyShield AI · Local-First Governance</span>
            </div>
            <h1 className="sr-only">Agent Workspace</h1>
            <h3 className="sr-only">Your task result will appear here</h3>
            <h2 className="text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50 sm:text-4xl">
              {displayName ? `Hello, ${displayName}` : 'How can your privacy agents help?'}
            </h2>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Choose an authorized department agent, attach a document, and run a policy-checked task.
            </p>
          </div>

          {error && <div role="alert" className="mb-4 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm leading-6 text-red-700 dark:text-red-200">{error}</div>}
          {errorQuery && <ErrorState title="Workspace data unavailable" message={describeError(errorQuery.error)} retry={() => void errorQuery.refetch()} />}

          <WorkspaceChat
            messages={conversation}
            availableDepartments={availableDepartments}
            onRetry={() => setError('')}
            onAssignDepartment={async (docId, dept) => {
              await aiApi.updateDepartment(docId, dept, organizationId);
              await queryClient.invalidateQueries({ queryKey: ['workspaceDocuments', organizationId] });
              setConversation((prev) =>
                prev.map((m) =>
                  m.unassignedDocumentId === docId
                    ? { ...m, status: 'done', unassignedDocumentId: undefined, content: `Department assigned to ${dept.toUpperCase()}. You can now re-run your task.` }
                    : m,
                ),
              );
            }}
            onDecideApproval={async (approvalId, decision, reason) => {
              await agentApi.decide(approvalId, decision, reason);
              setConversation((prev) =>
                prev.map((m) =>
                  m.approval?.id === approvalId
                    ? { ...m, approval: { ...m.approval, status: decision, canDecide: false } }
                    : m,
                ),
              );
              await Promise.all([
                queryClient.invalidateQueries({ queryKey: ['workspaceExecutions', organizationId] }),
                queryClient.invalidateQueries({ queryKey: ['agentApprovals', organizationId] }),
              ]);
            }}
          />

          {/* Single Intelligent Search Bar Composer */}
          <form onSubmit={(event) => void submit(event)} className="relative rounded-2xl border border-emerald-300/80 bg-white p-3 shadow-sm transition-shadow focus-within:border-emerald-500 focus-within:ring-2 focus-within:ring-emerald-500/20 dark:border-slate-700 dark:bg-slate-800 sm:p-4">
            <input
              type="text"
              value={queryText}
              onChange={(event) => setQueryText(event.target.value)}
              placeholder="Search, ask or describe what you want to do..."
              aria-label="Describe what you want to do"
              className="w-full border-0 bg-transparent px-2 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-0 dark:text-slate-100 dark:placeholder:text-slate-500"
            />

            {selectedDocumentIds.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5 px-2" aria-label="Selected documents">
                {selectedDocumentIds.map((id) => {
                  const doc = documents.data?.data.results.find((d) => d.id === id);
                  return (
                    <span key={id} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                      <span>{doc?.original_filename || id}</span>
                      <button type="button" aria-label={`Remove ${doc?.original_filename || id}`} className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white" onClick={() => { const next = selectedDocumentIds.filter((item) => item !== id); setSelectedDocumentIds(next); if (documentId === id) setDocumentId(next[0] || ''); }}>×</button>
                    </span>
                  );
                })}
              </div>
            )}

            {file && (
              <div className="mt-2 flex items-center gap-2 px-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-200">
                  <span>{file.name}</span>
                  <button type="button" aria-label={`Remove ${file.name}`} onClick={() => setFile(null)}>×</button>
                </span>
              </div>
            )}

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 dark:border-slate-700/70">
              {/* LEFT: Agent Selector Popup Trigger + Task Selector */}
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <button
                    type="button"
                    aria-expanded={agentPopupOpen}
                    aria-haspopup="listbox"
                    onClick={() => { setAgentPopupOpen((prev) => !prev); setAttachPopupOpen(false); }}
                    className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-700/60"
                  >
                    <Pin aria-hidden="true" className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                    <span>{profile ? profile.agent.name : 'Select agent'}</span>
                    <ChevronDown aria-hidden="true" className="h-3.5 w-3.5 text-slate-400" />
                  </button>

                  <div role="listbox" aria-label="Authorized agents" className={agentPopupOpen ? 'absolute left-0 top-full z-30 mt-2 w-80 max-w-[calc(100vw-32px)] rounded-xl border border-slate-200 bg-white p-2 shadow-lg dark:border-slate-700 dark:bg-slate-800' : 'sr-only'}>
                    {profiles.isLoading && <LoadingSpinner text="Preparing your agents..." />}
                    <div className="space-y-1">
                      {profiles.data?.data.results.map((item) => {
                        const Icon = icons[item.code] || Bot;
                        const active = item.agent.status === 'ACTIVE';
                        const selected = agentId === item.agent.id;
                        return (
                          <button
                            key={item.agent.id}
                            type="button"
                            aria-label={`Use ${item.agent.name}`}
                            aria-pressed={selected}
                            disabled={!active || !item.tasks.length || busy}
                            onClick={() => { resetTask(); setAgentId(item.agent.id); setAgentPopupOpen(false); }}
                            className={`flex w-full items-start gap-2.5 rounded-lg p-2.5 text-left transition-colors ${selected ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-200' : 'text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-700/50'} disabled:opacity-50`}
                          >
                            <Icon aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-xs font-semibold">{item.agent.name}</span>
                                {selected && <Check aria-hidden="true" className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-300" />}
                              </div>
                              <p className="mt-0.5 text-[11px] leading-4 text-slate-500 dark:text-slate-400">{item.agent.description}</p>
                              {!item.tasks.length && <span className="sr-only">No permitted tasks; ask an administrator to review policies</span>}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>

                <label htmlFor="agent-task-choice" className="sr-only">2. Choose a task</label>
                <select
                  id="agent-task-choice"
                  aria-label="2. Choose a task"
                  className="rounded-lg border-0 bg-transparent px-2 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus:ring-0 dark:text-slate-200 dark:hover:bg-slate-700/60 disabled:opacity-50"
                  value={taskId}
                  disabled={!profile || busy}
                  onChange={(event) => { setTaskId(event.target.value); setRequestKey(crypto.randomUUID()); }}
                >
                  <option value="">Select task</option>
                  {profile?.tasks.map((choice) => <option key={choice.id} value={choice.id}>{choice.name}</option>)}
                </select>
              </div>

              {/* RIGHT: Document Attachment Menu + Submit */}
              <div className="flex items-center gap-2">
                <div className="relative">
                  <button
                    type="button"
                    aria-label="Attach documents"
                    aria-expanded={attachPopupOpen}
                    onClick={() => { setAttachPopupOpen((prev) => !prev); setAgentPopupOpen(false); }}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-700/60 dark:hover:text-slate-100"
                  >
                    <Paperclip aria-hidden="true" className="h-4 w-4" />
                  </button>

                  <div className={attachPopupOpen ? 'absolute right-0 top-full z-30 mt-2 w-72 max-w-[calc(100vw-32px)] space-y-3 rounded-xl border border-slate-200 bg-white p-3 shadow-lg dark:border-slate-700 dark:bg-slate-800' : 'sr-only'}>
                    <div>
                      <label htmlFor="agent-document" className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">1. Choose an uploaded document</label>
                      <select id="agent-document" aria-label="1. Choose an uploaded document" className="block w-full rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs dark:border-slate-700 dark:bg-slate-900/60 disabled:opacity-50" disabled={!profile || busy} value={documentId} onChange={(event) => { const val = event.target.value; setDocumentId(val); if (val && !selectedDocumentIds.includes(val)) setSelectedDocumentIds((prev) => [...prev, val]); setFile(null); setRequestKey(crypto.randomUUID()); setAttachPopupOpen(false); }}>
                        <option value="">Select a private document</option>
                        {documents.data?.data.results.map((document) => <option key={document.id} value={document.id}>{document.original_filename} · {document.file_type}</option>)}
                      </select>
                    </div>
                    <div className="border-t border-slate-100 pt-2 dark:border-slate-700">
                      <label htmlFor="agent-upload" className="inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:bg-slate-900/40 dark:text-slate-200">
                        <UploadCloud aria-hidden="true" className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                        <span>Upload from device</span>
                      </label>
                      <input id="agent-upload" aria-label="Or attach a new document" ref={fileInput} type="file" accept=".txt,.pdf,.docx,.csv" className="sr-only" disabled={!profile || busy} onChange={(event) => { setFile(event.target.files?.[0] || null); setDocumentId(''); setRequestKey(crypto.randomUUID()); setAttachPopupOpen(false); }} />
                    </div>
                  </div>
                </div>

                <Button
                  aria-label="Run Agent"
                  className="h-9 w-9 shrink-0 rounded-full bg-emerald-600 !p-0 text-white hover:bg-emerald-500 disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-700"
                  disabled={busy || !profile || profile.agent.status !== 'ACTIVE' || !task || (!documentId && !file)}
                >
                  <ArrowUp aria-hidden="true" className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </form>
          <p className="mt-3 text-center text-xs text-slate-500 dark:text-slate-400">
            Select agent → Attach documents → Select task → Execute
          </p>

          {/* Suggested Task Prompts */}
          {(selectedDocumentRecord || file) && (
            <div className="mt-3 flex flex-wrap items-center justify-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <label htmlFor="workspace-doc-department" className="font-medium">
                Document department:
              </label>
              <select
                id="workspace-doc-department"
                aria-label="Document department"
                disabled={busy || updatingDepartment}
                value={file ? selectedDepartment : (selectedDocumentRecord?.department || '')}
                onChange={async (event) => {
                  const nextDept = event.target.value;
                  if (file) {
                    setSelectedDepartment(nextDept);
                    return;
                  }
                  if (!selectedDocumentRecord) return;
                  setUpdatingDepartment(true);
                  setError('');
                  try {
                    await aiApi.updateDepartment(selectedDocumentRecord.id, nextDept, organizationId);
                    await queryClient.invalidateQueries({ queryKey: ['workspaceDocuments', organizationId] });
                  } catch (caught) {
                    setError(describeError(caught));
                  } finally {
                    setUpdatingDepartment(false);
                  }
                }}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                <option value="">Unassigned</option>
                {availableDepartments.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept.toUpperCase()}
                  </option>
                ))}
              </select>
            </div>
          )}
          {profile && profile.tasks.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2" aria-label="Suggested tasks">
              {profile.tasks.map((choice) => (
                <button
                  key={choice.id}
                  type="button"
                  disabled={busy}
                  onClick={() => { setTaskId(choice.id); setRequestKey(crypto.randomUUID()); }}
                  className={`rounded-full border px-3 py-1 text-xs transition-colors ${taskId === choice.id ? 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:border-emerald-400 dark:bg-emerald-500/15 dark:text-emerald-200' : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'}`}
                >
                  {choice.name}
                </button>
              ))}
            </div>
          )}

        </div>
      </PageContainer>
    );
  }

  return <PageContainer>
    <PageHeader title="Agent Workspace" subtitle="Turn a private document into a privacy assessment or a protected summary. One guided task at a time." />
    <div className="page-content space-y-7">
      <section className="rounded-2xl border border-emerald-200 bg-emerald-50/60 p-5 dark:border-emerald-500/20 dark:bg-emerald-500/10 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex gap-3"><div className="rounded-xl bg-emerald-500/15 p-3"><ShieldCheck aria-hidden="true" className="h-6 w-6 text-emerald-600 dark:text-emerald-300" /></div><div><h2 className="font-semibold text-slate-900 dark:text-slate-100">Your documents. Your organization. Protected.</h2><p className="mt-1 max-w-xl text-sm leading-6 text-slate-600 dark:text-slate-300">Every task passes through permission, policy and privacy checks. Nothing is automatically sent to a cloud AI service.</p></div></div>
          <label className="block w-full text-xs text-slate-600 dark:text-slate-400 sm:w-auto">Active organization<select aria-label="Workspace organization" className="mt-2 block w-full max-w-full p-2.5 text-sm sm:max-w-[260px]" disabled={busy} value={organizationId} onChange={(event) => setActiveOrganization(event.target.value)}>{organizations.data.data.results.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}</select></label>
        </div>
        <ol aria-label="Task setup steps" className="mt-6 grid gap-3 border-t border-emerald-200/80 pt-5 text-sm dark:border-emerald-500/15 sm:grid-cols-3">
          {['Choose your agent', 'Add a document and task', 'Review the result'].map((label, index) => <li key={label} className="flex items-center gap-3"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-emerald-300 text-xs font-medium text-emerald-700 dark:border-emerald-400/30 dark:text-emerald-200">{index + 1}</span><span className="text-slate-700 dark:text-slate-200">{label}</span></li>)}
        </ol>
      </section>

      {error && <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm leading-6 text-red-200">{error}</div>}
      {errorQuery && <ErrorState title="Workspace data unavailable" message={describeError(errorQuery.error)} retry={() => void errorQuery.refetch()} />}
      {linkedExecution.isError && <ErrorState message="The linked task is unavailable in this organization or you do not have access." />}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-500 dark:text-slate-400">Need fictional input? <Link to="/demo-documents">Prepare your Demo Documents</Link>. Approval requests are reviewed in <Link to="/approvals">Approvals</Link>, not agent administration.</p>
        <div className="flex items-center gap-2">
          {executionId && (
            <button type="button" onClick={() => { setExecutionId(''); resetTask(); }} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
              New task
            </button>
          )}
          <button type="button" onClick={() => setRightPanelOpen((prev) => !prev)} className="hidden rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 xl:inline-flex">
            {rightPanelOpen ? 'Hide sources' : 'Show sources'}
          </button>
        </div>
      </div>

      <div className={`grid min-w-0 items-start gap-5 ${rightPanelOpen ? 'xl:grid-cols-[280px_minmax(0,1fr)_320px]' : 'xl:grid-cols-[280px_minmax(0,1fr)]'}`}>
        {/* LEFT PANEL: Agents & Recent Tasks */}
        <div className="min-w-0 space-y-5">
          <section aria-label="Available agents" className="surface p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">1. Choose your agent</h2>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">Pick the context that best fits your document.</p>
              </div>
              {profile && <a href="#agent-task" className="text-xs font-medium text-emerald-600 dark:text-emerald-400 xl:hidden">Task →</a>}
            </div>
            {profiles.isLoading && <LoadingSpinner text="Preparing your agents..." />}
            <div className="space-y-2.5">
              {profiles.data?.data.results.map((item) => {
                const Icon = icons[item.code] || Bot;
                const active = item.agent.status === 'ACTIVE';
                const selected = agentId === item.agent.id;
                return <article key={item.agent.id} className={`flex min-w-0 flex-col rounded-xl border p-3.5 transition-colors ${selected ? 'border-emerald-500 bg-emerald-50/70 ring-1 ring-emerald-500/30 dark:border-emerald-400 dark:bg-emerald-500/10' : 'border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800/60'}`}>
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className={`rounded-lg p-1.5 shrink-0 ${selected ? 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-200' : 'bg-slate-100 text-slate-700 dark:bg-slate-900 dark:text-slate-300'}`}><Icon aria-hidden="true" className="h-4 w-4" /></div>
                      <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{item.agent.name}</h3>
                    </div>
                    {selected && <span className="flex shrink-0 items-center gap-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-200"><Check aria-hidden="true" className="h-3 w-3" />Selected</span>}
                  </div>
                  <p className="mb-2 text-xs leading-5 text-slate-600 dark:text-slate-400">{item.agent.description}</p>
                  <p className="mb-2.5 text-[11px] leading-4 text-slate-500 dark:text-slate-400">{!active ? `Not available: ${item.agent.status.replace(/_/g, ' ')}` : item.tasks.length ? `${item.tasks.length} permitted document tasks` : 'No permitted tasks; ask an administrator to review policies'}</p>
                  <Button type="button" aria-label={`Use ${item.agent.name}`} aria-pressed={selected} className={`w-full py-1.5 text-xs ${selected ? 'bg-emerald-600 text-white hover:bg-emerald-500' : 'border border-slate-300 bg-slate-100 text-slate-800 hover:bg-slate-200 dark:border-slate-600 dark:bg-slate-700/50 dark:text-slate-100'}`} disabled={!active || !item.tasks.length || busy} onClick={() => { resetTask(); setAgentId(item.agent.id); }}>{selected ? 'Agent selected' : 'Use Agent'}</Button>
                </article>;
              })}
            </div>
          </section>

          <aside className="surface overflow-hidden" aria-label="Task history">
            <div id="execution-history" className="border-b border-slate-200 p-4 dark:border-slate-700"><h2 className="flex items-center gap-2 text-sm font-semibold"><History aria-hidden="true" className="h-4 w-4 text-emerald-600 dark:text-emerald-300" />Your recent tasks</h2><p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">Select a task to see its result. Latest 100 authorized records.</p></div>
            <div className="max-h-[360px] space-y-2 overflow-y-auto p-3">
              {executions.isLoading && <LoadingSpinner text="Loading history..." />}
              {executions.data && !myExecutions.length && <div className="px-2 py-6 text-center"><Clock3 aria-hidden="true" className="mx-auto mb-3 h-6 w-6 text-slate-400" /><p className="text-sm text-slate-700 dark:text-slate-300">No tasks yet.</p><p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">Your first task will appear here after you run it.</p></div>}
              {myExecutions.map((item) => {
                const name = profiles.data?.data.results.find((entry) => entry.agent.id === item.agent_id)?.agent.name || 'Agent';
                const taskName = profiles.data?.data.results.flatMap((entry) => entry.tasks).find((entry) => entry.id === item.default_task_id)?.name || item.operation;
                return <button key={item.id} type="button" aria-pressed={executionId === item.id} disabled={busy} onClick={() => { setExecutionId(item.id); setError(''); }} className={`block w-full rounded-xl border p-3 text-left transition-colors ${executionId === item.id ? 'border-emerald-400/60 bg-emerald-50 dark:bg-emerald-500/10' : 'border-transparent hover:border-slate-200 hover:bg-slate-50 dark:hover:border-slate-600 dark:hover:bg-slate-900/50'}`}>
                  <span className="block text-xs font-medium text-slate-900 dark:text-slate-200">{name} · {taskName}</span><span className={`mt-1.5 inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusStyle(item.state)}`}>{item.state.replace(/_/g, ' ')}</span><span className="mt-1.5 block text-[11px] text-slate-500 dark:text-slate-400">{new Date(item.created_at).toLocaleString()}</span>
                </button>;
              })}
            </div>
          </aside>
        </div>

        {/* CENTER PANEL: Task Setup & Primary Result */}
        <div className="min-w-0 space-y-5">
          <section id="agent-task" className="surface min-w-0 scroll-mt-24 overflow-hidden" aria-label="Agent task workspace">
            <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-700 sm:px-6"><p className="text-xs font-medium uppercase tracking-wider text-emerald-600 dark:text-emerald-300">Task setup</p><h2 className="mt-1 text-lg font-semibold">{profile ? `2. Work with ${profile.agent.name}` : '2. Add your document and task'}</h2><p className="mt-1 text-sm leading-6 text-slate-600 dark:text-slate-400">{profile ? 'Use a private upload you own, or attach a new document below.' : 'Choose an agent on the left to unlock these controls.'}</p></div>
          <form onSubmit={(event) => void submit(event)} className="space-y-6 p-5 sm:p-6">
            <div className="space-y-2">
              <label htmlFor="agent-document" className="block text-sm font-medium">1. Choose an uploaded document</label>
              <select id="agent-document" className="block w-full min-w-0 p-3 text-sm disabled:opacity-50" disabled={!profile || busy} value={documentId} onChange={(event) => { const val = event.target.value; setDocumentId(val); if (val && !selectedDocumentIds.includes(val)) setSelectedDocumentIds((prev) => [...prev, val]); setFile(null); setRequestKey(crypto.randomUUID()); }}><option value="">Select a private document</option>{documents.data?.data.results.map((document) => <option key={document.id} value={document.id}>{document.original_filename} · {document.file_type}</option>)}</select>
              {selectedDocumentIds.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2" aria-label="Selected documents">
                  {selectedDocumentIds.map((id) => {
                    const doc = documents.data?.data.results.find((d) => d.id === id);
                    return (
                      <span key={id} className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-2.5 py-1 text-xs text-slate-200 border border-slate-700">
                        <span>{doc?.original_filename || id}</span>
                        <button type="button" aria-label={`Remove ${doc?.original_filename || id}`} className="text-slate-400 hover:text-white" onClick={() => { const next = selectedDocumentIds.filter((item) => item !== id); setSelectedDocumentIds(next); if (documentId === id) setDocumentId(next[0] || ''); }}>×</button>
                      </span>
                    );
                  })}
                </div>
              )}
              <p className="text-xs leading-5 text-slate-400">Only your authorized documents in this organization are listed.</p>
            </div>
            <div className={`rounded-xl border border-dashed p-4 sm:p-5 ${file ? 'border-emerald-400/50 bg-emerald-50/50 dark:bg-emerald-500/5' : 'border-slate-300 bg-slate-50 dark:border-slate-600 dark:bg-slate-900/40'}`}>
              <div className="mb-3 flex items-start gap-3"><UploadCloud aria-hidden="true" className="mt-1 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-300" /><div><label htmlFor="agent-upload" className="block text-sm font-medium text-slate-900 dark:text-slate-100">Or attach a new document</label><p className="mt-1 text-xs leading-5 text-slate-600 dark:text-slate-400">TXT, PDF, DOCX or CSV. Uploaded privately when you run the task.</p></div></div>
              <input id="agent-upload" ref={fileInput} type="file" accept=".txt,.pdf,.docx,.csv" className="block w-full min-w-0 text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-emerald-500/15 file:px-3 file:py-2 file:text-sm file:text-emerald-700 dark:text-slate-300 dark:file:text-emerald-200 disabled:opacity-50" disabled={!profile || busy} onChange={(event) => { setFile(event.target.files?.[0] || null); setDocumentId(''); setRequestKey(crypto.randomUUID()); }} />
              {file && <p className="mt-3 break-all text-xs text-emerald-700 dark:text-emerald-200">{file.name} will be uploaded to private storage when you run the task.</p>}
            </div>
            <div className="space-y-2">
              <label htmlFor="agent-task-choice" className="block text-sm font-medium">2. Choose a task</label>
              <select id="agent-task-choice" className="block w-full min-w-0 p-3 text-sm disabled:opacity-50" value={taskId} disabled={!profile || busy} onChange={(event) => { setTaskId(event.target.value); setRequestKey(crypto.randomUUID()); }}><option value="">Select what you want to do</option>{profile?.tasks.map((choice) => <option key={choice.id} value={choice.id}>{choice.name}</option>)}</select>
              {profile && profile.tasks.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1" aria-label="Suggested tasks">
                  {profile.tasks.map((choice) => (
                    <button
                      key={choice.id}
                      type="button"
                      disabled={busy}
                      onClick={() => { setTaskId(choice.id); setRequestKey(crypto.randomUUID()); }}
                      className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${taskId === choice.id ? 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:border-emerald-400 dark:bg-emerald-500/15 dark:text-emerald-200' : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-300'}`}
                    >
                      {choice.name}
                    </button>
                  ))}
                </div>
              )}
            </div>
            {task && <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-4 text-sm"><h3 className="font-medium text-emerald-100">{task.name}</h3><p className="mt-2 leading-6 text-slate-300">{task.description}</p><p className="mt-2 text-xs leading-5 text-slate-400">Supported files: {task.document_types.join(', ')}. {task.provider_requirement === 'none' ? 'Deterministic inspection. No model is called.' : 'Uses the configured local AI model after privacy verification.'}</p></div>}
            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 pt-5 dark:border-slate-700"><p className="max-w-sm text-xs leading-5 text-slate-600 dark:text-slate-400">Permissions and privacy checks run before any result is released. Sensitive tasks may pause for independent approval.</p><Button className="w-full bg-emerald-600 text-white hover:bg-emerald-500 sm:w-auto" disabled={busy || !profile || profile.agent.status !== 'ACTIVE' || !task || (!documentId && !file)}><Play aria-hidden="true" className="h-4 w-4" />{busy ? 'Submitting...' : 'Run Agent'}</Button></div>
          </form>
        </section>

        </div>

        {/* RIGHT PANEL: Sources, Security & Provider Context */}
        {rightPanelOpen && <div className="min-w-0 space-y-5">
          <section className="surface p-4 text-xs leading-5 text-slate-600 dark:text-slate-400" aria-label="Sources and security context">
            <h2 className="mb-2 text-sm font-semibold text-slate-900 dark:text-slate-100">Sources &amp; Access Context</h2>
            {selectedDocumentIds.length > 0 ? (
              <ul className="space-y-1.5">
                {selectedDocumentIds.map((id) => {
                  const doc = documents.data?.data.results.find((d) => d.id === id);
                  return (
                    <li key={id} className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900/40">
                      <FileText className="h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                      <span className="truncate font-medium text-slate-800 dark:text-slate-200">{doc?.original_filename || id}</span>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p>Select or attach a document to inspect authorized sources.</p>
            )}
            {execution && (
              <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-700">
                <p className="font-medium text-slate-800 dark:text-slate-200">Backend Access Decision</p>
                <p className="mt-1">{execution.state.replace(/_/g, ' ')} · {executionDecision(execution)}</p>
              </div>
            )}
          </section>
          <section className="surface p-4 text-xs leading-5 text-slate-600 dark:text-slate-400">
            <h2 className="mb-2 font-medium text-slate-900 dark:text-slate-200">{providerLabel}</h2>
            {provider.data && !provider.data.data.available ? <p role="status" className="text-amber-700 dark:text-amber-200">Local AI is unavailable. Inspection still works without a model; ask an administrator to start Ollama and configure a local model for summaries.</p> : <p>Inspection does not need a model. Summaries use the same configured local provider across all five profiles.</p>}
            {provider.isError && <p className="mt-2">Status could not be checked. <button type="button" className="text-emerald-600 underline dark:text-emerald-300" onClick={() => void provider.refetch()}>Retry model status</button></p>}
            <p className="mt-3">LOCAL_ONLY · No automatic cloud fallback</p>
            {canManage && <Link className="mt-3 inline-block" to="/agents?tab=Command%20Center">Organization agent administration</Link>}
          </section>
        </div>}
      </div>

      <section className="space-y-4" aria-label="Results and privacy review">
        <div><h2 className="text-lg font-semibold">3. Review the result</h2><p className="mt-1 text-sm text-slate-400">Actual results and recorded gateway checks, not a simulated conversation.</p></div>
        {!execution ? <div className="surface p-6 text-center sm:p-10"><FileText aria-hidden="true" className="mx-auto mb-3 h-8 w-8 text-slate-500" /><h3 className="font-medium">Your task result will appear here</h3><p className="mt-2 text-sm leading-6 text-slate-400">Run a new task or select one from Your recent tasks.</p></div> : <div className="grid min-w-0 items-start gap-5 lg:grid-cols-3">
          <article className="surface min-w-0 overflow-hidden lg:col-span-2" aria-label="Task result">
            <div className="space-y-4 p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="mb-1 text-xs uppercase tracking-wider text-slate-400">{profiles.data?.data.results.find((item) => item.agent.id === execution.agent_id)?.agent.name || 'Agent task'}</p><h3 className="text-lg font-semibold">{execution.operation === 'INSPECT' ? 'Privacy inspection' : 'Local AI summary'}</h3></div><span className={`rounded-full border px-3 py-1 text-xs font-medium ${statusStyle(execution.state)}`}>{execution.state.replace(/_/g, ' ')} · {executionDecision(execution)}</span></div>
              <p className={`rounded-xl border p-4 text-sm leading-6 ${statusStyle(execution.state)}`}>{executionMessage(execution)}</p>
              {execution.approval && <section className="space-y-3 rounded-xl border border-amber-500/30 p-4">
                <h4 className="font-semibold">{execution.approval.status === 'REJECTED' ? 'Request Rejected' : approvalExpired && execution.state === 'WAITING_FOR_APPROVAL' ? 'Approval Expired' : execution.approval.status === 'APPROVED' && execution.state === 'WAITING_FOR_APPROVAL' ? 'Approved — Ready to Resume' : execution.state === 'WAITING_FOR_APPROVAL' ? 'Human Approval Required' : `Approval: ${execution.approval.status}`}</h4>
                {execution.state === 'WAITING_FOR_APPROVAL' && execution.approval.status === 'PENDING' && !approvalExpired && <p className="text-sm leading-6 text-slate-300">This task is paused. An authorized Privacy Officer or Organization Admin must review it before it can continue.</p>}
                {execution.summary.approval_reasons?.map((reason) => <p key={reason} className="text-sm leading-6 text-slate-300">{reason}</p>)}
                <p className="text-xs text-slate-400">Organization: {execution.organization_name || organizations.data.data.results.find((item) => item.id === organizationId)?.name}. Operation: {execution.operation}.</p>
                {execution.approval.reason && <p className="whitespace-pre-wrap break-words text-sm text-slate-300">Reviewer reason: {execution.approval.reason}</p>}
                <Link className="inline-block text-sm" to={`/approvals?request=${execution.approval.id}`}>Open Approval Request</Link>
              </section>}
              <dl className="grid gap-4 text-sm sm:grid-cols-2"><div className="min-w-0"><dt className="text-xs text-slate-400">Document</dt><dd className="mt-1 break-all">{execution.document_name || documents.data?.data.results.find((doc) => doc.id === execution.document_id)?.original_filename || 'Unavailable'}</dd></div><div><dt className="text-xs text-slate-400">Requested by you</dt><dd className="mt-1">{new Date(execution.created_at).toLocaleString()}</dd></div></dl>
              {execution.summary.classification && <dl className="grid grid-cols-2 gap-3 rounded-xl bg-slate-900/60 p-4 text-sm sm:grid-cols-3"><div><dt className="text-xs text-slate-400">Classification</dt><dd className="mt-2 break-words font-medium">{execution.summary.classification}</dd></div><div><dt className="text-xs text-slate-400">Privacy risk</dt><dd className="mt-2 font-medium">{execution.summary.risk?.risk_score ?? 'Not reported'}</dd></div><div><dt className="text-xs text-slate-400">Verification</dt><dd className="mt-2 break-words font-medium">{execution.summary.verification_status || 'Not reported'}</dd></div></dl>}
              {execution.summary.residual_risk_score !== undefined && <p className="text-xs leading-5 text-slate-400">Residual risk: {execution.summary.residual_risk_score}. This is not a guarantee of anonymity.</p>}
              {execution.summary.protection_actions && <p className="text-sm leading-6"><span className="text-slate-400">Protection: </span>{execution.summary.protection_actions.map((item) => item.replace(/_/g, ' ')).join(', ') || 'No transformation required'}</p>}
              {execution.summary.policy_evaluation && <div className="rounded-xl border border-slate-700 p-4"><h4 className="text-sm font-medium">Policy decision</h4><p className="mt-2 text-sm leading-6 text-slate-400">{execution.summary.policy_evaluation.explanations.join(' ')}</p></div>}
              {execution.summary.findings?.length ? <div><h4 className="mb-3 text-sm font-medium">Sensitive information found</h4><ul className="grid gap-2 sm:grid-cols-2">{execution.summary.findings.map((finding) => <li className="min-w-0 rounded-lg bg-slate-900/60 p-3 text-xs" key={`${finding.entity_type}-${finding.safe_reference}`}><span className="font-medium text-slate-200">{finding.entity_type.replace(/_/g, ' ')}</span><span className="mt-1 block break-all font-mono text-slate-400">{finding.safe_reference}</span></li>)}</ul></div> : null}
              {execution.approval && <p className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-sm">Approval: {execution.approval.status}{execution.approval.reviewer_id ? ` · Reviewer ID: ${execution.approval.reviewer_id}` : ''}{execution.approval.expires_at && <span className="mt-2 block text-xs text-slate-400">Expires: {new Date(execution.approval.expires_at).toLocaleString()}</span>}</p>}
              {execution.response_text && (
                <div className="mx-auto max-w-[900px] space-y-4">
                  <div className="flex justify-end">
                    <div className="max-w-[80%] rounded-2xl rounded-br-sm bg-emerald-600 px-4 py-3 text-sm text-white shadow-sm">
                      <p className="font-medium">{execution.purpose || execution.operation}</p>
                      <p className="mt-1 text-xs text-emerald-100">
                        {profile?.agent.name || 'Agent'} · {execution.provider}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-start gap-3">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
                      <Bot className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-emerald-500/25 bg-white p-4 shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
                      <div className="flex items-center justify-between gap-2">
                        <h4 className="text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                          Verified local model response
                        </h4>
                        <button
                          type="button"
                          onClick={() => void navigator.clipboard?.writeText(execution.response_text || '')}
                          className="rounded-md px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                        >
                          Copy
                        </button>
                      </div>
                      <p className="mt-2.5 whitespace-pre-wrap break-words text-sm leading-7 text-slate-900 dark:text-slate-100">
                        {execution.response_text}
                      </p>
                    </div>
                  </div>
                </div>
              )}
              {Array.isArray(execution.summary?.sources) && execution.summary.sources.length > 0 && (
                <div className="rounded-xl border border-slate-700 bg-slate-900/60 p-4" aria-label="Sources">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-300">Sources</h4>
                  <ul className="mt-2 space-y-1.5 text-xs text-slate-300">
                    {execution.summary.sources.map((src) => (
                      <li key={src.document_id} className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-slate-200">{src.title || src.document_id}</span>
                        {src.department && <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">{src.department}</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="text-xs leading-5 text-slate-400">{execution.operation === 'INSPECT' ? 'No model used. ' : `Provider: ${execution.provider}. `}Result: {execution.response_text ? 'Verified response available' : execution.state === 'COMPLETED' && execution.operation === 'INSPECT' ? 'Privacy report available' : 'No model response available'}</p>
              <p className="text-xs leading-5 text-slate-400">Gateway inspection does not create a downloadable file. Use Privacy Studio for a separately verified and released protected document.</p>
              {execution.error_code && <details className="rounded-lg bg-slate-900/60 p-3 text-xs text-slate-400"><summary className="cursor-pointer">Technical details</summary><p className="mt-2 break-all font-mono">{execution.error_code}</p></details>}
            </div>
            <div className="flex flex-wrap items-center gap-3 border-t border-slate-700 px-5 py-4 text-sm sm:px-6">
              {execution.state === 'WAITING_FOR_APPROVAL' && execution.approval?.status === 'APPROVED' && <Button type="button" className="bg-emerald-600 text-white" disabled={busy || approvalExpired} onClick={() => void action('resume')}>Resume approved task</Button>}
              {!finished.includes(execution.state) && <Button type="button" className="border-slate-600 text-slate-300" disabled={busy} onClick={() => void action('cancel')}>Cancel task</Button>}
              {(finished.includes(execution.state) || approvalExpired) && <Button type="button" className="border-slate-600 text-slate-200" disabled={busy} onClick={resetTask}>Start a new task</Button>}
              <Link className="inline-flex items-center gap-2" to="/ai-processing">Open Privacy Studio<ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>
            </div>
          </article>
          <aside className="surface min-w-0 p-5" aria-label="Privacy protection status">
            <h3 className="flex items-center gap-2 font-semibold"><FileCheck2 aria-hidden="true" className="h-5 w-5 text-emerald-300" />Privacy protection</h3>
            <p className={`mt-4 rounded-lg border p-3 text-xs leading-5 ${statusStyle(execution.state)}`}>{execution.state.replace(/_/g, ' ')} · {executionDecision(execution)}</p>
            {execution.error_code && <p role="status" className="mt-3 text-sm leading-6 text-amber-200">{executionMessage(execution)}</p>}
            <ol className="mt-5 space-y-4 border-l border-slate-600 pl-4">{execution.messages.map((message) => <li key={message.id} className="text-sm"><p className="leading-6 text-slate-200">{stepNames[message.task_type] || message.task_type.replace(/_/g, ' ')}</p><p className="mt-1 text-[11px] leading-5 text-slate-400">{message.status.replace(/_/g, ' ')}</p></li>)}</ol>
            {!execution.messages.length && <p className="mt-4 text-sm text-slate-400">No gateway steps recorded yet.</p>}
            <p className="mt-5 text-xs leading-5 text-slate-500">Only backend-recorded steps are shown. Stage entries are not individual pass/fail results.</p>
          </aside>
        </div>}
      </section>
      <p className="text-xs leading-5 text-slate-500">All five profiles share the privacy engine and local provider; they are not five independent models. Task history is saved, but conversation threads are not supported.</p>
    </div>
  </PageContainer>;
}
