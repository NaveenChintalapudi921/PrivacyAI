import { useState, type FormEvent } from 'react';
import { Plus, RefreshCw, Search, Shield, Users, X } from 'lucide-react';
import { PageHeader } from '@components/layout/PageLayout';
import { DataTable } from '@components/shared/DataTable';
import { StatusBadge } from '@components/shared/StatusBadge';
import { Button } from '@components/ui/button';
import type { Membership, OrganizationInvitation, OrganizationRole } from '../../types/enterprise';

const ROLES: OrganizationRole[] = [
  'ORGANIZATION_ADMIN',
  'PRIVACY_OFFICER',
  'SECURITY_ANALYST',
  'STANDARD_USER',
  'READ_ONLY_AUDITOR',
];

const ROLE_LABELS: Record<OrganizationRole, string> = {
  ORGANIZATION_ADMIN: 'Organization Admin',
  PRIVACY_OFFICER: 'Privacy Officer',
  SECURITY_ANALYST: 'Security Analyst',
  STANDARD_USER: 'Standard User',
  READ_ONLY_AUDITOR: 'Read-Only Auditor',
};

interface MemberManagementViewProps {
  organizationName: string;
  memberships: Membership[];
  invitations: OrganizationInvitation[];
  currentUserId: string | number | null;
  canManageOrganization: boolean;
  saving: boolean;
  onRefresh: () => void;
  onChangeRole: (membership: Membership, role: OrganizationRole) => Promise<void>;
  onRemoveMember: (membership: Membership) => void;
  onCreateInvitation: (email: string, role: OrganizationRole) => Promise<string | null>;
  onRevokeInvitation: (invitation: OrganizationInvitation) => Promise<void>;
}

