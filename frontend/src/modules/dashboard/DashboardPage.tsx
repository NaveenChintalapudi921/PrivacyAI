import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Bot, ClipboardCheck, FileCheck2, FileSearch, ShieldAlert, Upload } from 'lucide-react';
import { aiApi } from '@services/api/aiApi';
import { agentApi } from '@services/api/agentApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useCurrentUser } from '@hooks/useAuth';
import { useActiveOrganization } from '@services/organization';
import { PageHeader, PageContainer } from '@components/layout/PageLayout';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { LoadingSkeleton } from '@components/shared/LoadingSkeleton';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { MetricCard } from '@components/shared/MetricCard';
import { DataTable } from '@components/shared/DataTable';

export function DashboardPage() {
  const organizationId = useActiveOrganization();
  const currentUser = useCurrentUser();
  const displayName = currentUser.data?.data?.first_name || currentUser.data?.data?.username || currentUser.data?.data?.email;
  const analytics = useQuery({
    queryKey: ['privacyDashboard', organizationId], queryFn: () => enterpriseApi.analytics(),
    enabled: !!organizationId, refetchInterval: 30_000,
  });
  const agents = useQuery({
    queryKey: ['dashboardAgents', organizationId], queryFn: () => agentApi.overview(),
    enabled: !!organizationId, refetchInterval: 30_000,
  });
  const documents = useQuery({
    queryKey: ['recentDocuments', organizationId],
    queryFn: () => aiApi.listOrganizationDocuments(organizationId), enabled: !!organizationId,
    refetchInterval: 30_000,
  });
  const activity = useQuery({
    queryKey: ['dashboardActivity', organizationId], queryFn: () => enterpriseApi.audit(),
    enabled: !!organizationId, refetchInterval: 30_000,
  });
  const data = analytics.data?.data;
  const gateway = agents.data?.data;
  const risk = data?.risk_distribution;
  const metrics = [
    { title: 'Documents processed', value: data?.processed_documents, icon: FileCheck2 },
    { title: 'Sensitive findings', value: data?.sensitive_entities, icon: FileSearch },
    { title: 'Documents protected', value: data?.successful_protections, icon: FileCheck2 },
    { title: 'High-risk documents', value: risk ? (risk.HIGH || 0) + (risk.CRITICAL || 0) : undefined, icon: ShieldAlert },
    { title: 'Document approvals pending', value: data?.awaiting_approval, icon: ClipboardCheck },
    { title: 'Agent approvals pending', value: gateway?.pending_approvals, icon: ClipboardCheck },
    { title: 'Agent executions', value: gateway?.executions, icon: Bot },
    { title: 'Blocked agent requests', value: gateway?.blocked_requests, icon: ShieldAlert },
  ];

  return <PageContainer>
    <PageHeader
      title={displayName ? `Welcome back, ${displayName}` : 'Your privacy, at a glance'}
      subtitle="Protect confidential documents, review privacy risks and work safely with AI agents."
      action={<Link to="/ai-processing" className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-indigo-500"><Upload className="h-4 w-4" />Upload and analyze document</Link>}
    />
    <div className="page-content space-y-6">
      {!organizationId ? <EmptyState title="Choose your organization" description="Select an organization above, or create or join one to start protecting documents." /> : <>
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-800/80">
          <div><h2 className="font-semibold text-slate-900 dark:text-slate-100">From confidential document to protected output</h2><p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">Upload, inspect, protect and verify. Sensitive tasks pause for authorized approval.</p></div>
          <Link to="/workspace" className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/30 bg-indigo-500/10 px-3.5 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-500/20 dark:text-indigo-300">Choose a privacy-aware agent</Link>
        </section>
        <p className="text-xs text-slate-500 dark:text-slate-400">Document metrics cover this organization. Agent metrics follow your permissions. Unavailable data is never counted as zero.</p>
        {(analytics.isLoading || agents.isLoading) && (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => <LoadingSkeleton key={i} variant="card" />)}
          </div>
        )}
        {analytics.isError && <ErrorState title="Privacy overview unavailable" message="Organization processing totals could not be loaded." retry={() => void analytics.refetch()} />}
        {agents.isError && <ErrorState title="Agent overview unavailable" message="Agent activity totals could not be loaded." retry={() => void agents.refetch()} />}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {metrics.map(({ title, value, icon: Icon }) => <MetricCard key={title} title={title} value={value ?? 'Not available'} icon={<Icon className="h-5 w-5" />} />)}
        </div>
        <section className="surface space-y-3 p-5" aria-label="Privacy risk overview">
          <h2 className="font-semibold text-slate-900 dark:text-slate-100">Privacy risk overview</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">Rule-based risk bands from recorded document analyses, not scientifically calibrated probabilities.</p>
          {risk && Object.keys(risk).length > 0 ? <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {Object.entries(risk).map(([band, count]) => <div key={band} className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-900/40"><dt className="text-xs font-medium text-slate-500 dark:text-slate-400">{band}</dt><dd className="mt-1 text-xl font-semibold text-slate-900 dark:text-slate-100">{count}</dd></div>)}
          </dl> : <p className="text-sm text-slate-600 dark:text-slate-400">{risk ? 'No privacy analyses yet. Start in Privacy Studio.' : 'Risk overview not available.'}</p>}
        </section>
        <section id="recent-documents" className="space-y-4">
          <div className="flex items-center justify-between"><h2 className="font-semibold">Your recent documents</h2><Link to="/documents" className="text-sm">All documents</Link></div>
          {documents.isLoading && <LoadingSpinner text="Loading documents..." />}
          {documents.isError && <ErrorState title="Document activity unavailable" message="Your document history could not be loaded." retry={() => void documents.refetch()} />}
          {documents.data && <DataTable label="Recent private uploads" rows={documents.data.data.results.slice(0, 6)} rowKey={(row) => row.id}
            emptyTitle="Your first protected document starts here" emptyDescription="Upload a document in Privacy Studio to analyze findings and apply protection."
            columns={[
              { key: 'name', title: 'Document', render: (row) => row.original_filename },
              { key: 'status', title: 'Processing', render: (row) => row.job_status?.replace(/_/g, ' ') || 'Not reported' },
              { key: 'risk', title: 'Risk', render: (row) => row.risk_level || 'Not assessed' },
              { key: 'open', title: 'Review', render: (row) => row.job_id ? <Link to={`/ai-processing?job=${row.job_id}`}>Open in Privacy Studio</Link> : 'Not available' },
            ]} />}
        </section>
        <section className="space-y-4" aria-label="Recent privacy activity">
          <div className="flex items-center justify-between"><h2 className="font-semibold">Recent privacy activity</h2><Link to="/activity" className="text-sm">Activity history</Link></div>
          {activity.isLoading && <LoadingSpinner text="Loading activity..." />}
          {activity.isError && <ErrorState message="Recent activity could not be loaded." retry={() => void activity.refetch()} />}
          {activity.data && <DataTable label="Recent organization activity" rows={activity.data.data.results.slice(0, 5)} rowKey={(row) => row.id}
            emptyTitle="No privacy activity yet" emptyDescription="Recorded organization events appear here as you use the product."
            columns={[
              { key: 'event', title: 'Activity', render: (row) => row.event_type.replace(/_/g, ' ').toLowerCase() },
              { key: 'result', title: 'Result', render: (row) => row.result },
              { key: 'time', title: 'Recorded', render: (row) => new Date(row.timestamp).toLocaleString() },
            ]} />}
        </section>
      </>}
    </div>
  </PageContainer>;
}
