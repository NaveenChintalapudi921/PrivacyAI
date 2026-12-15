import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { DataTable } from '@components/shared/DataTable';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';

export function ActivityPage() {
  const organizationId = useActiveOrganization();
  const [filter, setFilter] = useState('');
  const history = useQuery({
    queryKey: ['productActivity', organizationId], queryFn: () => enterpriseApi.audit(),
    enabled: !!organizationId, refetchInterval: 15_000,
  });
  const rows = history.data?.data.results.filter((item) =>
    `${item.event_type} ${item.result}`.toLowerCase().includes(filter.toLowerCase()),
  ) || [];

  return <PageContainer>
    <PageHeader title="Activity History" subtitle="Recorded privacy operations, agent checks and review decisions in your organization. Document contents are not shown here." />
    <div className="page-content space-y-4">
      {!organizationId ? <EmptyState title="Choose an organization" description="Select an organization above to view its authorized activity history." /> : <>
        <label className="block text-sm">Filter recent activity<input type="search" value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Search events or results" /></label>
        <p className="text-xs text-slate-400">Latest 200 recorded organization events. Hash-chained audit evidence is not an external certification.</p>
        {history.isLoading && <LoadingSpinner text="Loading activity..." />}
        {history.isError && <ErrorState message="Activity could not be loaded." retry={() => void history.refetch()} />}
        {history.data && <DataTable label="Organization activity" rows={rows} rowKey={(row) => row.id}
          emptyTitle="No matching activity" emptyDescription="Recorded operations and decisions will appear here."
          columns={[
            { key: 'event', title: 'Activity', render: (row) => row.event_type.replace(/_/g, ' ').toLowerCase() },
            { key: 'result', title: 'Result', render: (row) => row.result.replace(/_/g, ' ') },
            { key: 'resource', title: 'Evidence reference', render: (row) => <span className="break-all text-xs">{row.resource_reference}</span> },
            { key: 'time', title: 'Recorded', render: (row) => new Date(row.timestamp).toLocaleString() },
          ]} />}
      </>}
    </div>
  </PageContainer>;
}