export function MemberManagementView({
  organizationName,
  memberships,
  invitations,
  currentUserId,
  canManageOrganization,
  saving,
  onRefresh,
  onChangeRole,
  onRemoveMember,
  onCreateInvitation,
  onRevokeInvitation,
}: MemberManagementViewProps) {
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [inviteOpen, setInviteOpen] = useState(false);
  const [invitedEmail, setInvitedEmail] = useState('');
  const [invitedRole, setInvitedRole] = useState<OrganizationRole>('STANDARD_USER');
  const [createdToken, setCreatedToken] = useState<string | null>(null);

  const filteredMembers = memberships.filter((m) => {
    if (roleFilter !== 'all' && m.role !== roleFilter) return false;
    if (statusFilter === 'active' && !m.is_active) return false;
    if (statusFilter === 'inactive' && m.is_active) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      const name = (m.user_name || '').toLowerCase();
      const email = (m.user_email || '').toLowerCase();
      return name.includes(q) || email.includes(q) || String(m.user).includes(q);
    }
    return true;
  });

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    if (!invitedEmail.trim()) return;
    const token = await onCreateInvitation(invitedEmail.trim(), invitedRole);
    if (token) {
      setCreatedToken(token);
      setInvitedEmail('');
    }
  };

  return (
    <>
      <PageHeader
        title="Member Management"
        subtitle={`Manage organization members, invitations, roles and access permissions${organizationName ? ` · ${organizationName}` : ''}.`}
        action={
          <div className="flex items-center gap-2">
            <Button type="button" onClick={onRefresh} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            {canManageOrganization && (
              <Button type="button" onClick={() => { setCreatedToken(null); setInviteOpen(true); }} className="bg-emerald-600 text-white hover:bg-emerald-500">
                <Plus className="h-4 w-4" /> Invite Member
              </Button>
            )}
          </div>
        }
      />

      <div className="page-content space-y-6">
        {/* KPI Cards */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Total Members</p>
            <p className="mt-1 text-2xl font-semibold text-slate-900">{memberships.length}</p>
          </div>
          <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-emerald-700">Active Members</p>
            <p className="mt-1 text-2xl font-semibold text-emerald-700">{memberships.filter((m) => m.is_active).length}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">Administrators</p>
            <p className="mt-1 text-2xl font-semibold text-slate-900">{memberships.filter((m) => m.is_active && m.role === 'ORGANIZATION_ADMIN').length}</p>
          </div>
          <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-amber-700">Pending Invitations</p>
            <p className="mt-1 text-2xl font-semibold text-amber-700">{invitations.filter((i) => i.status === 'PENDING').length}</p>
          </div>
        </section>

        {/* Search & Filters */}
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
          <div className="relative min-w-[240px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search member name or email..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs text-slate-800 focus:border-emerald-500 focus:outline-none"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
            >
              <option value="all">All roles</option>
              {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
            >
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </div>
        </section>

        {/* Member Directory */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <Users className="h-4 w-4 text-emerald-600" />
            <h2 className="font-semibold text-slate-900">Member Directory</h2>
          </div>
          <DataTable
            label="Organization members"
            rows={filteredMembers}
            rowKey={(m) => m.id}
            emptyTitle="No members found"
            emptyDescription="No organization members match the current filters."
            columns={[
              {
                key: 'user',
                title: 'Member',
                render: (m) => {
                  const display = m.user_name || (String(m.user) === String(currentUserId) ? 'You' : `User ${m.user}`);
                  const initials = display.slice(0, 2).toUpperCase();
                  return (
                    <div className="flex items-center gap-2.5">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-[11px] font-semibold text-emerald-700">{initials}</span>
                      <span className="font-medium text-slate-900">{display}{String(m.user) === String(currentUserId) ? ' (You)' : ''}</span>
                    </div>
                  );
                },
              },
              { key: 'email', title: 'Email', render: (m) => <span className="text-slate-600">{m.user_email || '—'}</span> },
              {
                key: 'role',
                title: 'Organization Role',
                render: (m) =>
                  canManageOrganization && m.is_active ? (
                    <select
                      aria-label={`Role for user ${m.user}`}
                      disabled={saving || String(m.user) === String(currentUserId)}
                      value={m.role}
                      onChange={(e) => void onChangeRole(m, e.target.value as OrganizationRole)}
                      className="rounded-lg border border-slate-200 px-2 py-1 text-xs"
                    >
                      {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                    </select>
                  ) : (
                    ROLE_LABELS[m.role]
                  ),
              },
              { key: 'department', title: 'Department', render: (m) => <span className="text-slate-600">{m.department ? m.department.toUpperCase() : '—'}</span> },
              { key: 'joined', title: 'Joined Date', render: (m) => <span className="text-slate-500">{m.created_at ? new Date(m.created_at).toLocaleDateString() : '—'}</span> },
              { key: 'state', title: 'Status', render: (m) => <StatusBadge status={m.is_active ? 'success' : 'info'} label={m.is_active ? 'Active' : 'Inactive'} /> },
              ...(canManageOrganization
                ? [{
                    key: 'actions',
                    title: 'Actions',
                    render: (m: Membership) =>
                      m.is_active && String(m.user) !== String(currentUserId) ? (
                        <button type="button" disabled={saving} onClick={() => onRemoveMember(m)} className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100">
                          Remove
                        </button>
                      ) : (
                        <span className="text-xs text-slate-400">—</span>
                      ),
                  }]
                : []),
            ]}
          />
        </section>

        {/* Invitation Management */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center gap-2">
            <Shield className="h-4 w-4 text-emerald-600" />
            <h2 className="font-semibold text-slate-900">Invitation Management</h2>
          </div>
          <DataTable
            label="Organization invitations"
            rows={invitations}
            rowKey={(inv) => inv.id}
            emptyTitle="No invitations found"
            emptyDescription="Organization admins can invite members with a role-specific, one-time token."
            columns={[
              { key: 'email', title: 'Email', render: (inv) => <span className="font-medium text-slate-800">{inv.invited_email}</span> },
              { key: 'role', title: 'Assigned Role', render: (inv) => ROLE_LABELS[inv.role] },
              { key: 'created', title: 'Created', render: (inv) => <span className="text-slate-500">{inv.created_at ? new Date(inv.created_at).toLocaleDateString() : '—'}</span> },
              { key: 'expires', title: 'Expiration', render: (inv) => <span className="text-slate-500">{inv.expires_at ? new Date(inv.expires_at).toLocaleDateString() : '—'}</span> },
              { key: 'state', title: 'Status', render: (inv) => <StatusBadge status={inv.status === 'ACCEPTED' ? 'success' : 'info'} label={inv.status} /> },
              ...(canManageOrganization
                ? [{
                    key: 'actions',
                    title: 'Actions',
                    render: (inv: OrganizationInvitation) =>
                      inv.status === 'PENDING' ? (
                        <button type="button" disabled={saving} onClick={() => void onRevokeInvitation(inv)} className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100">
                          Revoke
                        </button>
                      ) : null,
                  }]
                : []),
            ]}
          />
        </section>
      </div>

      {/* Invite Member Modal */}
      {inviteOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4" onClick={() => setInviteOpen(false)}>
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <h2 className="text-base font-semibold text-slate-900">Invite Member</h2>
              <button type="button" onClick={() => setInviteOpen(false)} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={(e) => void handleInvite(e)} className="mt-4 space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700">Email address</label>
                <input type="email" required value={invitedEmail} onChange={(e) => setInvitedEmail(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Organization role</label>
                <select value={invitedRole} onChange={(e) => setInvitedRole(e.target.value as OrganizationRole)} className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm">
                  {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                </select>
              </div>
              {createdToken && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  Copy this one-time token now: <code className="break-all font-mono">{createdToken}</code>
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" onClick={() => setInviteOpen(false)} className="border border-slate-200 bg-white text-slate-700">Close</Button>
                <Button type="submit" disabled={saving} className="bg-emerald-600 text-white">{saving ? 'Creating…' : 'Send Invitation'}</Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
