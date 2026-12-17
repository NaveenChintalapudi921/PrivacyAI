import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Building2, KeyRound, Moon, RefreshCw, Shield, Sun, User } from 'lucide-react';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { Badge } from '@components/ui/badge';
import { Button } from '@components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@components/ui/card';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { useCurrentUser, useEffectivePermissions, useLogout } from '@hooks/useAuth';
import { useTheme } from '@hooks/useTheme';
import { useActiveOrganization } from '@services/organization';

export function ProfileSettingsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = (searchParams.get('tab') as 'profile' | 'permissions' | 'settings') || 'profile';
  const [tab, setTab] = useState<'profile' | 'permissions' | 'settings'>(initialTab);
  const organizationId = useActiveOrganization();
  const userQuery = useCurrentUser();
  const effectivePerms = useEffectivePermissions(!!userQuery.data?.data?.id, organizationId || undefined);
  const { theme, toggleTheme } = useTheme();
  const { mutate: logout, isPending: loggingOut } = useLogout();

  const user = userQuery.data?.data;
  const org = effectivePerms.data?.organization;
  const roles = effectivePerms.data?.roles ?? [];
  const permissions = effectivePerms.data?.permissions ?? [];

  const switchTab = (next: 'profile' | 'permissions' | 'settings') => {
    setTab(next);
    setSearchParams({ tab: next });
  };

  return (
    <PageContainer>
      <PageHeader
        title="Profile & Settings"
        subtitle="Manage your account details, active organization roles, effective permissions, and preferences."
        action={
          <Button type="button" onClick={() => void effectivePerms.refetch()} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        }
      />

      <div className="page-content space-y-6">
        <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
          {([
            ['profile', 'My Profile', User],
            ['permissions', 'Roles & Permissions', Shield],
            ['settings', 'Settings', KeyRound],
          ] as const).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => switchTab(id)}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${
                tab === id
                  ? 'bg-emerald-600 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {label}
            </button>
          ))}
        </div>

        {(userQuery.isLoading || effectivePerms.isLoading) && <LoadingSpinner text="Loading profile & permissions..." />}

        {user && (
          <Card className="border-emerald-200/70 bg-gradient-to-r from-emerald-50/60 via-white to-teal-50/50 dark:border-emerald-900/50 dark:from-emerald-950/30 dark:via-[#111C17] dark:to-teal-950/20">
            <CardContent className="flex flex-wrap items-center justify-between gap-4 p-6">
              <div className="flex items-center gap-4">
                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-emerald-600 text-lg font-bold text-white shadow-sm">
                  {(user.username || user.email).slice(0, 2).toUpperCase()}
                </span>
                <div>
                  <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100">{user.username || user.email}</h2>
                  <p className="text-sm text-slate-500 dark:text-slate-400">{user.email} · User ID {user.id}</p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {roles.map((r) => <Badge key={r} variant="emerald">{r}</Badge>)}
                {!effectivePerms.isLoading && roles.length === 0 && <Badge variant="slate">No active role</Badge>}
                {org?.name && <Badge variant="teal">{org.name}</Badge>}
              </div>
            </CardContent>
          </Card>
        )}

        {tab === 'profile' && user && (
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2"><User className="h-4 w-4 text-emerald-600" /> Personal Information</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div><span className="text-xs text-slate-500">Email</span><p className="font-medium">{user.email}</p></div>
                <div><span className="text-xs text-slate-500">Username</span><p className="font-medium">{user.username || '—'}</p></div>
                <div><span className="text-xs text-slate-500">User ID</span><p className="font-mono text-xs">{user.id}</p></div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2"><Building2 className="h-4 w-4 text-teal-600" /> Organization Context</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <div><span className="text-xs text-slate-500">Active Organization</span><p className="font-medium">{org?.name || organizationId || 'None selected'}</p></div>
                <div><span className="text-xs text-slate-500">Organization ID</span><p className="font-mono text-xs">{org?.id || organizationId || '—'}</p></div>
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {roles.map((r) => <Badge key={r} variant="emerald">{r}</Badge>)}
                  {!effectivePerms.isLoading && roles.length === 0 && <span className="text-xs text-slate-500">No active role</span>}
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {tab === 'permissions' && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2"><Shield className="h-4 w-4 text-emerald-600" /> Effective Permissions ({permissions.length})</CardTitle>
            </CardHeader>
            <CardContent>
              {permissions.length === 0 ? (
                <p className="text-sm text-slate-500">No effective permissions returned for the active organization.</p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {permissions.map((perm) => (
                    <Badge key={perm} variant="teal" className="font-mono">{perm}</Badge>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {tab === 'settings' && (
          <div className="grid gap-6 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Appearance</CardTitle>
              </CardHeader>
              <CardContent className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium">Theme</p>
                  <p className="text-xs text-slate-500">Current: {theme === 'dark' ? 'Dark' : 'Light'}</p>
                </div>
                <Button type="button" onClick={toggleTheme} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">
                  {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
                  Switch to {theme === 'dark' ? 'Light' : 'Dark'}
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Session &amp; Security</CardTitle>
              </CardHeader>
              <CardContent className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium">Django Session Authentication</p>
                  <p className="text-xs text-slate-500">Sign out to clear your active session.</p>
                </div>
                <Button type="button" disabled={loggingOut} onClick={() => logout()} className="bg-rose-600 text-white hover:bg-rose-500">
                  Sign out
                </Button>
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </PageContainer>
  );
}
