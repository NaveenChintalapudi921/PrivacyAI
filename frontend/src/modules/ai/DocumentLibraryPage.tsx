import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { aiApi } from '@services/api/aiApi';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { DataTable } from '@components/shared/DataTable';
import { ErrorState } from '@components/shared/ErrorState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { EmptyState } from '@components/shared/EmptyState';
import { Button } from '@components/ui/button';

export function DocumentLibraryPage({ reportsOnly = false, protectedOnly = false }: { reportsOnly?: boolean; protectedOnly?: boolean }) {
  const organizationId = useActiveOrganization();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [starting, setStarting] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const documents = useQuery({
    queryKey: ['documentLibrary', organizationId],
    queryFn: () => aiApi.listOrganizationDocuments(organizationId),
    enabled: !!organizationId, refetchInterval: 15_000,
  });
  const rows = documents.data?.data.results.filter((item) =>
    (!(reportsOnly || protectedOnly) || !!item.verification_status) &&
    (statusFilter === 'ALL' || (item.job_status || 'UPLOADED') === statusFilter) &&
    item.original_filename.toLowerCase().includes(search.toLowerCase()),
  ) || [];
  const analyze = async (documentId: string) => {
    if (starting) return;
    setStarting(true); setError('');
    try {
      const response = await aiApi.startJob(documentId, 'LOCAL_ONLY', 'ollama', false);
      if (localStorage.getItem('organizationId') === organizationId) {
        navigate(`/ai-processing?job=${response.data.id}`);
      }
    } catch {
      setError('Analysis could not be started. Refresh the document list and try again.');
    } finally { setStarting(false); }
  };
  const download = async (documentId: string) => {
    if (downloading || !organizationId) return;
    setDownloading(true); setError('');
    try {
      const response = await aiApi.download(documentId, organizationId);
      if (localStorage.getItem('organizationId') !== organizationId) return;
      const url = URL.createObjectURL(response.data);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = 'protected-document.txt';
      window.document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError('The protected file could not be downloaded. It may require review or no longer be available.');
    } finally { setDownloading(false); }
  };

  return <PageContainer>
    <PageHeader title={protectedOnly ? 'My Protected Documents' : reportsOnly ? 'Privacy Reports' : 'Your documents'} subtitle={protectedOnly
      ? 'Your processed documents and verification results. Downloads are checked against the current release policy.'
      : reportsOnly
      ? 'Recorded privacy assessments, protection decisions and verification results for your documents.'
      : 'Your private uploads in the active organization. Open a document to review its processing and protected output.'}
      action={<Link className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500" to="/ai-processing">Protect a document</Link>} />
    <div className="page-content space-y-4">
      {!organizationId ? <EmptyState title="Choose an organization" description="Select your organization above to view authorized documents." /> : <>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <label className="block text-sm">Find a document<input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search by filename" className="mt-1 block px-3 py-2 text-sm" /></label>
            <label className="block text-sm">Status
              <select aria-label="Filter by processing status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="mt-1 block px-3 py-2 text-sm">
                <option value="ALL">All statuses</option>
                <option value="COMPLETED">Indexed / Completed</option>
                <option value="PROCESSING">Processing</option>
                <option value="AWAITING_APPROVAL">Awaiting approval</option>
                <option value="FAILED">Failed</option>
              </select>
            </label>
          </div>
          <div className="hidden items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400 md:flex" aria-label="Document processing lifecycle">
            <span className="rounded bg-slate-200 px-2 py-0.5 dark:bg-slate-800">Uploaded</span>
            <span>→</span>
            <span className="rounded bg-slate-200 px-2 py-0.5 dark:bg-slate-800">Processing</span>
            <span>→</span>
            <span className="rounded bg-slate-200 px-2 py-0.5 dark:bg-slate-800">Classification</span>
            <span>→</span>
            <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-600 dark:text-emerald-300">Indexed</span>
          </div>
        </div>
        {documents.isLoading && <LoadingSpinner text="Loading private documents..." />}
        {documents.isError && <ErrorState title="Documents unavailable" message="Your documents could not be loaded. No records have been assumed." retry={() => void documents.refetch()} />}
        {error && <ErrorState message={error} />}
        {documents.data && protectedOnly && <DataTable label="Protected documents" rows={rows} rowKey={(row) => row.id}
          emptyTitle={search ? 'No matching documents' : 'No processed documents yet'}
          emptyDescription="Protect a document in Privacy Studio to see it here."
          columns={[
            { key: 'name', title: 'Document', render: (row) => <span className="break-all font-medium">{row.original_filename}</span> },
            { key: 'format', title: 'Original format', render: (row) => row.file_type.toUpperCase() },
            { key: 'uploaded', title: 'Uploaded', render: (row) => row.created_at ? new Date(row.created_at).toLocaleDateString() : 'Not recorded' },
            { key: 'report', title: 'Report created', render: (row) => row.report_created_at ? new Date(row.report_created_at).toLocaleDateString() : 'Not recorded' },
            { key: 'categories', title: 'Detected categories', render: (row) => Object.keys(row.detected_categories || {}).join(', ') || 'None recorded' },
            { key: 'status', title: 'Processing', render: (row) => row.job_status?.replace(/_/g, ' ') || 'Not reported' },
            { key: 'verification', title: 'Verification', render: (row) => row.verification_status?.replace(/_/g, ' ') || 'Not verified' },
            { key: 'download', title: 'Protected output', render: (row) => row.job_status === 'COMPLETED' && row.verification_status === 'PASSED'
              ? <Button disabled={downloading} onClick={() => void download(row.id)}>Download protected file</Button>
              : 'Not available' },
          ]} />}
        {documents.data && !protectedOnly && <DataTable label={reportsOnly ? 'Privacy reports' : 'Private documents'} rows={rows} rowKey={(row) => row.id}
          emptyTitle={search ? 'No matching documents' : reportsOnly ? 'No privacy reports yet' : 'No documents yet'}
          emptyDescription={reportsOnly ? 'Analyze a document in Privacy Studio to create a report.' : 'Upload your first document in Privacy Studio or Agent Workspace.'}
          columns={[
            { key: 'name', title: 'Document', render: (row) => <span className="break-all font-medium">{row.original_filename}</span> },
            { key: 'format', title: 'Format', render: (row) => row.file_type.toUpperCase() },
            { key: 'status', title: 'Processing', render: (row) => row.job_status?.replace(/_/g, ' ') || 'Not reported' },
            { key: 'risk', title: 'Privacy risk', render: (row) => row.risk_level || 'Not assessed' },
            { key: 'verification', title: 'Verification', render: (row) => row.verification_status?.replace(/_/g, ' ') || 'Not verified' },
            { key: 'open', title: 'Review', render: (row) => row.job_status === 'QUEUED'
              ? <Button disabled={starting} onClick={() => void analyze(row.id)}>Analyze document</Button>
              : row.job_id ? <Link to={`/ai-processing?job=${row.job_id}`}>{row.verification_status ? 'View report' : 'Open document'}</Link> : 'Not available' },
          ]} />}
        <p className="text-xs text-slate-400">{protectedOnly
          ? 'Downloads are plain text, regardless of original format. The server checks authorization and release policy for every download. Agent tasks do not yet use this protected library.'
          : 'Protected downloads are available after the server verifies and authorizes release. Agent inspection reports remain in Agent Workspace task history.'}</p>
      </>}
    </div>
  </PageContainer>;
}
