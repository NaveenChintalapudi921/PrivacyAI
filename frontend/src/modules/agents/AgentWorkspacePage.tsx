import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { MetricCard } from '@components/shared/MetricCard';
import { DataTable } from '@components/shared/DataTable';
import { EmptyState } from '@components/shared/EmptyState';
import { ErrorState } from '@components/shared/ErrorState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ConfirmDialog } from '@components/shared/ConfirmDialog';
import { Button } from '@components/ui/button';
import { useCurrentUser, useEffectivePermissions } from '@hooks/useAuth';
import { agentApi } from '@services/api/agentApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { aiApi } from '@services/api/aiApi';
import { setActiveOrganization } from '@services/organization';
import { AgentForm, AgentPolicyForm, purposes } from './AgentForms';
import type { AgentExecution, RegisteredAgent } from '../../types/agents';

const tabs = ['Command Center', 'Registry', 'Gateway', 'Policies', 'Approvals', 'Audit'];
const tabLabels: Record<string, string> = {
  'Command Center': 'Agent Command Center', Registry: 'Agent Registry', Gateway: 'Agent Gateway',
  Policies: 'Agent Policies', Approvals: 'Approval Center', Audit: 'Agent Activity & Audit',
};
const terminal = ['COMPLETED', 'BLOCKED', 'FAILED', 'CANCELLED'];

function errorMessage(error: unknown) {
  if (isAxiosError<{ error_code?: string }>(error) && error.response) {
    if (error.response.status === 403) return "You don't have permission to perform this action. Contact your organization administrator.";
    if (error.response.status === 401) return 'Your session has expired. Please sign in again.';
    if (error.response.status === 429) return 'Too many requests were made. Please wait a moment before trying again.';
    return `The request could not be completed (HTTP ${error.response.status}). Check the submitted fields and try again.`;
  }
  return 'The gateway could not be reached. Check the backend connection and retry.';
}

function executionError(code: string) {
  if (code === 'PROVIDER_UNAVAILABLE') return 'The configured AI model is currently unavailable. Your document was not sent to another provider.';
  if (code === 'AGENT_POLICY_UNAVAILABLE') return 'No applicable agent policy is available. The request was blocked to protect your data.';
  return 'The request could not be completed. No unverified AI response was released.';
}

const stepDescriptions: Record<string, string> = {
  AUTHENTICATE_AUTHORIZE: 'Verify identity and permissions',
  DETECT_CLASSIFY_RISK: 'Inspect sensitive information',
  ASSESS_RISK: 'Assess privacy risk',
  EVALUATE_POLICY: 'Evaluate security policies',
  PROTECT: 'Apply data protection',
  VERIFY_OUTBOUND: 'Verify protected data',
  FORWARD: 'Process the permitted request',
  VERIFY_RESPONSE: 'Verify the AI response',
  FINALIZE: 'Record the result',
};

