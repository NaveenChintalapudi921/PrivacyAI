import { Building2, ChevronDown, LogOut, Settings, Shield, User } from 'lucide-react';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { useNavigate } from 'react-router-dom';
import { useCurrentUser, useEffectivePermissions, useLogout } from '@hooks/useAuth';
import { useActiveOrganization } from '@services/organization';
import { LoadingSpinner } from '../shared/LoadingSpinner';

export function UserProfileMenu() {
  const navigate = useNavigate();
  const organizationId = useActiveOrganization();
  const { data: user, isLoading } = useCurrentUser();
  const effectivePerms = useEffectivePermissions(!!user?.data?.id, organizationId || undefined);
  const { mutate: logout, isPending, isError } = useLogout();

  if (isLoading) return <LoadingSpinner size="sm" />;
  const email = user?.data?.email || 'Account';
  const displayName = user?.data?.username || email;
  const initials = displayName.slice(0, 2).toUpperCase();
  const primaryRole = effectivePerms.data?.roles?.[0];

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button type="button" aria-label={`Account menu: ${email}`} className="flex min-w-0 items-center gap-2 rounded-lg p-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 sm:gap-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-emerald-500/30 bg-emerald-500/10 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
            {initials || <User className="h-4 w-4" />}
          </span>
          <span className="hidden max-w-[200px] truncate sm:block">{displayName}</span>
          <ChevronDown className="h-4 w-4 text-slate-500" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={12} className="surface z-[60] w-64 max-w-[calc(100vw-32px)] rounded-xl border border-slate-200 bg-white/95 p-1.5 shadow-xl backdrop-blur-md dark:border-slate-700 dark:bg-slate-900/95">
          <DropdownMenu.Label className="break-words px-3 py-2.5">
            <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">{displayName}</span>
            <span className="block text-xs text-slate-500 dark:text-slate-400">{email}</span>
            {primaryRole && (
              <span className="mt-1.5 inline-block rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:text-emerald-300">
                {primaryRole}
              </span>
            )}
          </DropdownMenu.Label>
          <DropdownMenu.Separator className="my-1 h-px bg-slate-200 dark:bg-slate-700" />
          <DropdownMenu.Item onSelect={() => navigate('/profile?tab=profile')} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 outline-none data-[highlighted]:bg-slate-100 dark:text-slate-200 dark:data-[highlighted]:bg-slate-800">
            <User className="h-4 w-4" /> Profile
          </DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => navigate('/profile?tab=permissions')} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 outline-none data-[highlighted]:bg-slate-100 dark:text-slate-200 dark:data-[highlighted]:bg-slate-800">
            <Shield className="h-4 w-4" /> Roles &amp; Permissions
          </DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => navigate('/enterprise?tab=Dashboard')} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 outline-none data-[highlighted]:bg-slate-100 dark:text-slate-200 dark:data-[highlighted]:bg-slate-800">
            <Building2 className="h-4 w-4" /> Organization
          </DropdownMenu.Item>
          <DropdownMenu.Item onSelect={() => navigate('/settings?tab=settings')} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-700 outline-none data-[highlighted]:bg-slate-100 dark:text-slate-200 dark:data-[highlighted]:bg-slate-800">
            <Settings className="h-4 w-4" /> Settings
          </DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-slate-200 dark:bg-slate-700" />
          {isError && <p role="alert" className="px-3 py-2 text-xs text-rose-600 dark:text-rose-300">Sign-out failed. Try again; your session may still be active.</p>}
          <DropdownMenu.Item disabled={isPending} onSelect={() => logout()} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2 text-sm text-rose-600 outline-none data-[highlighted]:bg-rose-50 dark:text-rose-300 dark:data-[highlighted]:bg-rose-500/10 data-[disabled]:opacity-50">
            <LogOut className="h-4 w-4" /> Sign out
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
