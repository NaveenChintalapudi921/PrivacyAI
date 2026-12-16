import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { isAxiosError } from 'axios';
import { useCurrentUser } from '@hooks/useAuth';
import { aiApi } from '@services/api/aiApi';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useActiveOrganization } from '@services/organization';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { Button } from '@components/ui/button';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';

export function DemoDocumentsPage() {
  const organizationId = useActiveOrganization();
  const user = useCurrentUser();
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const documents = useQuery({
    queryKey: ['demoDocuments', organizationId], queryFn: () => aiApi.demoDocuments(organizationId),
    enabled: !!organizationId,
  });
  const memberships = useQuery({
    queryKey: ['agentMemberships', organizationId], queryFn: () => enterpriseApi.memberships(organizationId),
    enabled: !!organizationId && !!user.data,
  });
  const role = memberships.data?.data.results.find((item) =>
    item.is_active && String(item.user) === String(user.data?.data.id),
  )?.role;
  const canCreate = !!role && ['STANDARD_USER', 'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'SECURITY_ANALYST'].includes(role);
  const create = async () => {
    setBusy(true); setError(''); setMessage('');
    try {
      await aiApi.createDemoDocuments(organizationId);
      setMessage('Synthetic documents were verified in private storage. Select one in Agent Workspace to run a task.');
      await Promise.all([
        client.invalidateQueries({ queryKey: ['demoDocuments', organizationId] }),
        client.invalidateQueries({ queryKey: ['workspaceDocuments', organizationId] }),
      ]);
    } catch (caught) {
      setError(isAxiosError(caught) && caught.response?.status === 403
        ? 'An active document-upload role in this organization is required.'
        : 'Demo documents could not be verified. Check private Supabase Storage configuration or existing demo-file integrity. No successful setup is claimed.');
      await client.invalidateQueries({ queryKey: ['demoDocuments', organizationId] });
    } finally { setBusy(false); }
  };
  return <PageContainer>
    <PageHeader title="Demo Documents" subtitle="Five fictional documents for your own organization-scoped agent tasks. No real personal information is required." />
    <div className="page-content space-y-5">
      {!organizationId ? <EmptyState title="Choose an organization" description="Select the shared demo organization before creating private demo documents." /> : <>
        <section className="surface space-y-4 p-5">
          <h2 className="font-semibold">Prepare documents for the signed-in requester</h2>
          <p className="text-sm leading-6 text-slate-400">Setup uses the existing private storage service, verifies uploaded bytes and reuses matching documents on repeat runs. It does not invite users, grant roles, change policies or overwrite uploads. Another reviewer does not need ownership of these files to review an authorized approval request.</p>
          {canCreate && <Button className="bg-emerald-600 text-white" disabled={busy} onClick={() => void create()}>{busy ? 'Verifying private documents...' : 'Create or verify my demo documents'}</Button>}
          <Link className="ml-3 inline-block text-sm" to="/workspace">Open Agent Workspace</Link>
        </section>
        {documents.isLoading && <LoadingSpinner text="Loading authorized demo documents..." />}
        {documents.isError && <ErrorState message="Demo documents could not be loaded." retry={() => void documents.refetch()} />}
        {memberships.isError && <ErrorState message="Document setup permissions could not be loaded." retry={() => void memberships.refetch()} />}
        {error && <ErrorState message={error} />}
        {message && <p role="status" className="rounded-xl border border-emerald-500/30 p-4 text-sm">{message}</p>}
        <div className="grid gap-4 md:grid-cols-2">{documents.data?.data.results.map((item) => <article key={item.code} className="surface min-w-0 space-y-3 p-5">
          <h2 className="break-all font-medium">{item.name}</h2>
          <p className="text-sm text-slate-400">{item.file_type} · {item.document ? 'Uploaded to your private document library' : 'Not created for your account'}</p>
          {item.document && <Link className="inline-block text-sm" to="/workspace">Use in Agent Workspace</Link>}
        </article>)}</div>
        <p className="text-xs leading-5 text-slate-400">Only the signed-in user's documents are listed. Availability is based on stored records; setup verifies storage and the gateway rechecks access and file retrieval before processing.</p>
      </>}
    </div>
  </PageContainer>;
}
