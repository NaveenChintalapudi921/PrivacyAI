import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { isAxiosError } from 'axios';
import { useCurrentUser } from '@hooks/useAuth';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { agentApi } from '@services/api/agentApi';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { Button } from '@components/ui/button';
import { ArrowRight, Clock3, LockKeyhole, ShieldCheck } from 'lucide-react';

type ReviewItem = {
  id: string;
  kind: 'document' | 'agent';
  document: string;
  requester: string | number;
  risk: string | number;
  reason: string;
  separationRequired: boolean;
  expiresAt?: string;
  status: string;
  executionState?: string;
  requesterName?: string;
  agentName?: string;
  documentName?: string;
  organizationName?: string;
  operation?: string;
  requestedAt?: string;
  decisionReason?: string;
  executionId?: string;
};

export function ApprovalsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedId = searchParams.get('request');
  const organizationId = useActiveOrganization();
  const user = useCurrentUser();
  const queryClient = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [filter, setFilter] = useState<'all' | 'ready' | 'APPROVED' | 'REJECTED' | 'EXPIRED'>('all');
  const [now, setNow] = useState(Date.now);
  const memberships = useQuery({
    queryKey: ['agentMemberships', organizationId],
    queryFn: () => enterpriseApi.memberships(organizationId), enabled: !!organizationId && !!user.data,
  });
  const role = memberships.data?.data.results.find((item) =>
    String(item.user) === String(user.data?.data.id) && item.is_active,
  )?.role;
  const canReview = role === 'ORGANIZATION_ADMIN' || role === 'PRIVACY_OFFICER';
  const documentReviews = useQuery({
    queryKey: ['documentApprovals', organizationId, 'history'], queryFn: () => enterpriseApi.reviews('all'),
    enabled: canReview, refetchInterval: 10_000,
  });
  const agentReviews = useQuery({
    queryKey: ['agentApprovals', organizationId], queryFn: () => agentApi.approvals(),
    enabled: !!role, refetchInterval: 10_000,
  });
  const requestedReview = useQuery({
    queryKey: ['agentApproval', organizationId, requestedId],
    queryFn: () => agentApi.approval(requestedId!),
    enabled: !!role && !!requestedId, refetchInterval: 10_000, retry: false,
  });
  const agentItems = agentReviews.data?.data.results || [];
  const linkedItem = requestedReview.data?.data;
  const agentItemsWithDetail = linkedItem
    ? [...agentItems.filter((item) => item.approval?.id !== linkedItem.approval?.id), linkedItem]
    : agentItems;
  const reviews: ReviewItem[] = [
    ...(canReview ? documentReviews.data?.data.results || [] : []).map((item): ReviewItem => ({
      id: item.id, kind: 'document', document: item.document_id,
      requester: item.requester_id, risk: `${item.risk_level} (${item.risk_score})`,
      reason: item.policy_hold_codes.map((code) => code.replace(/_/g, ' ').toLowerCase()).join(', '),
      separationRequired: item.separation_of_duties_required,
      status: item.status, requestedAt: item.requested_at, decisionReason: item.decision_reason,
    })),
    ...agentItemsWithDetail.filter((item) =>
      item.approval,
    ).map((item): ReviewItem => ({
      id: item.approval!.id, kind: 'agent', document: item.document_id || item.document_ids?.[0] || '',
      requester: item.requested_by_id, risk: item.summary.risk?.risk_score ?? 'Not reported',
      reason: item.summary.approval_reasons?.join(' ') || 'An organization policy requires independent human review. The detailed trigger was not recorded for this older task.',
      separationRequired: true, expiresAt: item.approval!.expires_at,
      status: item.approval!.status, executionState: item.state,
      requesterName: item.requester_name, agentName: item.agent_name,
      documentName: item.document_name, organizationName: item.organization_name,
      operation: item.operation, requestedAt: item.created_at,
      decisionReason: item.approval!.reason, executionId: item.id,
    })),
  ];
  const isSelfBlocked = (item: ReviewItem) =>
    item.separationRequired && String(item.requester) === String(user.data?.data.id);
  const isExpired = (item: ReviewItem, at = now) => item.executionState === 'WAITING_FOR_APPROVAL' &&
    !!item.expiresAt && Date.parse(item.expiresAt) <= at;
  const isPending = (item: ReviewItem) => item.status === 'PENDING' &&
    (item.kind === 'document' || item.executionState === 'WAITING_FOR_APPROVAL');
  const nextExpiry = Math.min(...reviews.map((item) => Date.parse(item.expiresAt || '')).filter((expiry) => expiry > now));
  useEffect(() => {
    if (!Number.isFinite(nextExpiry)) return;
    const timer = window.setTimeout(
      () => setNow(Date.now()),
      Math.max(0, Math.min(nextExpiry - Date.now(), 2_147_483_647)),
    );
    return () => window.clearTimeout(timer);
  }, [nextExpiry, now]);
  const readyReviews = reviews.filter((item) => canReview && isPending(item) && !isSelfBlocked(item) && !isExpired(item));
  const matchesFilter = (item: ReviewItem) => filter === 'all' || (filter === 'ready'
    ? readyReviews.includes(item) : filter === 'EXPIRED' ? isExpired(item) : item.status === filter && !isExpired(item));
  const visibleReviews = reviews.filter((item) => requestedId ? item.kind === 'agent' && item.id === requestedId : matchesFilter(item));

  const decide = async (item: ReviewItem, decision: 'APPROVED' | 'REJECTED') => {
    const key = `${organizationId}:${item.kind}:${item.id}`;
    const reason = reasons[key]?.trim();
    if (busy || !canReview || !isPending(item) || isSelfBlocked(item) || !reason || reason.length < 8) return;
    if (isExpired(item, Date.now())) {
      setNow(Date.now());
      setError('This approval has expired. The requester must start a new task before it can be reviewed.');
      return;
    }
    setBusy(true); setError(''); setMessage('');
    try {
      if (item.kind === 'agent') await agentApi.decide(item.id, decision, reason);
      else await enterpriseApi.decideReview(item.id, decision, reason);
      setMessage(decision === 'APPROVED'
        ? 'Decision recorded. The requester can resume an approved agent task; document downloads remain subject to release checks.'
        : 'Request rejected. Restricted output remains blocked.');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['documentApprovals', organizationId] }),
        queryClient.invalidateQueries({ queryKey: ['agentApprovals', organizationId] }),
        queryClient.invalidateQueries({ queryKey: ['agentApproval', organizationId, requestedId] }),
      ]);
    } catch (caught) {
      setError(isAxiosError(caught) && caught.response?.status === 403
        ? 'You cannot review this request. Your role or separation-of-duties requirements prevent the decision.'
        : 'The decision could not be recorded. Refresh the queue and check whether it expired or was already decided.');
    } finally { setBusy(false); }
  };

  return <PageContainer>
    <PageHeader title="Approvals" subtitle="Understand what needs review, explain your decision, and keep sensitive information protected." />
    <div key={organizationId} className="page-content space-y-4">
      {!organizationId && <EmptyState title="Choose an organization" description="Select your organization to view its review workflow." />}
      {memberships.isLoading && <LoadingSpinner text="Checking review permissions..." />}
      {memberships.isError && <ErrorState message="Review permissions could not be loaded." retry={() => void memberships.refetch()} />}
      {organizationId && role && !canReview && <section className="surface space-y-3 p-5">
        <h2 className="font-semibold">Reviews are handled by your privacy team</h2>
        <p className="text-sm text-slate-400">Organization admins and privacy officers can approve or reject requests. You can track your document review state in Privacy Reports and resume an approved task in Agent Workspace.</p>
        <div className="flex gap-4 text-sm"><Link to="/reports">My privacy reports</Link><Link to="/workspace">My agent tasks</Link></div>
      </section>}
      {role && <>
        <section className="rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-5 sm:p-6">
          <div className="flex items-start gap-3"><ShieldCheck aria-hidden="true" className="mt-1 h-6 w-6 shrink-0 text-emerald-300" /><div>
            <h2 className="font-semibold">Independent review, clear decisions</h2>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">You can enter a decision reason only for a current request you are allowed to review. Your own requests need another authorized reviewer when separation of duties applies. Expired requests need a new task, not an approval.</p>
          </div></div>
        </section>
        {agentReviews.data && <div className="flex flex-wrap gap-2" aria-label="Filter approval requests">
          {([
            ['all', `All requests (${reviews.length})`],
            ['ready', `Ready for your review (${readyReviews.length})`],
            ['APPROVED', 'Approved'], ['REJECTED', 'Rejected'], ['EXPIRED', 'Expired'],
          ] as const).map(([value, label]) => <button key={value} type="button" aria-pressed={!requestedId && filter === value} onClick={() => { setSearchParams({}); setFilter(value); }} className={`rounded-full border px-4 py-2 text-sm ${!requestedId && filter === value ? 'border-emerald-400 bg-emerald-500/15 text-emerald-200' : 'border-slate-700 text-slate-300'}`}>{label}</button>)}
        </div>}
        {requestedId && <p className="text-sm">Showing the linked approval request. <button className="text-emerald-300 underline" onClick={() => setSearchParams({})}>Show all requests</button></p>}
        {requestedReview.isLoading && <LoadingSpinner text="Loading this approval request..." />}
        {requestedReview.isError && <ErrorState message="This approval request is unavailable in your active organization or you do not have access." retry={() => void requestedReview.refetch()} />}
        {(documentReviews.isLoading || agentReviews.isLoading) && <LoadingSpinner text="Loading review requests..." />}
        {documentReviews.isError && <ErrorState message="Document approval requests could not be loaded." retry={() => void documentReviews.refetch()} />}
        {agentReviews.isError && <ErrorState message="Agent approval requests could not be loaded." retry={() => void agentReviews.refetch()} />}
        {error && <ErrorState message={error} />}
        {message && <p role="status" className="rounded-lg border border-emerald-500/30 p-4 text-sm">{message}</p>}
        {(!canReview || documentReviews.data) && agentReviews.data && !reviews.length && <EmptyState title="No approval requests" description="Requests appear here only when an actual task or document is held for review." />}
        {!requestedId && !!reviews.length && !visibleReviews.length && <EmptyState title={filter === 'ready' ? 'No requests you can decide' : 'No requests in this category'} description="Check All requests for the current review status." />}
        {visibleReviews.map((item) => {
          const key = `${organizationId}:${item.kind}:${item.id}`;
          const selfBlocked = isSelfBlocked(item);
          const expired = isExpired(item);
          const canDecide = canReview && isPending(item) && !selfBlocked && !expired;
          const disabled = busy || selfBlocked || expired || (reasons[key]?.trim().length || 0) < 8;
          const fieldId = `reason-${item.kind}-${item.id}`;
          return <article key={key} className="surface overflow-hidden" aria-label={`${item.kind} approval`}>
            <div className="space-y-5 p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><p className="mb-1 text-xs font-medium uppercase tracking-wider text-slate-400">{item.kind === 'agent' ? 'Agent governance' : 'Document protection'}</p><h2 className="text-lg font-semibold">{item.kind === 'agent' ? 'Agent task approval' : 'Protected document release'}</h2></div>
                <span className={`rounded-full border px-3 py-1 text-xs font-medium ${!canDecide ? 'border-amber-500/30 bg-amber-500/10 text-amber-200' : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'}`}>{expired ? 'Expired' : item.status === 'APPROVED' ? item.executionState === 'WAITING_FOR_APPROVAL' ? 'Approved — Ready to Resume' : 'Approved' : item.status === 'REJECTED' ? 'Rejected' : selfBlocked || !canReview ? 'Another reviewer needed' : !isPending(item) ? 'Task closed' : 'Ready for review'}</span>
              </div>
              <dl className="grid gap-4 rounded-xl bg-slate-900/60 p-4 text-sm sm:grid-cols-2">
                <div className="sm:col-span-2"><dt className="text-xs text-slate-400">Request ID</dt><dd className="mt-1 break-all font-mono text-xs">{item.id}</dd></div>
                <div className="sm:col-span-2"><dt className="text-xs text-slate-400">Document</dt><dd className="mt-1 break-all text-sm">{item.documentName || item.document}</dd></div>
                <div><dt className="text-xs text-slate-400">Requested by</dt><dd className="mt-1">{String(item.requester) === String(user.data?.data.id) ? 'You' : item.requesterName || `User ID: ${item.requester}`}</dd></div>
                <div><dt className="text-xs text-slate-400">Rule-based privacy risk</dt><dd className="mt-1 font-medium">{item.risk}</dd></div>
                {item.agentName && <div><dt className="text-xs text-slate-400">Agent</dt><dd className="mt-1">{item.agentName}</dd></div>}
                {item.organizationName && <div><dt className="text-xs text-slate-400">Organization</dt><dd className="mt-1">{item.organizationName}</dd></div>}
                {item.operation && <div><dt className="text-xs text-slate-400">Requested operation</dt><dd className="mt-1">{item.operation}</dd></div>}
                {item.requestedAt && <div><dt className="text-xs text-slate-400">Submitted</dt><dd className="mt-1">{new Date(item.requestedAt).toLocaleString()}</dd></div>}
              </dl>
              <div><h3 className="text-sm font-medium">Policy context</h3><p className="mt-2 text-sm leading-6 text-slate-300">{item.reason}</p><p className="mt-1 text-xs text-slate-400">A human review may also be required by the configured risk threshold or approval rule.</p></div>
              {item.expiresAt && <p className="flex items-center gap-2 text-xs text-slate-400"><Clock3 aria-hidden="true" className="h-4 w-4 shrink-0" />Expires: {new Date(item.expiresAt).toLocaleString()}</p>}
              {!isPending(item) && !expired ? <div className="space-y-3 rounded-xl border border-slate-700 p-4">
                <h3 className="font-medium">{item.status === 'APPROVED' ? 'Approved' : item.status === 'REJECTED' ? 'Request Rejected' : 'This task is no longer awaiting a decision'}</h3>
                {item.decisionReason && <p className="whitespace-pre-wrap break-words text-sm text-slate-300">Reviewer reason: {item.decisionReason}</p>}
                {item.status === 'APPROVED' && <p className="text-sm text-slate-400">Approval does not complete execution. The requester must resume the task; all gateway checks run again.</p>}
                {item.executionId && <Link className="inline-block text-sm" to={`/workspace?execution=${item.executionId}`}>View task in Agent Workspace</Link>}
              </div> : !canDecide ? <div id={`${fieldId}-locked`} className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4">
                <div className="flex gap-3"><LockKeyhole aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" /><div className="space-y-2">
                  <h3 className="text-sm font-semibold text-amber-200">{expired ? 'This request can no longer be reviewed' : selfBlocked ? 'You cannot review your own request' : 'An authorized reviewer is required'}</h3>
                  {selfBlocked && <p className="text-sm leading-6 text-slate-300">A different authorized reviewer must decide this request.</p>}
                  {expired && <p className="text-sm leading-6 text-slate-300">This approval has expired and cannot be granted.</p>}
                  <p className="text-sm leading-6 text-slate-400">{expired ? 'The requester must start a new task, then ask another organization admin or privacy officer to review it before it expires.' : 'Ask another organization admin or privacy officer to sign in, select this organization, and open Approvals.'}</p>
                  <p className="text-xs text-amber-200">The reason field is unavailable because a decision is not permitted.</p>
                  <Link to={item.kind === 'agent' ? '/workspace' : '/reports'} className="inline-flex items-center gap-2 text-sm">{item.kind === 'agent' ? 'Return to Agent Workspace' : 'Open privacy reports'}<ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>
                </div></div>
              </div> : <div className="space-y-2">
                <label htmlFor={fieldId} className="block text-sm font-medium">Decision reason (at least 8 characters)</label>
                <textarea id={fieldId} rows={4} maxLength={500} disabled={busy} aria-describedby={`${fieldId}-help`} placeholder="Explain what you reviewed and why you are approving or rejecting this request." className="block min-h-[120px] w-full resize-y p-3 text-sm leading-6 disabled:opacity-50" value={reasons[key] || ''} onChange={(event) => setReasons((previous) => ({ ...previous, [key]: event.target.value }))} />
                <div id={`${fieldId}-help`} className="flex flex-wrap justify-between gap-2 text-xs text-slate-400"><span>At least 8 characters. Your reason is saved with the decision.</span><span>{(reasons[key] || '').length}/500</span></div>
              </div>}
            </div>
            {canDecide && <div className="flex flex-wrap items-center gap-3 border-t border-slate-700 bg-slate-900/30 px-5 py-4 sm:px-6">
              <Button type="button" disabled={disabled} aria-describedby={`${fieldId}-help`} className="bg-emerald-600 text-white" onClick={() => void decide(item, 'APPROVED')}>Approve Request</Button>
              <Button type="button" disabled={disabled} aria-describedby={`${fieldId}-help`} className="border-rose-500/40 bg-rose-500/10 text-rose-200" onClick={() => void decide(item, 'REJECTED')}>Reject Request</Button>
              <span className="text-xs text-slate-400">{busy ? 'Recording decision...' : disabled ? 'Enter a reason of at least 8 characters to enable Approve and Reject.' : 'Approval never bypasses privacy or release checks.'}</span>
            </div>}
          </article>;
        })}
        <p className="text-xs text-slate-400">Document requests and the latest 100 agent reviews are shown. Risk scores are heuristic indicators, not probabilities.</p>
      </>}
    </div>
  </PageContainer>;
}
