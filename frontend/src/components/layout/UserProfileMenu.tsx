import { ChevronDown, LogOut, User } from 'lucide-react';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import { useCurrentUser, useLogout } from '@hooks/useAuth';
import { LoadingSpinner } from '../shared/LoadingSpinner';

export function UserProfileMenu() {
  const { data: user, isLoading } = useCurrentUser();
  const { mutate: logout, isPending, isError } = useLogout();
  if (isLoading) return <LoadingSpinner size="sm" />;
  const email = user?.data?.email || 'Account';
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button type="button" aria-label={`Account menu: ${email}`} className="flex min-w-0 items-center gap-2 rounded-lg p-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 sm:gap-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-300"><User className="h-4 w-4" /></span>
          <span className="hidden max-w-[240px] truncate sm:block">{email}</span>
          <ChevronDown className="h-4 w-4 text-slate-500" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={12} className="surface z-[60] w-64 max-w-[calc(100vw-32px)] p-1.5">
          <DropdownMenu.Label className="break-words px-3 py-3">
            <span className="block text-xs text-slate-500 dark:text-slate-400">Signed in as</span>
            <span className="mt-1 block text-sm font-medium text-slate-900 dark:text-slate-200">{email}</span>
          </DropdownMenu.Label>
          <DropdownMenu.Separator className="my-1 h-px bg-slate-200 dark:bg-slate-700" />
          {isError && <p role="alert" className="px-3 py-2 text-xs text-rose-600 dark:text-rose-300">Sign-out failed. Try again; your session may still be active.</p>}
          <DropdownMenu.Item disabled={isPending} onSelect={() => logout()} className="flex cursor-pointer items-center gap-2 rounded-lg px-3 py-2.5 text-sm text-rose-600 outline-none data-[highlighted]:bg-rose-50 dark:text-rose-300 dark:data-[highlighted]:bg-rose-500/10 data-[disabled]:opacity-50">
            <LogOut className="h-4 w-4" />Logout
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