export function AgentWorkspacePage() {
  const [params, setParams] = useSearchParams();
  const requestedTab = params.get('tab') || '';
  const tab = [...tabs, 'Workflows'].includes(requestedTab) ? requestedTab : 'Command Center';
  const queryClient = useQueryClient();
  const user = useCurrentUser();
  const organizations = useQuery({ queryKey: ['agentOrganizations'], queryFn: enterpriseApi.organizations });
  const [organizationId, setOrganizationId] = useState('');
  const [credential, setCredential] = useState('');
  const [newCredential, setNewCredential] = useState('');
  const [revealCredential, setRevealCredential] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [selectedAgent, setSelectedAgent] = useState('');
  const [selectedDocument, setSelectedDocument] = useState('');
  const [operation, setOperation] = useState('INSPECT');
  const [purpose, setPurpose] = useState('privacy_analysis');
  const [selectedExecution, setSelectedExecution] = useState('');
  const [editingPolicy, setEditingPolicy] = useState('');
  const [editingAgent, setEditingAgent] = useState(false);
  const [confirmAgent, setConfirmAgent] = useState<RegisteredAgent | null>(null);
  const [rotateAgent, setRotateAgent] = useState<RegisteredAgent | null>(null);
  const [reviewReason, setReviewReason] = useState('');
  const [auditFilter, setAuditFilter] = useState('');
  const [auditDate, setAuditDate] = useState('');
  const [auditResult, setAuditResult] = useState('');
  const [requestKey, setRequestKey] = useState(() => crypto.randomUUID());

  const changeOrganization = (id: string) => {
    setActiveOrganization(id);
    setOrganizationId(id);
    setCredential(''); setNewCredential(''); setRevealCredential(false); setError(''); setSuccess('');
    setSelectedAgent(''); setSelectedDocument(''); setSelectedExecution('');
    setEditingPolicy(''); setEditingAgent(false); setConfirmAgent(null); setRotateAgent(null); setReviewReason('');
    setRequestKey(crypto.randomUUID());
  };
  useEffect(() => {
    if (!organizations.data) return;
    const available = organizations.data.data.results;
    if (!available.some((org) => org.id === organizationId)) {
      const saved = localStorage.getItem('organizationId');
      changeOrganization(available.find((org) => org.id === saved)?.id || available[0]?.id || '');
    }
  }, [organizations.data, organizationId]);

  const effectivePerms = useEffectivePermissions(!!organizationId && !!user.data?.data.id);
  const role = effectivePerms.data?.roles?.[0];
  const administrator = role === 'ORGANIZATION_ADMIN';
  const reviewer = administrator || role === 'PRIVACY_OFFICER';
  const overview = useQuery({ queryKey: ['agentOverview', organizationId], queryFn: agentApi.overview, enabled: !!organizationId, refetchInterval: 10000 });
  const agents = useQuery({ queryKey: ['registeredAgents', organizationId], queryFn: agentApi.agents, enabled: !!organizationId, staleTime: 0 });
  const executions = useQuery({ queryKey: ['agentExecutions', organizationId], queryFn: agentApi.executions, enabled: !!organizationId, refetchInterval: 5000 });
  const policies = useQuery({ queryKey: ['agentPolicies', organizationId], queryFn: agentApi.policies, enabled: !!organizationId, staleTime: 0 });
  const documents = useQuery({ queryKey: ['agentDocuments', organizationId], queryFn: aiApi.listDocuments, enabled: !!organizationId && (tab === 'Gateway' || tab === 'Command Center'), staleTime: 0 });
  const approvals = useQuery({ queryKey: ['agentApprovals', organizationId], queryFn: agentApi.approvals, enabled: !!organizationId && tab === 'Approvals' && reviewer, refetchInterval: 10000 });
  const audit = useQuery({ queryKey: ['agentAudit', organizationId], queryFn: agentApi.audit, enabled: !!organizationId && tab === 'Audit', refetchInterval: 10000 });
  const rows = executions.data?.data.results || [];
  const registry = agents.data?.data.results || [];
  const activeAgent = registry.find((agent) => agent.id === selectedAgent);
  const activeExecution = rows.find((execution) => execution.id === selectedExecution)
    || approvals.data?.data.results.find((execution) => execution.id === selectedExecution);
  const policyToEdit = policies.data?.data.results.find((policy) => policy.id === editingPolicy);
  const metrics = overview.data?.data;

  const refresh = async () => {
    await Promise.all(['agentOverview', 'registeredAgents', 'agentExecutions', 'agentPolicies', 'agentApprovals', 'agentAudit', 'agentDocuments', 'agentMemberships'].map(
      (key) => queryClient.invalidateQueries({ queryKey: [key, organizationId] }),
    ));
  };
  const act = async (action: () => Promise<void>) => {
    setBusy(true); setError(''); setSuccess('');
    try { await action(); await refresh(); }
    catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(false); }
  };
  const runAction = (execution: AgentExecution, action: 'cancel' | 'resume' | 'retry') => void act(async () => {
    await agentApi.action(execution.id, action, credential);
    setSuccess(`Execution ${action} request accepted.`);
  });

  if (organizations.isLoading) return <PageContainer><LoadingSpinner text="Loading organizations…" /></PageContainer>;
  if (organizations.isError) return <PageContainer><ErrorState message="Organizations could not be loaded." retry={() => void organizations.refetch()} /></PageContainer>;
  if (!organizations.data?.data.results.length) return <PageContainer><PageHeader title="Welcome to your AI Agent Security Center" subtitle="Manage AI agents, control what they can access, and ensure every AI request passes through your privacy gateway." /><div className="page-content space-y-4"><EmptyState title="An organization is required" description="Create an organization or accept an invitation before registering scoped agents." /><Link className="text-emerald-300" to="/enterprise?tab=Members">Create or join an organization</Link><p className="text-sm text-slate-400">Next: upload a document, register an agent, configure a policy, run a secure task and review its gateway decision.</p></div></PageContainer>;

  const queryFailure = [effectivePerms, overview, agents, executions, policies, documents, approvals, audit].find((query) => query.isError);
  const headings: Record<string, [string, string]> = {
    'Command Center': ['AI Agent Security Center', 'Govern AI agents, enforce least-privilege access and monitor every secure execution.'],
    Registry: ['Agent Registry', 'Register identities and give each agent only the permissions it needs.'],
    Gateway: ['Secure AI Agent Gateway', 'Run AI tasks safely. PrivacyShield checks every request, protects sensitive information and verifies the result before releasing it.'],
    Workflows: ['Secure task activity', 'Follow the actual gateway decision and its security evidence.'],
    Policies: ['Control What Your AI Agents Can Do', 'Policies define which types of information agents can use and which purposes are permitted.'],
    Approvals: ['Review AI Access Requests', 'An independent authorized reviewer can approve or reject a request. Approval never bypasses security checks.'],
    Audit: ['Agent Activity & Audit', 'Review the security events recorded by the backend.'],
  };
  return <PageContainer>
    <PageHeader title={headings[tab][0]} subtitle={headings[tab][1]} />
    <div className="page-content space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <label className="min-w-0 text-xs font-medium text-slate-600">
          Active organization
          <select aria-label="Agent organization" disabled={busy} value={organizationId} onChange={(e) => changeOrganization(e.target.value)} className="ml-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800">
            {organizations.data?.data.results.map((org) => <option key={org.id} value={org.id}>{org.name}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-slate-700">Role: {role || 'Loading…'}</span>
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700">LOCAL_ONLY</span>
          <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 font-medium text-amber-700">External forwarding: BLOCKED_BY_POLICY</span>
        </div>
        <Button disabled={busy} onClick={() => void refresh()} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">Refresh workspace</Button>
      </div>
      {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">{error}</div>}
      {success && <div role="status" className="rounded-lg border border-emerald-500/30 p-4 text-sm text-emerald-200">{success}</div>}
      {queryFailure && <ErrorState title="Agent workspace unavailable" message={errorMessage(queryFailure.error)} retry={() => void queryFailure.refetch()} />}
      {newCredential && <div className="surface space-y-3 border-amber-500/40 p-5">
        <h2 className="font-semibold">One-time agent credential</h2>
        <p className="text-sm text-slate-400">Store this in an approved secret manager. It is not retrievable later. It is held in page memory only, never localStorage.</p>
        <input aria-label="New agent credential" type={revealCredential ? 'text' : 'password'} readOnly value={newCredential} autoComplete="off" />
        <Button className="border border-slate-600 bg-transparent" onClick={() => setRevealCredential(!revealCredential)}>{revealCredential ? 'Hide' : 'Show'} one-time credential</Button>
        <Button onClick={() => { setCredential(newCredential); setNewCredential(''); setRevealCredential(false); }}>Use for this session and dismiss</Button>
        <Button className="border border-slate-600 bg-transparent" onClick={() => { setNewCredential(''); setRevealCredential(false); }}>Dismiss without using</Button>
      </div>}
      <nav aria-label="Agent workspace sections" className="flex max-w-full gap-1.5 overflow-x-auto border-b border-slate-200 pb-3">{tabs.map((name) => <Link key={name} to={`/agents?tab=${encodeURIComponent(name)}`} aria-current={tab === name || (tab === 'Workflows' && name === 'Gateway') ? 'page' : undefined} className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${tab === name || (tab === 'Workflows' && name === 'Gateway') ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}>{tabLabels[name]}</Link>)}</nav>
      {tab === 'Command Center' && <>
        <div className="flex flex-wrap gap-3">
          <Link className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500" to="/agents?tab=Registry#register-agent">Register New Agent</Link>
          <Link className="rounded-lg border border-emerald-500/40 px-4 py-2 text-sm text-emerald-200 hover:bg-emerald-500/10" to="/agents?tab=Gateway">Run a Secure Agent Task</Link>
        </div>
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm" aria-label="Getting started">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Setup Progress</h2>
            <span className="text-xs text-slate-500">Completion reflects actual organization records</span>
          </div>
          <ol className="grid gap-2 text-xs sm:grid-cols-3 xl:grid-cols-6">
            {[
              ['Organization', '/enterprise?tab=Members', true],
              ['Upload document', '/ai-processing', documents.data ? documents.data.data.results.length > 0 : null],
              ['Register agent', '/agents?tab=Registry', agents.data ? agents.data.data.results.length > 0 : null],
              ['Configure policy', '/agents?tab=Policies', policies.data ? policies.data.data.results.length > 0 : null],
              ['Execute task', '/agents?tab=Gateway', executions.data ? rows.length > 0 : null],
              ['Review gateway', '/agents?tab=Workflows', null],
            ].map(([label, url, done]) => (
              <li key={String(label)} className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <Link className="font-medium text-slate-800 hover:text-emerald-700" to={String(url)}>{label}</Link>
                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${done === true ? 'bg-emerald-100 text-emerald-700' : done === false ? 'bg-slate-200 text-slate-600' : 'bg-amber-100 text-amber-700'}`}>
                  {done === true ? 'Done' : done === false ? 'Pending' : 'Check'}
                </span>
              </li>
            ))}
          </ol>
        </section>
      </>}
      {(tab === 'Command Center' || tab === 'Gateway') && <>
        {overview.isLoading ? <LoadingSpinner text="Loading gateway metrics…" /> : metrics && <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {(tab === 'Gateway' ? [
            ['Evaluated executions', metrics.executions], ['Allowed unchanged', metrics.allowed],
            ['Protected releases', metrics.protected], ['Blocked requests', metrics.blocked_requests],
          ] : [
            ['Registered agents', metrics.registered_agents], ['Active agents', metrics.active_agents],
            ['Executions (all time)', metrics.executions], ['Blocked requests', metrics.blocked_requests],
            ['Pending approvals', metrics.pending_approvals], ['Privacy violations', metrics.privacy_violations],
            ['Protected releases', metrics.protected], ['Failed executions', metrics.failed],
          ]).map(([title, value]) => <MetricCard key={title} title={String(title)} value={value} />)}
        </div>}
        {tab === 'Command Center' && <p className="text-xs text-slate-400">Disabled-agent and today's execution totals are not provided by the overview API; all-time execution counts reflect your authorized view.</p>}
        <div className="surface p-5 text-sm text-slate-400">
          <h2 className="mb-3 font-semibold text-slate-100">How a secure request works</h2>
          <ol className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">{[
            ['Agent request', 'Choose an owned agent and document.'],
            ['Identity verification', 'Verify the user and agent credential.'],
            ['Permission check', 'Check the agent, document and organization scope.'],
            ['Privacy inspection', 'Detect sensitive data and assess risk.'],
            ['Policy decision', 'Allow, block or require a separate reviewer.'],
            ['Protected AI processing', 'Protect data before any permitted local model call.'],
            ['Response verification', 'Inspect the model response before release.'],
          ].map(([title, description]) => <li key={title} className="rounded-lg border border-slate-700 p-3"><strong className="block text-slate-200">{title}</strong><span className="text-xs">{description}</span></li>)}</ol>
          <p className="mt-3">Inspection tasks do not call a model. Checks reduce risk; they cannot eliminate all prompt injection or sensitive-data leakage.</p>
          <p className="mt-2">{metrics?.execution_limitations}</p>
        </div>
      </>}
      {tab === 'Registry' && <>
        <DataTable label="Registered agents" rows={registry} rowKey={(row) => row.id} emptyTitle="No registered agents" emptyDescription="An organization administrator can register a scoped identity below." columns={[
          { key: 'name', title: 'Agent', render: (row) => <button className="text-emerald-300 underline" onClick={() => { setSelectedAgent(row.id); setEditingAgent(false); }}>{row.name}</button> },
          { key: 'type', title: 'Type', render: (row) => row.agent_type },
          { key: 'status', title: 'Status / trust', render: (row) => `${row.status} / ${row.trust_level}` },
          { key: 'scope', title: 'Permissions', render: (row) => row.allowed_operations.join(', ') },
          { key: 'activity', title: 'Last execution', render: (row) => row.last_execution_at ? new Date(row.last_execution_at).toLocaleString() : 'No executions' },
        ]} />
        {activeAgent && <section className="surface space-y-3 p-5" aria-label="Agent details">
          <h2 className="text-lg font-semibold">{activeAgent.name}</h2>
          <p className="break-all text-xs text-slate-400">Agent ID: {activeAgent.id} · Owner ID: {activeAgent.owner} · Organization: {activeAgent.organization}</p>
          <p className="text-sm">{activeAgent.description}</p>
          <p className="text-sm text-slate-400">Created: {activeAgent.created_at ? new Date(activeAgent.created_at).toLocaleString() : 'Not available'} · Credential: {activeAgent.default_code ? 'Server-managed; never displayed' : activeAgent.status === 'DISABLED' ? 'Revoked on disable' : 'Existing secret cannot be displayed; rotate if needed'}</p>
          <dl className="grid gap-3 text-sm sm:grid-cols-2">{[
            ['Classifications', activeAgent.allowed_classifications.join(', ')],
            ['Purposes', activeAgent.permitted_purposes.join(', ')],
            ['Providers / fields', `${activeAgent.allowed_providers.join(', ')} / ${activeAgent.allowed_fields.join(', ')}`],
            ['Source / rate', `${activeAgent.allowed_sources.join(', ')} / ${activeAgent.rate_limit} per minute`],
          ].map(([label, value]) => <div key={label}><dt className="text-slate-400">{label}</dt><dd>{value}</dd></div>)}</dl>
          {administrator && <div className="flex flex-wrap gap-2">
            <Button disabled={busy} onClick={() => setEditingAgent(!editingAgent)}>Edit permissions</Button>
            <Button disabled={busy} className="border border-slate-600 bg-transparent" onClick={() => setRotateAgent(activeAgent)}>Rotate credential</Button>
            <Button disabled={busy || activeAgent.status === 'DISABLED'} className="border border-slate-600 bg-transparent" onClick={() => setConfirmAgent(activeAgent)}>Disable agent</Button>
            {activeAgent.status !== 'ACTIVE' && <Button disabled={busy} onClick={() => void act(async () => { await agentApi.update(activeAgent.id, { status: 'ACTIVE' }); setSuccess(activeAgent.default_code ? 'Default agent reactivated with a server-managed credential.' : 'Agent reactivated; rotate a revoked credential before execution.'); })}>Activate agent</Button>}
          </div>}
          <h3 className="font-medium">Recent executions for this agent</h3>
          {rows.filter((row) => row.agent_id === activeAgent.id).map((row) => <button key={row.id} className="block break-all text-sm text-emerald-300" onClick={() => { setSelectedExecution(row.id); setParams({ tab: 'Workflows' }); }}>{row.id} · {row.state}</button>)}
          {!rows.some((row) => row.agent_id === activeAgent.id) && <p className="text-sm text-slate-400">No executions in the latest 100 visible records.</p>}
        </section>}
        {administrator && <div id="register-agent"><AgentForm key={editingAgent ? activeAgent?.id : 'new'} initial={editingAgent ? activeAgent : undefined} busy={busy} onSave={(configuration) => act(async () => {
          if (editingAgent && activeAgent) { await agentApi.update(activeAgent.id, configuration); setEditingAgent(false); setSuccess('Agent permissions updated.'); }
          else { const result = await agentApi.register(configuration); setNewCredential(result.data.credential); setSelectedAgent(result.data.agent.id); setSuccess('Scoped agent registered.'); }
        })} /></div>}
        {!administrator && <p className="text-sm text-slate-400">Only organization administrators can register or configure agents.</p>}
      </>}
      {tab === 'Policies' && <>
        <DataTable label="Gateway policies" rows={policies.data?.data.results || []} rowKey={(row) => row.id} emptyTitle="No gateway policies" emptyDescription="Executions fail closed until an authorized reviewer configures a policy." columns={[
          { key: 'name', title: 'Policy', render: (row) => row.name },
          { key: 'purposes', title: 'Purposes', render: (row) => row.permitted_purposes.join(', ') },
          { key: 'scope', title: 'Classifications', render: (row) => row.allowed_classifications.join(', ') },
          { key: 'protection', title: 'Protection / review', render: (row) => `${row.protection_action} / risk ≥ ${row.risk_threshold}${row.require_approval ? ' / always review' : ''}` },
          { key: 'edit', title: 'Action', render: (row) => reviewer ? <Button disabled={busy} className="border border-slate-600 bg-transparent" onClick={() => setEditingPolicy(row.id)}>Edit policy</Button> : 'Read only' },
        ]} />
        {reviewer && <><AgentPolicyForm key={editingPolicy || 'new'} initial={policyToEdit} busy={busy} onSave={(configuration) => act(async () => {
          if (policyToEdit) await agentApi.updatePolicy(policyToEdit.id, configuration);
          else await agentApi.createPolicy(configuration);
          setEditingPolicy(''); setSuccess('Gateway policy saved.');
        })} />{editingPolicy && <Button className="border border-slate-600 bg-transparent" onClick={() => setEditingPolicy('')}>Cancel policy editing</Button>}</>}
      </>}
      {(tab === 'Gateway' || tab === 'Workflows') && <div className="surface p-4 text-sm">
        <label htmlFor="agent-credential">Agent credential (page memory only)</label>
        <input id="agent-credential" type="password" autoComplete="off" aria-describedby="agent-credential-help" value={credential} onChange={(e) => setCredential(e.target.value)} />
        <p id="agent-credential-help" className="text-xs text-slate-400">Execution requires both your authenticated user session and the matching owner-scoped agent credential.</p>
      </div>}
      {tab === 'Gateway' && role !== 'READ_ONLY_AUDITOR' && <form className="surface space-y-4 p-5" onSubmit={(event) => { event.preventDefault(); void act(async () => {
        const response = await agentApi.execute({
          agent_id: selectedAgent, document_id: selectedDocument, operation, purpose, provider: 'ollama',
          privacy_mode: 'LOCAL_ONLY', fields: ['text'], idempotency_key: requestKey,
        }, credential);
        setSelectedExecution(response.data.id); setRequestKey(crypto.randomUUID()); setParams({ tab: 'Workflows' });
        setSuccess('Execution accepted. The workflow below shows the actual backend state.');
      }); }}>
        <h2 className="font-semibold">Create a secure request</h2>
        <p className="text-sm text-slate-400">1. Choose an active agent you own. Its permissions determine the tasks and purposes available below.</p>
        <label className="block text-sm">Registered agent<select required value={selectedAgent} onChange={(e) => {
          const next = registry.find((agent) => agent.id === e.target.value);
          setSelectedAgent(e.target.value);
          setOperation(next?.allowed_operations[0] || 'INSPECT');
          setPurpose(next?.permitted_purposes[0] || 'privacy_analysis');
          setRequestKey(crypto.randomUUID());
        }}>
          <option value="">Select an owned active agent</option>{registry.filter((agent) => agent.status === 'ACTIVE' && String(agent.owner) === String(user.data?.data.id)).map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
        </select></label>
        <p className="text-sm text-slate-400">2. Select a document you uploaded to this organization. Its classification is determined during inspection; the document list does not report processing status.</p>
        <label className="block text-sm">Uploaded document<select required value={selectedDocument} onChange={(e) => { setSelectedDocument(e.target.value); setRequestKey(crypto.randomUUID()); }}>
          <option value="">Select your organization document</option>{documents.data?.data.results.map((document) => <option key={document.id} value={document.id}>{document.original_filename} · {document.file_type}</option>)}
        </select></label>
        <Link className="text-sm text-emerald-300" to="/ai-processing">Upload a document in Privacy Studio</Link>
        <p className="text-sm text-slate-400">3. Choose an allowed task and purpose. Inspection does not call an AI model; summarization uses the configured local model after protection.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">Operation<select disabled={!activeAgent} value={activeAgent ? operation : ''} onChange={(e) => { setOperation(e.target.value); setRequestKey(crypto.randomUUID()); }}><option value="" disabled>Select an agent first</option>{activeAgent?.allowed_operations.includes('INSPECT') && <option value="INSPECT">Inspect and protect (no model required)</option>}{activeAgent?.allowed_operations.includes('SUMMARIZE') && <option value="SUMMARIZE">Summarize through local Ollama</option>}</select></label>
          <label className="text-sm">Purpose<select disabled={!activeAgent} value={activeAgent ? purpose : ''} onChange={(e) => { setPurpose(e.target.value); setRequestKey(crypto.randomUUID()); }}><option value="" disabled>Select an agent first</option>{purposes.filter((value) => activeAgent?.permitted_purposes.includes(value)).map((value) => <option key={value} value={value}>{value.replace(/_/g, ' ')}</option>)}</select></label>
        </div>
        <p className="text-xs text-slate-400">4. Submit for identity, permission, privacy and policy checks. A local model failure will never trigger cloud fallback. Inspection does not return original text or mappings.</p>
        <Button disabled={busy || !activeAgent || !activeAgent.allowed_operations.includes(operation) || !activeAgent.permitted_purposes.includes(purpose) || !selectedDocument || !credential}>{busy ? 'Submitting…' : 'Execute Through Privacy Gateway'}</Button>
      </form>}
      {(tab === 'Workflows' || tab === 'Command Center') && <>
        <DataTable label="Agent executions" rows={rows} rowKey={(row) => row.id} emptyTitle="No executions yet" emptyDescription="Use the gateway to run a task against one of your uploaded documents." columns={[
          { key: 'id', title: 'Execution', render: (row) => <button className="text-emerald-300 underline" onClick={() => { setSelectedExecution(row.id); setParams({ tab: 'Workflows' }); }}>{row.id.slice(0, 8)}</button> },
          { key: 'operation', title: 'Task / purpose', render: (row) => `${row.operation} / ${row.purpose}` },
          { key: 'state', title: 'State', render: (row) => <span className={row.state === 'COMPLETED' ? 'text-emerald-300' : row.state === 'BLOCKED' || row.state === 'FAILED' ? 'text-red-300' : 'text-emerald-300'}>{row.state}</span> },
          { key: 'decision', title: 'Gateway decision', render: (row) => row.decision },
          { key: 'time', title: 'Created', render: (row) => new Date(row.created_at).toLocaleString() },
        ]} />
        <p className="text-xs text-slate-500">Latest 100 authorized execution records. Polling every 5 seconds; no fabricated activity.</p>
      </>}
      {tab === 'Workflows' && activeExecution && <section className="surface space-y-5 p-5" aria-label="Execution detail">
        <h2 className="break-all text-lg font-semibold">Execution {activeExecution.id}</h2>
        <p className="text-sm text-slate-300">Agent: {registry.find((agent) => agent.id === activeExecution.agent_id)?.name || activeExecution.agent_id} · Task: {activeExecution.operation} · Document ID: {activeExecution.document_id}</p>
        <p className="text-sm">{activeExecution.state} · {activeExecution.decision} · {activeExecution.step_count} steps · {activeExecution.privacy_mode}</p>
        {activeExecution.error_code && <div role="alert" className="text-sm text-red-300"><p>{executionError(activeExecution.error_code)}</p><details className="mt-2 text-xs"><summary>Technical details</summary><p>{activeExecution.error_code}</p></details></div>}
        <div className="flex flex-wrap gap-3">
          {!terminal.includes(activeExecution.state) && <Button disabled={busy} className="border border-slate-600 bg-transparent" onClick={() => runAction(activeExecution, 'cancel')}>Cancel execution</Button>}
          {activeExecution.state === 'WAITING_FOR_APPROVAL' && <><Link className="text-emerald-300" to="/agents?tab=Approvals">Open human approval queue</Link>{activeExecution.approval?.status === 'APPROVED' && <Button disabled={busy || !credential} onClick={() => runAction(activeExecution, 'resume')}>Resume approved execution</Button>}</>}
          {activeExecution.state === 'FAILED' && ['LOCAL_EXECUTOR_UNAVAILABLE', 'EXECUTION_INTERRUPTED'].includes(activeExecution.error_code) && activeExecution.retry_count < 1 && !activeExecution.messages.some((message) => message.task_type === 'FORWARD') && <Button disabled={busy || !credential} onClick={() => runAction(activeExecution, 'retry')}>Retry interrupted pre-forward execution</Button>}
        </div>
        {activeExecution.summary.classification && <div className="grid gap-3 sm:grid-cols-3">
          <MetricCard title="Classification" value={activeExecution.summary.classification} />
          <MetricCard title="Contextual risk" value={activeExecution.summary.risk?.risk_score ?? 'Not available'} />
          <MetricCard title="Verification" value={activeExecution.summary.verification_status || 'Not available'} />
        </div>}
        <p className="text-sm text-slate-400">{activeExecution.summary.risk?.reasoning}</p>
        {activeExecution.summary.protection_actions && <p className="text-sm">Protection: {activeExecution.summary.protection_actions.join(', ') || 'No configured findings required transformation'}</p>}
        {activeExecution.summary.policy_evaluation && <p className="text-sm">Policy: {activeExecution.summary.policy_evaluation.result} · {activeExecution.summary.policy_evaluation.explanations.join(' ')}</p>}
        {activeExecution.response_text && <div className="rounded-lg border border-emerald-500/30 p-4"><h3 className="font-medium">Verified local model response</h3><p className="mt-2 whitespace-pre-wrap break-words text-sm">{activeExecution.response_text}</p></div>}
        {activeExecution.operation === 'SUMMARIZE' && activeExecution.response_expires_at && <p className="text-xs text-slate-400">Response access expires at {new Date(activeExecution.response_expires_at).toLocaleString()}. API access expires automatically; run the documented cleanup command to remove stored text. Audit metadata is retained.</p>}
        <DataTable label="Safe execution findings" rows={activeExecution.summary.findings || []} rowKey={(row) => `${row.safe_reference}-${row.entity_type}`} emptyTitle="No findings recorded in this execution" columns={[
          { key: 'entity', title: 'Entity', render: (row) => row.entity_type },
          { key: 'reference', title: 'Safe reference', render: (row) => row.safe_reference },
          { key: 'confidence', title: 'Recognizer confidence', render: (row) => row.confidence.toFixed(2) },
          { key: 'explanation', title: 'Evidence', render: (row) => row.explanation },
        ]} />
        <h3 className="font-medium">Gateway progress and evidence</h3>
        <p className="text-xs text-slate-400">Only steps recorded by the backend are shown. A missing step has not been reported as complete.</p>
        <ol className="space-y-3 border-l border-emerald-500/30 pl-4">{activeExecution.messages.map((message) => <li key={message.id} className="text-sm">
          <p>{message.sequence}. {stepDescriptions[message.task_type] || message.task_type.replace(/_/g, ' ')} · {message.status.replace(/_/g, ' ')}</p>
          <details className="text-xs text-slate-400"><summary>Technical evidence · {new Date(message.timestamp).toLocaleTimeString()}</summary><p className="break-all">{message.sender_agent_id} → {message.receiver_agent_id} · {message.task_type} · {message.input_reference} → {message.output_reference}</p></details>
        </li>)}</ol>
      </section>}
      {tab === 'Approvals' && (reviewer ? <>
        <p className="text-sm text-slate-400">Approving lets the requester resume the checks; it does not release data immediately. Rejecting prevents that request from continuing. The requester cannot review their own request.</p>
        <label className="block text-sm">Review reason (required for each decision)<textarea maxLength={500} value={reviewReason} onChange={(e) => setReviewReason(e.target.value)} /></label>
        <DataTable label="Agent approval queue" rows={approvals.data?.data.results || []} rowKey={(row) => row.id} emptyTitle="No agent approval requests" columns={[
          { key: 'id', title: 'Execution / requester', render: (row) => <span className="break-all">{row.id} / {row.requested_by_id}</span> },
          { key: 'resource', title: 'Agent / document', render: (row) => <span className="break-all">{registry.find((agent) => agent.id === row.agent_id)?.name || row.agent_id} / {row.document_id}</span> },
          { key: 'state', title: 'Decision / expiry', render: (row) => `${row.approval?.status} / ${row.approval ? new Date(row.approval.expires_at).toLocaleString() : ''}` },
          { key: 'risk', title: 'Risk / verification', render: (row) => `${row.summary.risk?.risk_score ?? 'Unavailable'} / ${row.summary.verification_status || 'Unavailable'}` },
          { key: 'explanation', title: 'Policy explanation', render: (row) => row.summary.policy_evaluation?.explanations.join(' ') || 'Review required by the active policy.' },
          { key: 'details', title: 'Details', render: (row) => <button className="text-emerald-300 underline" onClick={() => { setSelectedExecution(row.id); setParams({ tab: 'Workflows' }); }}>View request</button> },
          { key: 'action', title: 'Review', render: (row) => row.approval?.status === 'PENDING' ? String(row.requested_by_id) === String(user.data?.data.id) ? 'A different authorized reviewer is required.' : <div className="flex gap-2">{(['APPROVED', 'REJECTED'] as const).map((decision) => <Button key={decision} disabled={busy || reviewReason.trim().length < 8 || Date.parse(row.approval!.expires_at) <= Date.now()} onClick={() => void act(async () => {
            await agentApi.decide(row.approval!.id, decision, reviewReason); setReviewReason(''); setSuccess(`Review ${decision.toLowerCase()}. The requester must explicitly resume an approved execution.`);
          })}>{decision === 'APPROVED' ? 'Approve' : 'Reject'}</Button>)}</div> : row.approval?.reason || 'No pending action' },
        ]} />
      </> : <EmptyState title="Authorized reviewer role required" description="Only active organization administrators or privacy officers may decide agent approvals. Agents and requesters cannot self-approve." />)}
      {tab === 'Audit' && <>
        <label className="block text-sm">Filter loaded audit events<input value={auditFilter} onChange={(e) => setAuditFilter(e.target.value)} placeholder="e.g. AGENT_EXECUTION" /></label>
        <div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Recorded date<input type="date" value={auditDate} onChange={(e) => setAuditDate(e.target.value)} /></label><label className="text-sm">Result contains<input value={auditResult} onChange={(e) => setAuditResult(e.target.value)} placeholder="e.g. DENY" /></label></div>
        <DataTable label="Agent audit evidence" rows={(audit.data?.data.results || []).filter((row) => row.event_type.includes(auditFilter.toUpperCase()) && (!auditDate || row.timestamp.slice(0, 10) === auditDate) && row.result.toUpperCase().includes(auditResult.toUpperCase()))} rowKey={(row) => row.id} emptyTitle="No matching agent audit events" columns={[
          { key: 'event', title: 'Event', render: (row) => row.event_type },
          { key: 'result', title: 'Result', render: (row) => row.result },
          { key: 'ref', title: 'Resource reference', render: (row) => <span className="break-all">{row.resource_reference}</span> },
          { key: 'time', title: 'Recorded', render: (row) => new Date(row.timestamp).toLocaleString() },
        ]} /><p className="text-xs text-slate-400">Latest 200 authorized agent events. Date filtering uses the recorded UTC date. Agent, operation and policy-decision filters are not available in this audit response. Shared enterprise audit chain; no raw content, credentials, mappings or provider payloads are logged.</p>
      </>}
      <ConfirmDialog open={!!confirmAgent} onOpenChange={(open) => { if (!open) setConfirmAgent(null); }} title="Disable agent and revoke its credential?" description="New executions will be denied. In-flight executions recheck identity before forwarding and release." confirmLabel="Disable agent" pending={busy} onConfirm={() => void act(async () => {
        if (confirmAgent) await agentApi.disable(confirmAgent.id);
        setConfirmAgent(null); setCredential(''); setSuccess('Agent disabled and credential revoked.');
      })} />
      <ConfirmDialog open={!!rotateAgent} onOpenChange={(open) => { if (!open) setRotateAgent(null); }} title="Rotate this agent credential?" description={rotateAgent?.default_code ? 'The previous server-managed credential will stop working immediately. No secret is displayed.' : 'The previous credential will stop working immediately. Save the new credential securely; it is shown only once.'} confirmLabel="Rotate credential" pending={busy} onConfirm={() => void act(async () => {
        if (rotateAgent) { const result = await agentApi.rotate(rotateAgent.id); if (result.data.credential) setNewCredential(result.data.credential); setCredential(''); setSuccess('Previous credential revoked.'); }
        setRotateAgent(null);
      })} />
    </div>
  </PageContainer>;
}
