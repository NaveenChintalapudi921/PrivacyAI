import { useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useQueryClient } from '@tanstack/react-query';
import { setActiveOrganization, useActiveOrganization } from '@services/organization';

export function OrganizationSelector() {
  const queryClient = useQueryClient();
  const organizationId = useActiveOrganization();
  const organizations = useQuery({
    queryKey: ['workspaceOrganizations'],
    queryFn: enterpriseApi.organizations,
    staleTime: 0,
  });
  const available = organizations.data?.data.results;

  useEffect(() => {
    if (!organizations.isFetching && available && !available.some((item) => item.id === organizationId)) {
      setActiveOrganization(available[0]?.id || '');
    }
  }, [available, organizationId, organizations.isFetching]);

  if (organizations.isLoading) return <span className="text-xs text-slate-400">Loading organizations...</span>;
  if (organizations.isError) return <button className="text-xs text-amber-300 underline" onClick={() => void organizations.refetch()}>Retry organizations</button>;
  if (!available?.length) return <Link className="text-sm" to="/enterprise?tab=Members">Create or join an organization</Link>;

  return <label className="min-w-0 text-xs text-slate-400">
    <span className="sr-only">Active organization</span>
    <select
      aria-label="Active organization"
      className="max-w-[200px]"
      value={organizationId}
      onChange={(event) => {
        setActiveOrganization(event.target.value);
        void queryClient.invalidateQueries({ queryKey: ['effectivePermissions'] });
      }}
    >
      {!organizationId && <option value="">Select an organization</option>}
      {available.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select>
  </label>;
}
