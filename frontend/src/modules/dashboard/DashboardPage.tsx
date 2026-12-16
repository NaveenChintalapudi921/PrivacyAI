import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  Activity,
  Bot,
  ClipboardCheck,
  FileCheck2,
  FileSearch,
  FileText,
  Shield,
  ShieldAlert,
  Sparkles,
  Upload,
} from 'lucide-react';
import { aiApi } from '@services/api/aiApi';
import { agentApi } from '@services/api/agentApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useCurrentUser } from '@hooks/useAuth';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { LoadingSkeleton } from '@components/shared/LoadingSkeleton';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { MetricCard } from '@components/shared/MetricCard';
import { DataTable } from '@components/shared/DataTable';

const RISK_META: Record<string, { label: string; color: string; bar: string; badge: string }> = {
  CRITICAL: {
    label: 'Critical',
    color: '#EF4444',
    bar: 'bg-red-500',
    badge: 'bg-red-500/10 text-red-600 dark:text-red-300 border-red-500/20',
  },
  HIGH: {
    label: 'High',
    color: '#F97316',
    bar: 'bg-orange-500',
    badge: 'bg-orange-500/10 text-orange-600 dark:text-orange-300 border-orange-500/20',
  },
  MEDIUM: {
    label: 'Medium',
    color: '#EAB308',
    bar: 'bg-amber-500',
    badge: 'bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20',
  },
  LOW: {
    label: 'Low',
    color: '#10B981',
    bar: 'bg-emerald-500',
    badge: 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20',
  },
};

