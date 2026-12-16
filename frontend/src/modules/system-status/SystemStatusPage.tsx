import { useQuery } from '@tanstack/react-query';
import { healthAPI } from '@services/api/endpoints';
import { PageHeader, PageContainer } from '@components/layout/PageLayout';
import { StatusBadge } from '@components/shared/StatusBadge';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ErrorState } from '@components/shared/ErrorState';
import { Server, Database, RefreshCw } from 'lucide-react';
import { Button } from '@components/ui/button';

function getBadgeStatus(status: string): 'success' | 'warning' | 'error' | 'info' {
  if (['connected', 'available', 'verified'].includes(status)) return 'success';
  if (['failed', 'disconnected', 'authentication_failed'].includes(status)) return 'error';
  return 'info';
}

function formatStatus(status: string): string {
  if (status === 'local_only') return 'Local-only mode';
  return status.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function SystemStatusPage() {
  const { data: operational, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['operationalHealth'],
    queryFn: () => healthAPI.getOperationalHealth(),
    refetchInterval: 60_000,
  });

  const services = operational
    ? [
      { name: 'Backend API', status: operational.data.api.status },
      { name: 'Database', status: operational.data.database.status },
      { name: 'Redis-compatible broker', status: operational.data.redis.status },
      {
        name: 'Celery workers',
        status: operational.data.worker.status,
        detail: operational.data.worker.mode === 'celery'
          ? `${operational.data.worker.active_workers} active`
          : 'Local executor fallback; Celery worker status unavailable',
      },
      {
        name: 'AI provider',
        status: operational.data.ai.status,
        detail: `${formatStatus(operational.data.ai.connectivity)}${operational.data.ai.safe_error ? ` · ${operational.data.ai.safe_error}` : ''}`,
      },
      {
        name: 'Private storage',
        status: operational.data.storage.status,
        detail: operational.data.storage.writable ? 'Writable' : 'Not writable',
      },
      {
        name: 'Last backup',
        status: operational.data.last_backup.status,
        detail: operational.data.last_backup.timestamp
          ? new Date(operational.data.last_backup.timestamp).toLocaleString()
          : 'No backup status reported',
      },
      {
        name: 'Audit integrity',
        status: operational.data.audit_integrity.status,
        detail: operational.data.audit_integrity.signed_checkpoint === 'unavailable'
          ? 'Signed checkpoints unavailable'
          : undefined,
      },
    ]
    : [];

  return (
    <PageContainer>
      <PageHeader
        title="System Status"
        subtitle="Live service checks, processing configuration, and connectivity. Unavailable services are never assumed healthy."
        action={<Button type="button" disabled={isFetching} onClick={() => void refetch()} className="border-slate-700 bg-slate-800 text-slate-200"><RefreshCw className={`h-4 w-4 ${isFetching ? 'animate-spin' : ''}`} />Refresh status</Button>}
      />

      <div className="page-content">
        {isLoading && (
          <div className="flex justify-center py-12">
            <LoadingSpinner text="Loading system status..." />
          </div>
        )}

        {isError && (
          <ErrorState
            title="Failed to Load System Status"
            message="Unable to retrieve system status. Please try again."
            retry={() => void refetch()}
          />
        )}

        {!isLoading && !isError && operational && (
          <div className="surface p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="flex items-center gap-2 font-semibold text-slate-100">
                <Server className="h-5 w-5 text-emerald-500" />
                Operational services
              </h2>
              <span className="text-xs text-slate-400">
                Checked {new Date(operational.data.checked_at).toLocaleString()}
              </span>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {services.map((service) => (
                <div
                  key={service.name}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-slate-700/60 bg-slate-900/40 p-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    {service.name === 'Database'
                      ? <Database className="h-5 w-5 text-slate-400" />
                      : <span className="h-2 w-2 rounded-full bg-slate-400" />}
                    <div className="min-w-0">
                      <span className="text-slate-300">{service.name}</span>
                      {service.detail && (
                        <p className="text-xs text-slate-400">{service.detail}</p>
                      )}
                    </div>
                  </div>
                  <StatusBadge
                    status={getBadgeStatus(service.status)}
                    label={formatStatus(service.status)}
                  />
                </div>
              ))}
            </div>
            <div className="mt-6 grid gap-4 border-t border-slate-700 pt-5 sm:grid-cols-2">
              <div><p className="text-sm font-medium">AI execution mode</p><p className="mt-1 break-words text-sm text-emerald-300">{operational.data.ai.mode}</p><p className="mt-1 text-xs text-slate-400">Provider: {operational.data.ai.provider || 'Not configured'}. Connectivity is reported separately from processing mode.</p></div>
              <div><p className="text-sm font-medium">Background execution</p><p className="mt-1 text-sm text-emerald-300">{operational.data.worker.mode === 'celery' ? 'Celery' : 'Local executor'}</p><p className="mt-1 text-xs text-slate-400">Local execution is in-process; it does not imply durable broker-backed recovery.</p></div>
            </div>
          </div>
        )}
      </div>
    </PageContainer>
  );
}
