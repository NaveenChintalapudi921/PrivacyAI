import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { isAxiosError } from 'axios';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  Eye,
  FileCheck2,
  LockKeyhole,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
  XCircle,
} from 'lucide-react';
import { useCurrentUser, useEffectivePermissions } from '@hooks/useAuth';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { agentApi } from '@services/api/agentApi';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { Button } from '@components/ui/button';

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

function getRiskMeta(risk: string | number) {
  const text = String(risk).toLowerCase();
  if (text.includes('critical')) return { label: 'Critical', cls: 'border-red-200 bg-red-50 text-red-700' };
  if (text.includes('high')) return { label: 'High', cls: 'border-orange-200 bg-orange-50 text-orange-700' };
  if (text.includes('medium')) return { label: 'Medium', cls: 'border-amber-200 bg-amber-50 text-amber-700' };
  if (text.includes('low')) return { label: 'Low', cls: 'border-emerald-200 bg-emerald-50 text-emerald-700' };
  return { label: String(risk || 'Not reported'), cls: 'border-slate-200 bg-slate-50 text-slate-700' };
}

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
  const [filter, setFilter] = useState<'all' | 'PENDING' | 'ready' | 'APPROVED' | 'REJECTED' | 'EXPIRED'>('all');
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('all');
  const [selectedItem, setSelectedItem] = useState<ReviewItem | null>(null);
  const [now, setNow] = useState(Date.now);

  const effectivePerms = useEffectivePermissions(!!organizationId && !!user.data);
  const role = effectivePerms.data?.roles?.[0];
  const permissions = effectivePerms.data?.permissions ?? [];
  const canApproveAgent = permissions.includes('agent.approve');
  const canReviewDocument = permissions.includes('document.review');
  const canReview = canApproveAgent || canReviewDocument;

  const documentReviews = useQuery({
    queryKey: ['documentApprovals', organizationId, 'history'],
    queryFn: () => enterpriseApi.reviews('all'),
    enabled: canReviewDocument,
    refetchInterval: 10_000,
  });
  const agentReviews = useQuery({
    queryKey: ['agentApprovals', organizationId],
    queryFn: () => agentApi.approvals(),
    enabled: !!role,
    refetchInterval: 10_000,
  });
  const requestedReview = useQuery({
    queryKey: ['agentApproval', organizationId, requestedId],
    queryFn: () => agentApi.approval(requestedId!),
    enabled: !!role && !!requestedId,
    refetchInterval: 10_000,
    retry: false,
  });

  const agentItems = agentReviews.data?.data.results || [];
  const linkedItem = requestedReview.data?.data;
  const agentItemsWithDetail = linkedItem
    ? [...agentItems.filter((item) => item.approval?.id !== linkedItem.approval?.id), linkedItem]
    : agentItems;

  const reviews: ReviewItem[] = [
    ...(canReviewDocument ? documentReviews.data?.data.results || [] : []).map((item): ReviewItem => ({
      id: item.id,
      kind: 'document',
      document: item.document_id,
      requester: item.requester_id,
      risk: `${item.risk_level} (${item.risk_score})`,
      reason: item.policy_hold_codes.map((code) => code.replace(/_/g, ' ').toLowerCase()).join(', '),
      separationRequired: item.separation_of_duties_required,
      status: item.status,
      requestedAt: item.requested_at,
      decisionReason: item.decision_reason,
    })),
    ...agentItemsWithDetail
      .filter((item) => item.approval)
      .map((item): ReviewItem => ({
        id: item.approval!.id,
        kind: 'agent',
        document: item.document_id || item.document_ids?.[0] || '',
        requester: item.requested_by_id,
        risk: item.summary.risk?.risk_score ?? 'Not reported',
        reason: item.summary.approval_reasons?.join(' ') || 'An organization policy requires independent human review.',
        separationRequired: true,
        expiresAt: item.approval!.expires_at,
        status: item.approval!.status,
        executionState: item.state,
        requesterName: item.requester_name,
        agentName: item.agent_name,
        documentName: item.document_name,
        organizationName: item.organization_name,
        operation: item.operation,
        requestedAt: item.created_at,
        decisionReason: item.approval!.reason,
        executionId: item.id,
      })),
  ];

  const isSelfBlocked = (item: ReviewItem) =>
    item.separationRequired && String(item.requester) === String(user.data?.data.id);
  const isExpired = (item: ReviewItem, at = now) =>
    item.executionState === 'WAITING_FOR_APPROVAL' && !!item.expiresAt && Date.parse(item.expiresAt) <= at;
  const isPending = (item: ReviewItem) =>
    item.status === 'PENDING' && (item.kind === 'document' || item.executionState === 'WAITING_FOR_APPROVAL');

  const nextExpiry = Math.min(...reviews.map((item) => Date.parse(item.expiresAt || '')).filter((expiry) => expiry > now));
  useEffect(() => {
    if (!Number.isFinite(nextExpiry)) return;
    const timer = window.setTimeout(
      () => setNow(Date.now()),
      Math.max(0, Math.min(nextExpiry - Date.now(), 2_147_483_647)),
    );
    return () => window.clearTimeout(timer);
  }, [nextExpiry, now]);

  const canDecideItem = (item: ReviewItem) =>
    item.kind === 'agent' ? canApproveAgent : canReviewDocument;
  const readyReviews = reviews.filter((item) => canDecideItem(item) && isPending(item) && !isSelfBlocked(item) && !isExpired(item));
  const pendingCount = reviews.filter((item) => isPending(item) && !isExpired(item)).length;
  const approvedCount = reviews.filter((item) => item.status === 'APPROVED').length;
  const expiredOrRejectedCount = reviews.filter((item) => item.status === 'REJECTED' || isExpired(item)).length;

  const matchesFilter = (item: ReviewItem) => {
    if (filter === 'PENDING') return isPending(item) && !isExpired(item);
    if (filter === 'ready') return readyReviews.includes(item);
    if (filter === 'EXPIRED') return isExpired(item);
    if (filter !== 'all') return item.status === filter && !isExpired(item);
    return true;
  };

  const matchesSearch = (item: ReviewItem) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (
      item.id.toLowerCase().includes(q) ||
      (item.documentName || item.document).toLowerCase().includes(q) ||
      (item.requesterName || String(item.requester)).toLowerCase().includes(q) ||
      (item.agentName || '').toLowerCase().includes(q)
    );
  };

  const matchesRisk = (item: ReviewItem) => {
    if (riskFilter === 'all') return true;
    return getRiskMeta(item.risk).label.toLowerCase() === riskFilter;
  };

  const visibleReviews = reviews.filter((item) =>
    requestedId ? item.kind === 'agent' && item.id === requestedId : matchesFilter(item) && matchesSearch(item) && matchesRisk(item),
  );

  const decide = async (item: ReviewItem, decision: 'APPROVED' | 'REJECTED') => {
    const key = `${organizationId}:${item.kind}:${item.id}`;
    const reason = reasons[key]?.trim();
    if (busy || !canDecideItem(item) || !isPending(item) || isSelfBlocked(item) || !reason || reason.length < 8) return;
    if (isExpired(item, Date.now())) {
      setNow(Date.now());
      setError('This approval has expired. The requester must start a new task before it can be reviewed.');
      return;
    }
    setBusy(true);
    setError('');
    setMessage('');
    try {
      if (item.kind === 'agent') await agentApi.decide(item.id, decision, reason);
      else await enterpriseApi.decideReview(item.id, decision, reason);
      setMessage(
        decision === 'APPROVED'
          ? 'Decision recorded. The requester can resume an approved agent task; document downloads remain subject to release checks.'
          : 'Request rejected. Restricted output remains blocked.',
      );
      setSelectedItem(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['documentApprovals', organizationId] }),
        queryClient.invalidateQueries({ queryKey: ['agentApprovals', organizationId] }),
        queryClient.invalidateQueries({ queryKey: ['agentApproval', organizationId, requestedId] }),
      ]);
    } catch (caught) {
      setError(
        isAxiosError(caught) && caught.response?.status === 403
          ? 'You cannot review this request. Your role or separation-of-duties requirements prevent the decision.'
          : 'The decision could not be recorded. Refresh the queue and check whether it expired or was already decided.',
      );
    } finally {
      setBusy(false);
    }
  };

  const refreshAll = () => {
    void Promise.all([documentReviews.refetch(), agentReviews.refetch(), requestedReview.refetch()]);
  };

  const dataLoading = effectivePerms.isLoading || documentReviews.isLoading || agentReviews.isLoading;
  const hasApiError = documentReviews.isError || agentReviews.isError;

  return (
    <PageContainer>
      <PageHeader
        title="Approval Center"
        subtitle="Review, manage and track AI governance requests with transparent human oversight."
        action={
          <Button type="button" onClick={refreshAll} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      <div key={organizationId} className="page-content space-y-6">
        {!organizationId && <EmptyState title="Choose an organization" description="Select your organization to view its review workflow." />}
        {effectivePerms.isError && <ErrorState message="Review permissions could not be loaded." retry={() => void effectivePerms.refetch()} />}

        {organizationId && role && !canReview && (
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">Reviews are handled by your privacy team</h2>
            <p className="mt-1 text-sm text-slate-600">
              Organization admins and privacy officers can approve or reject requests. You can track your document review state in Privacy Reports.
            </p>
            <div className="mt-3 flex gap-4 text-sm font-medium text-emerald-700">
              <Link to="/reports" className="hover:underline">My privacy reports</Link>
              <Link to="/workspace" className="hover:underline">My agent tasks</Link>
            </div>
          </section>
        )}

        {role && (
          <>
            {/* KPI Cards */}
            {!hasApiError && (
              <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
                  <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                    <span>Total Requests</span>
                    <FileCheck2 className="h-4 w-4 text-slate-400" />
                  </div>
                  <p className="mt-2 text-2xl font-semibold text-slate-900">{dataLoading ? '—' : reviews.length}</p>
                </div>
                <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
                  <div className="flex items-center justify-between text-xs font-medium text-amber-700">
                    <span>Pending Reviews</span>
                    <Clock3 className="h-4 w-4 text-amber-500" />
                  </div>
                  <p className="mt-2 text-2xl font-semibold text-amber-700">{dataLoading ? '—' : pendingCount}</p>
                </div>
                <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
                  <div className="flex items-center justify-between text-xs font-medium text-emerald-700">
                    <span>Approved</span>
                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                  </div>
                  <p className="mt-2 text-2xl font-semibold text-emerald-700">{dataLoading ? '—' : approvedCount}</p>
                </div>
                <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
                  <div className="flex items-center justify-between text-xs font-medium text-red-700">
                    <span>Expired / Rejected</span>
                    <XCircle className="h-4 w-4 text-red-500" />
                  </div>
                  <p className="mt-2 text-2xl font-semibold text-red-700">{dataLoading ? '—' : expiredOrRejectedCount}</p>
                </div>
              </section>
            )}

            {/* Filter & Search Toolbar */}
            <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
              <div className="flex flex-wrap gap-1.5" aria-label="Filter approval requests">
                {([
                  ['all', `All Requests (${reviews.length})`],
                  ['PENDING', `Pending (${pendingCount})`],
                  ['ready', `Awaiting My Review (${readyReviews.length})`],
                  ['APPROVED', 'Approved'],
                  ['REJECTED', 'Rejected'],
                  ['EXPIRED', 'Expired'],
                ] as const).map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={!requestedId && filter === value}
                    onClick={() => { setSearchParams({}); setFilter(value); }}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      !requestedId && filter === value
                        ? 'bg-emerald-600 text-white'
                        : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search ID, document, requester..."
                    className="rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs text-slate-800 focus:border-emerald-500 focus:outline-none"
                  />
                </div>
                <select
                  aria-label="Filter by risk"
                  value={riskFilter}
                  onChange={(e) => setRiskFilter(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
                >
                  <option value="all">All risks</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
                {(search || riskFilter !== 'all' || filter !== 'all') && (
                  <button
                    type="button"
                    onClick={() => { setSearch(''); setRiskFilter('all'); setFilter('all'); setSearchParams({}); }}
                    className="text-xs font-medium text-emerald-700 hover:underline"
                  >
                    Clear filters
                  </button>
                )}
              </div>
            </section>

            {documentReviews.isError && <ErrorState message="Document approval requests could not be loaded." retry={() => void documentReviews.refetch()} />}
            {agentReviews.isError && <ErrorState message="Agent approval requests could not be loaded." retry={() => void agentReviews.refetch()} />}
            {error && <ErrorState message={error} />}
            {message && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{message}</p>}

            {dataLoading && <LoadingSpinner text="Loading review requests..." />}

            {!dataLoading && !hasApiError && !reviews.length && (
              <EmptyState title="No approval requests" description="Requests appear here only when an actual task or document is held for review." />
            )}

            {!dataLoading && !!reviews.length && !visibleReviews.length && (
              <EmptyState title="No matching requests" description="Try clearing your search or filter criteria." />
            )}

            {/* Main Approval Table */}
            {visibleReviews.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Request ID</th>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Document</th>
                      <th className="px-4 py-3">Requested By</th>
                      <th className="px-4 py-3">AI Agent</th>
                      <th className="px-4 py-3">Operation</th>
                      <th className="px-4 py-3">Privacy Risk</th>
                      <th className="px-4 py-3">Submitted</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visibleReviews.map((item) => {
                      const expired = isExpired(item);
                      const riskMeta = getRiskMeta(item.risk);
                      const statusBadge = expired
                        ? { label: 'Expired', cls: 'border-slate-200 bg-slate-100 text-slate-600' }
                        : item.status === 'APPROVED'
                          ? { label: 'Approved', cls: 'border-emerald-200 bg-emerald-50 text-emerald-700' }
                          : item.status === 'REJECTED'
                            ? { label: 'Rejected', cls: 'border-red-200 bg-red-50 text-red-700' }
                            : { label: 'Pending', cls: 'border-amber-200 bg-amber-50 text-amber-700' };
                      return (
                        <tr
                          key={`${item.kind}:${item.id}`}
                          onClick={() => setSelectedItem(item)}
                          className="cursor-pointer transition-colors hover:bg-slate-50"
                        >
                          <td className="px-4 py-3 font-mono text-[11px] text-slate-600">{item.id.slice(0, 8)}…</td>
                          <td className="px-4 py-3 font-medium text-slate-700">{item.kind === 'agent' ? 'Agent Task' : 'Document'}</td>
                          <td className="max-w-[180px] truncate px-4 py-3 text-slate-800">{item.documentName || item.document || '—'}</td>
                          <td className="px-4 py-3 text-slate-700">
                            {String(item.requester) === String(user.data?.data.id) ? 'You' : item.requesterName || String(item.requester)}
                          </td>
                          <td className="px-4 py-3 text-slate-700">{item.agentName || '—'}</td>
                          <td className="px-4 py-3 text-slate-600">{item.operation || 'Release'}</td>
                          <td className="px-4 py-3">
                            <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${riskMeta.cls}`}>
                              <AlertTriangle className="h-3 w-3" /> {riskMeta.label}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-slate-500">
                            {item.requestedAt ? new Date(item.requestedAt).toLocaleDateString() : '—'}
                          </td>
                          <td className="px-4 py-3">
                            <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${statusBadge.cls}`}>
                              {statusBadge.label}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right">
                            <button
                              type="button"
                              onClick={(e) => { e.stopPropagation(); setSelectedItem(item); }}
                              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                            >
                              <Eye className="h-3.5 w-3.5" /> View
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>

      {/* Right-Side Request Details Drawer */}
      {selectedItem && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30 backdrop-blur-[1px]" onClick={() => setSelectedItem(null)}>
          <aside
            className="flex h-full w-full max-w-lg flex-col overflow-y-auto border-l border-slate-200 bg-white p-6 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between border-b border-slate-200 pb-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
                  {selectedItem.kind === 'agent' ? 'Agent Governance' : 'Document Protection'}
                </p>
                <h2 className="mt-1 text-lg font-semibold text-slate-900">Request Details</h2>
              </div>
              <button type="button" onClick={() => setSelectedItem(null)} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
                <X className="h-5 w-5" />
              </button>
            </div>

            <dl className="mt-5 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-2">
              <div className="sm:col-span-2"><dt className="text-slate-500">Request ID</dt><dd className="mt-0.5 break-all font-mono text-slate-800">{selectedItem.id}</dd></div>
              <div className="sm:col-span-2"><dt className="text-slate-500">Document</dt><dd className="mt-0.5 break-all font-medium text-slate-900">{selectedItem.documentName || selectedItem.document}</dd></div>
              <div><dt className="text-slate-500">Requested By</dt><dd className="mt-0.5 text-slate-800">{String(selectedItem.requester) === String(user.data?.data.id) ? 'You' : selectedItem.requesterName || String(selectedItem.requester)}</dd></div>
              <div><dt className="text-slate-500">Privacy Risk</dt><dd className="mt-0.5 font-medium text-slate-900">{selectedItem.risk}</dd></div>
              {selectedItem.agentName && <div><dt className="text-slate-500">AI Agent</dt><dd className="mt-0.5 text-slate-800">{selectedItem.agentName}</dd></div>}
              {selectedItem.operation && <div><dt className="text-slate-500">Operation</dt><dd className="mt-0.5 text-slate-800">{selectedItem.operation}</dd></div>}
              {selectedItem.requestedAt && <div><dt className="text-slate-500">Submitted</dt><dd className="mt-0.5 text-slate-800">{new Date(selectedItem.requestedAt).toLocaleString()}</dd></div>}
              {selectedItem.expiresAt && <div><dt className="text-slate-500">Expires</dt><dd className="mt-0.5 text-slate-800">{new Date(selectedItem.expiresAt).toLocaleString()}</dd></div>}
            </dl>

            <div className="mt-5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Policy Context</h3>
              <p className="mt-2 text-sm leading-6 text-slate-700">{selectedItem.reason}</p>
            </div>

            <div className="mt-6 border-t border-slate-200 pt-5">
              {(() => {
                const key = `${organizationId}:${selectedItem.kind}:${selectedItem.id}`;
                const selfBlocked = isSelfBlocked(selectedItem);
                const expired = isExpired(selectedItem);
                const canDecide = canDecideItem(selectedItem) && isPending(selectedItem) && !selfBlocked && !expired;
                const disabled = busy || selfBlocked || expired || (reasons[key]?.trim().length || 0) < 8;

                if (!isPending(selectedItem) && !expired) {
                  return (
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm">
                      <p className="font-semibold text-slate-900">{selectedItem.status === 'APPROVED' ? 'Approved' : 'Rejected'}</p>
                      {selectedItem.decisionReason && <p className="mt-2 text-slate-700">Reason: {selectedItem.decisionReason}</p>}
                      {selectedItem.executionId && (
                        <Link className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline" to={`/workspace?execution=${selectedItem.executionId}`}>
                          View task in Agent Workspace <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      )}
                    </div>
                  );
                }

                if (!canDecide) {
                  return (
                    <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                      <div className="flex items-start gap-2.5">
                        <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                        <div>
                          <p className="font-semibold">{expired ? 'Approval expired' : selfBlocked ? 'Separation of duties' : 'Authorized reviewer required'}</p>
                          <p className="mt-1 text-xs leading-5 text-amber-800">
                            {expired
                              ? 'This request has expired and can no longer be approved.'
                              : selfBlocked
                                ? 'You submitted this request. Separation of duties requires another authorized reviewer.'
                                : 'Only an authorized organization admin or privacy officer can review this request.'}
                          </p>
                        </div>
                      </div>
                    </div>
                  );
                }

                return (
                  <div className="space-y-3">
                    <label htmlFor="drawer-decision-reason" className="block text-xs font-semibold text-slate-700">
                      Decision reason (minimum 8 characters)
                    </label>
                    <textarea
                      id="drawer-decision-reason"
                      rows={3}
                      maxLength={500}
                      disabled={busy}
                      value={reasons[key] || ''}
                      onChange={(e) => setReasons((prev) => ({ ...prev, [key]: e.target.value }))}
                      placeholder="Explain what you reviewed and why you are approving or rejecting..."
                      className="w-full rounded-xl border border-slate-200 p-3 text-sm text-slate-800 focus:border-emerald-500 focus:outline-none"
                    />
                    <div className="flex gap-2">
                      <Button type="button" disabled={disabled} onClick={() => void decide(selectedItem, 'APPROVED')} className="flex-1 bg-emerald-600 text-white hover:bg-emerald-500">
                        <ShieldCheck className="h-4 w-4" /> Approve
                      </Button>
                      <Button type="button" disabled={disabled} onClick={() => void decide(selectedItem, 'REJECTED')} className="flex-1 border border-red-200 bg-red-50 text-red-700 hover:bg-red-100">
                        <XCircle className="h-4 w-4" /> Reject
                      </Button>
                    </div>
                  </div>
                );
              })()}
            </div>
          </aside>
        </div>
      )}
    </PageContainer>
  );
}