export function DashboardPage() {
  const organizationId = useActiveOrganization();
  const currentUser = useCurrentUser();
  const displayName =
    currentUser.data?.data?.first_name ||
    currentUser.data?.data?.username ||
    currentUser.data?.data?.email;

  const analytics = useQuery({
    queryKey: ['privacyDashboard', organizationId],
    queryFn: () => enterpriseApi.analytics(),
    enabled: !!organizationId,
    refetchInterval: 30_000,
  });
  const agents = useQuery({
    queryKey: ['dashboardAgents', organizationId],
    queryFn: () => agentApi.overview(),
    enabled: !!organizationId,
    refetchInterval: 30_000,
  });
  const documents = useQuery({
    queryKey: ['recentDocuments', organizationId],
    queryFn: () => aiApi.listOrganizationDocuments(organizationId),
    enabled: !!organizationId,
    refetchInterval: 30_000,
  });
  const activity = useQuery({
    queryKey: ['dashboardActivity', organizationId],
    queryFn: () => enterpriseApi.audit(),
    enabled: !!organizationId,
    refetchInterval: 30_000,
  });

  const data = analytics.data?.data;
  const gateway = agents.data?.data;
  const risk = data?.risk_distribution;

  const metrics = [
    { title: 'Documents processed', value: data?.processed_documents, icon: FileCheck2 },
    { title: 'Sensitive findings', value: data?.sensitive_entities, icon: FileSearch },
    { title: 'Documents protected', value: data?.successful_protections, icon: Shield },
    {
      title: 'High-risk documents',
      value: risk ? (risk.HIGH || 0) + (risk.CRITICAL || 0) : undefined,
      icon: ShieldAlert,
    },
    { title: 'Document approvals pending', value: data?.awaiting_approval, icon: ClipboardCheck },
    { title: 'Agent approvals pending', value: gateway?.pending_approvals, icon: ClipboardCheck },
    { title: 'Agent executions', value: gateway?.executions, icon: Bot },
    { title: 'Blocked agent requests', value: gateway?.blocked_requests, icon: ShieldAlert },
  ];

  const riskEntries = useMemo(() => {
    if (!risk) return [];
    const order = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
    const entries = Object.entries(risk).sort(
      ([a], [b]) => (order.indexOf(a) === -1 ? 99 : order.indexOf(a)) - (order.indexOf(b) === -1 ? 99 : order.indexOf(b))
    );
    const total = entries.reduce((sum, [, count]) => sum + (Number(count) || 0), 0);
    return entries.map(([band, count]) => {
      const numeric = Number(count) || 0;
      const pct = total > 0 ? Math.round((numeric / total) * 100) : 0;
      const meta = RISK_META[band] || {
        label: band,
        color: '#10B981',
        bar: 'bg-emerald-500',
        badge: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-300 border-emerald-500/20',
      };
      return { band, count: numeric, pct, total, meta };
    });
  }, [risk]);

  const totalRiskCount = riskEntries.reduce((sum, item) => sum + item.count, 0);

  const processingAnalytics = useMemo(() => {
    const docs = documents.data?.data?.results || [];
    const statusCounts: Record<string, number> = {
      COMPLETED: 0,
      REVIEW_REQUIRED: 0,
      FAILED: 0,
      PENDING: 0,
    };
    const dailyCounts: Record<string, number> = {};

    for (const doc of docs) {
      const st = (doc.job_status || 'PENDING').toUpperCase();
      if (st in statusCounts) {
        statusCounts[st] += 1;
      } else {
        statusCounts.PENDING += 1;
      }
      if (doc.created_at) {
        const day = String(doc.created_at).slice(0, 10);
        dailyCounts[day] = (dailyCounts[day] || 0) + 1;
      }
    }

    const dailySeries = Object.entries(dailyCounts)
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-7);
    const maxDaily = Math.max(1, ...dailySeries.map(([, c]) => c));
    const maxStatus = Math.max(1, ...Object.values(statusCounts));
    return { total: docs.length, statusCounts, dailySeries, maxDaily, maxStatus };
  }, [documents.data]);

  return (
    <PageContainer>
      <PageHeader
        title={displayName ? `Welcome back, ${displayName}` : 'Your privacy, at a glance'}
        subtitle="Protect confidential documents, review privacy risks and work safely with AI agents."
        action={
          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              to="/workspace"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <Bot className="h-4 w-4 text-emerald-500" />
              Agent Workspace
            </Link>
            <Link
              to="/ai-processing"
              className="inline-flex items-center gap-2 rounded-lg bg-[#059669] px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-[#047857]"
            >
              <Upload className="h-4 w-4" />
              Upload and analyze document
            </Link>
          </div>
        }
      />

      <div className="page-content space-y-6">
        {!organizationId ? (
          <EmptyState
            title="Choose your organization"
            description="Select an organization above, or create or join one to start protecting documents."
          />
        ) : (
          <>
            {/* Hero Intelligence Banner */}
            <section className="relative overflow-hidden rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-[#111C32]/90">
              <div className="flex flex-wrap items-center justify-between gap-6">
                <div className="max-w-2xl space-y-2">
                  <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/20 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    Privacy Intelligence & AI Governance
                  </div>
                  <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                    From confidential document to protected output
                  </h2>
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    Upload, inspect, protect and verify. Sensitive tasks pause for authorized approval before reaching any AI model.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to="/workspace"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-sm font-medium text-emerald-600 transition-colors hover:bg-emerald-500/20 dark:text-emerald-300"
                  >
                    Choose a privacy-aware agent
                  </Link>
                </div>
              </div>
            </section>

            <p className="text-xs text-slate-500 dark:text-slate-400">
              Document metrics cover this organization. Agent metrics follow your permissions. Unavailable data is never counted as zero.
            </p>

            {(analytics.isLoading || agents.isLoading) && (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {Array.from({ length: 4 }).map((_, i) => (
                  <LoadingSkeleton key={i} variant="card" />
                ))}
              </div>
            )}

            {analytics.isError && (
              <ErrorState
                title="Privacy overview unavailable"
                message="Organization processing totals could not be loaded."
                retry={() => void analytics.refetch()}
              />
            )}
            {agents.isError && (
              <ErrorState
                title="Agent overview unavailable"
                message="Agent activity totals could not be loaded."
                retry={() => void agents.refetch()}
              />
            )}

            {/* 8 KPI Cards */}
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {metrics.map(({ title, value, icon: Icon }) => (
                <MetricCard
                  key={title}
                  title={title}
                  value={value ?? 'Not available'}
                  icon={<Icon className="h-5 w-5" />}
                />
              ))}
            </div>

            {/* Privacy Risk Analytics + Quick Actions */}
            <div className="grid gap-6 lg:grid-cols-3">
              <section
                className="surface space-y-4 p-6 lg:col-span-2"
                aria-label="Privacy risk overview"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      Privacy risk overview
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                      Rule-based risk bands from recorded document analyses, not scientifically calibrated probabilities.
                    </p>
                  </div>
                  <Link
                    to="/reports"
                    className="text-xs font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                  >
                    Privacy Reports →
                  </Link>
                </div>

                {riskEntries.length > 0 ? (
                  <div className="grid items-center gap-6 sm:grid-cols-[140px_1fr]">
                    {/* Compact Donut Summary */}
                    <div className="relative mx-auto flex h-32 w-32 items-center justify-center">
                      <svg viewBox="0 0 36 36" className="h-32 w-32 -rotate-90" aria-hidden="true">
                        <circle
                          cx="18"
                          cy="18"
                          r="15.915"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="3.5"
                          className="text-slate-100 dark:text-slate-800"
                        />
                        {(() => {
                          let offset = 0;
                          return riskEntries.map((item) => {
                            const dash = totalRiskCount > 0 ? (item.count / totalRiskCount) * 100 : 0;
                            const el = (
                              <circle
                                key={item.band}
                                cx="18"
                                cy="18"
                                r="15.915"
                                fill="none"
                                stroke={item.meta.color}
                                strokeWidth="3.5"
                                strokeDasharray={`${dash} ${100 - dash}`}
                                strokeDashoffset={-offset}
                              />
                            );
                            offset += dash;
                            return el;
                          });
                        })()}
                      </svg>
                      <div className="absolute text-center">
                        <span className="block text-xs font-semibold text-slate-900 dark:text-slate-100">
                          {totalRiskCount} analyzed
                        </span>
                      </div>
                    </div>

                    {/* Horizontal Distribution Bars */}
                    <dl className="space-y-3">
                      {riskEntries.map(({ band, count, pct, meta }) => (
                        <div key={band} className="space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <dt className="font-medium text-slate-700 dark:text-slate-300">
                              {band}
                            </dt>
                            <dd className="font-semibold text-slate-900 dark:text-slate-100">
                              {count} <span className="font-normal text-slate-500">({pct}%)</span>
                            </dd>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                            <div
                              className={`h-full rounded-full transition-all duration-500 ${meta.bar}`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </dl>
                  </div>
                ) : (
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    {risk ? 'No privacy analyses yet. Start in Privacy Studio.' : 'Risk overview not available.'}
                  </p>
                )}
              </section>

              {/* Quick Actions */}
              <section className="surface space-y-3 p-6" aria-label="Quick actions">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Quick actions
                </h2>
                <div className="grid gap-2.5">
                  <Link
                    to="/ai-processing"
                    className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm font-medium text-slate-700 transition-colors hover:border-emerald-500/40 hover:bg-emerald-500/5 dark:border-slate-700/80 dark:text-slate-200"
                  >
                    <Upload className="h-4 w-4 text-emerald-500" />
                    Upload & analyze document
                  </Link>
                  <Link
                    to="/workspace"
                    className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm font-medium text-slate-700 transition-colors hover:border-emerald-500/40 hover:bg-emerald-500/5 dark:border-slate-700/80 dark:text-slate-200"
                  >
                    <Bot className="h-4 w-4 text-emerald-500" />
                    Open Agent Workspace
                  </Link>
                  <Link
                    to="/approvals"
                    className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm font-medium text-slate-700 transition-colors hover:border-emerald-500/40 hover:bg-emerald-500/5 dark:border-slate-700/80 dark:text-slate-200"
                  >
                    <ClipboardCheck className="h-4 w-4 text-emerald-500" />
                    Review pending approvals
                  </Link>
                  <Link
                    to="/reports"
                    className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 text-sm font-medium text-slate-700 transition-colors hover:border-emerald-500/40 hover:bg-emerald-500/5 dark:border-slate-700/80 dark:text-slate-200"
                  >
                    <FileText className="h-4 w-4 text-emerald-500" />
                    Open Privacy Reports
                  </Link>
                </div>
              </section>
            </div>

            {/* Document Processing Analytics */}
            <section className="surface space-y-4 p-6" aria-label="Document processing analytics">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Document processing analytics
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                    Derived from recorded organization documents and processing timestamps.
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  {processingAnalytics.total} recorded
                </span>
              </div>
              {documents.isLoading ? (
                <LoadingSkeleton variant="card" />
              ) : processingAnalytics.total === 0 ? (
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  No document processing history yet. Upload a document to see processing trends.
                </p>
              ) : (
                <div className="grid gap-6 md:grid-cols-2">
                  <div className="space-y-3">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Processing outcomes
                    </h3>
                    <dl className="space-y-2.5">
                      {[
                        { key: 'COMPLETED', label: 'Completed', bar: 'bg-emerald-500' },
                        { key: 'REVIEW_REQUIRED', label: 'Review required', bar: 'bg-amber-500' },
                        { key: 'FAILED', label: 'Failed', bar: 'bg-red-500' },
                        { key: 'PENDING', label: 'Pending / Queued', bar: 'bg-emerald-500' },
                      ].map(({ key, label, bar }) => {
                        const count = processingAnalytics.statusCounts[key] || 0;
                        const pct = Math.round((count / processingAnalytics.maxStatus) * 100);
                        return (
                          <div key={key} className="space-y-1">
                            <div className="flex justify-between text-xs">
                              <dt className="text-slate-600 dark:text-slate-300">{label}</dt>
                              <dd className="font-semibold text-slate-900 dark:text-slate-100">{count}</dd>
                            </div>
                            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                              <div className={`h-full rounded-full transition-all duration-500 ${bar}`} style={{ width: `${pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </dl>
                  </div>
                  <div className="space-y-3">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Daily upload activity (recent)
                    </h3>
                    <div className="flex h-32 items-end gap-2 pt-2">
                      {processingAnalytics.dailySeries.map(([day, count]) => {
                        const heightPct = Math.max(12, Math.round((count / processingAnalytics.maxDaily) * 100));
                        return (
                          <div key={day} className="flex flex-1 flex-col items-center gap-1" title={`${day}: ${count}`}>
                            <span className="text-[10px] font-medium text-slate-600 dark:text-slate-300">{count}</span>
                            <div className="w-full max-w-[28px] rounded-t-md bg-emerald-500/85 transition-all duration-500" style={{ height: `${heightPct}%` }} />
                            <span className="text-[10px] text-slate-500 dark:text-slate-400">{day.slice(5)}</span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}
            </section>

            {/* Recent Documents */}
            <section id="recent-documents" className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-slate-900 dark:text-slate-100">
                  Your recent documents
                </h2>
                <Link
                  to="/documents"
                  className="text-sm font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                >
                  All documents
                </Link>
              </div>
              {documents.isLoading && <LoadingSpinner text="Loading documents..." />}
              {documents.isError && (
                <ErrorState
                  title="Document activity unavailable"
                  message="Your document history could not be loaded."
                  retry={() => void documents.refetch()}
                />
              )}
              {documents.data && (
                <DataTable
                  label="Recent private uploads"
                  rows={documents.data.data.results.slice(0, 6)}
                  rowKey={(row) => row.id}
                  emptyTitle="Your first protected document starts here"
                  emptyDescription="Upload a document in Privacy Studio to analyze findings and apply protection."
                  columns={[
                    { key: 'name', title: 'Document', render: (row) => row.original_filename },
                    {
                      key: 'status',
                      title: 'Processing',
                      render: (row) => row.job_status?.replace(/_/g, ' ') || 'Not reported',
                    },
                    {
                      key: 'risk',
                      title: 'Risk',
                      render: (row) => row.risk_level || 'Not assessed',
                    },
                    {
                      key: 'open',
                      title: 'Review',
                      render: (row) =>
                        row.job_id ? (
                          <Link
                            to={`/ai-processing?job=${row.job_id}`}
                            className="font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                          >
                            Open in Privacy Studio
                          </Link>
                        ) : (
                          'Not available'
                        ),
                    },
                  ]}
                />
              )}
            </section>

            {/* Recent Privacy Activity */}
            <section className="space-y-4" aria-label="Recent privacy activity">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 font-semibold text-slate-900 dark:text-slate-100">
                  <Activity className="h-4 w-4 text-emerald-500" />
                  Recent privacy activity
                </h2>
                <Link
                  to="/activity"
                  className="text-sm font-medium text-emerald-600 hover:underline dark:text-emerald-400"
                >
                  Activity history
                </Link>
              </div>
              {activity.isLoading && <LoadingSpinner text="Loading activity..." />}
              {activity.isError && (
                <ErrorState
                  message="Recent activity could not be loaded."
                  retry={() => void activity.refetch()}
                />
              )}
              {activity.data && (
                <DataTable
                  label="Recent organization activity"
                  rows={activity.data.data.results.slice(0, 5)}
                  rowKey={(row) => row.id}
                  emptyTitle="No privacy activity yet"
                  emptyDescription="Recorded organization events appear here as you use the product."
                  columns={[
                    { key: 'event', title: 'Event', render: (row) => row.event_type.toLowerCase().replace(/_/g, ' ') },
                    { key: 'resource', title: 'Resource', render: (row) => row.resource_reference },
                    { key: 'result', title: 'Result', render: (row) => row.result },
                  ]}
                />
              )}
            </section>
          </>
        )}
      </div>
    </PageContainer>
  );
}
