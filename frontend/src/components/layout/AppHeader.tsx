import { useEffect, useRef } from 'react';
import {
  Activity, ClipboardCheck, FileCheck2, FileText, LayoutDashboard, Menu,
  ScrollText, Shield, Users, X, type LucideIcon,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { useCurrentUser } from '@hooks/useAuth';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { useActiveOrganization } from '@services/organization';
import type { OrganizationRole } from '../../types/enterprise';
import { UserProfileMenu } from './UserProfileMenu';
import { OrganizationSelector } from '@components/shared/OrganizationSelector';

type NavigationItem = { label: string; path: string; icon: LucideIcon; roles?: OrganizationRole[] };
const reviewers: OrganizationRole[] = ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER'];
const securityRoles: OrganizationRole[] = [...reviewers, 'SECURITY_ANALYST', 'READ_ONLY_AUDITOR'];
const navigationItems: Array<{ section: string; items: NavigationItem[] }> = [
  { section: 'Privacy workspace', items: [
    { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
    { label: 'Privacy Studio', path: '/ai-processing', icon: FileCheck2 },
    { label: 'My Protected Documents', path: '/protected-documents', icon: FileCheck2 },
    { label: 'Agent Workspace', path: '/workspace', icon: Shield },
    { label: 'Documents', path: '/documents', icon: FileText },
    { label: 'Demo Documents', path: '/demo-documents', icon: FileText },
    { label: 'Approvals', path: '/approvals', icon: ClipboardCheck },
    { label: 'Privacy Reports', path: '/reports', icon: ScrollText },
    { label: 'Activity History', path: '/activity', icon: Activity },
  ] },
  { section: 'Organization', items: [
    { label: 'Members & Permissions', path: '/enterprise?tab=Members', icon: Users },
    { label: 'Policy Management', path: '/enterprise?tab=Policies', icon: Shield, roles: securityRoles },
    { label: 'Agent Administration', path: '/agents?tab=Command%20Center', icon: Shield, roles: ['ORGANIZATION_ADMIN'] },
  ] },
];

interface AppSidebarProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export function AppSidebar({ open = true, onOpenChange }: AppSidebarProps) {
  const location = useLocation();
  const organizationId = useActiveOrganization();
  const user = useCurrentUser();
  const memberships = useQuery({
    queryKey: ['agentMemberships', organizationId],
    queryFn: () => enterpriseApi.memberships(organizationId),
    enabled: !!organizationId && !!user.data?.data.id,
    staleTime: 30_000,
  });
  const role = !memberships.isError && memberships.data?.data.results.find((member) =>
    String(member.user) === String(user.data?.data.id) && member.is_active,
  )?.role;
  const sidebar = useRef<HTMLElement>(null);
  const activeTab = new URLSearchParams(location.search).get('tab') || (location.pathname === '/agents' ? 'Command Center' : 'Dashboard');

  useEffect(() => {
    if (!open || !window.matchMedia('(max-width: 1023px)').matches) return;
    const previous = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const focusable = () => Array.from(sidebar.current?.querySelectorAll<HTMLElement>('a[href], button') || []);
    focusable()[0]?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onOpenChange?.(false);
      if (event.key !== 'Tab') return;
      const elements = focusable();
      const first = elements[0];
      const last = elements[elements.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener('keydown', handleKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', handleKey);
      if (previous instanceof HTMLElement) previous.focus();
    };
  }, [open, onOpenChange]);

  return (
    <>
      {open && <div aria-hidden="true" onClick={() => onOpenChange?.(false)} className="fixed inset-0 z-40 bg-slate-950/70 lg:hidden" />}
      <aside ref={sidebar} aria-label="Main navigation" className={`fixed inset-y-0 left-0 z-50 flex h-[100dvh] w-64 flex-col border-r border-slate-700 bg-[#111c2f] transition-transform lg:visible lg:translate-x-0 ${open ? 'visible translate-x-0' : 'invisible -translate-x-full'}`}>
        <div className="flex h-[76px] shrink-0 items-center justify-between px-5">
          <Link to="/dashboard" onClick={() => onOpenChange?.(false)} className="flex items-center gap-3 text-slate-50 hover:text-white">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/10"><Shield className="h-6 w-6 text-blue-400" /></span>
            <span><span className="block text-base font-semibold tracking-tight">PrivacyShield AI</span><span className="block text-[10px] tracking-[0.16em] text-slate-400">PRIVACY WORKSPACE</span></span>
          </Link>
          <button type="button" aria-label="Dismiss navigation" onClick={() => onOpenChange?.(false)} className="rounded-lg p-1 text-slate-400 lg:hidden"><X className="h-5 w-5" /></button>
        </div>
        <nav id="primary-navigation" className="flex-1 space-y-7 overflow-y-auto px-3 py-5">
          {navigationItems.map((group) => {
            const items = group.items.filter((item) => !item.roles || (!!role && item.roles.includes(role)));
            if (!items.length) return null;
            return (
            <div key={group.section}>
              <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">{group.section}</p>
              <ul className="space-y-1">
                {items.map((item) => {
                  const target = new URL(item.path, window.location.origin);
                  const itemTab = target.searchParams.get('tab');
                  const selected = location.pathname === target.pathname && (!itemTab || itemTab === activeTab) && (target.hash ? target.hash === location.hash : !location.hash);
                  const Icon = item.icon;
                  return <li key={item.label}>
                    <Link to={item.path} aria-current={selected ? 'page' : undefined} onClick={() => onOpenChange?.(false)}
                      className={`relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] font-medium ${selected ? 'bg-blue-500/10 text-blue-200 before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-blue-400' : 'text-slate-400 hover:bg-slate-800 hover:text-slate-100'}`}>
                      <Icon className={`h-[18px] w-[18px] shrink-0 ${selected ? 'text-blue-400' : ''}`} />{item.label}
                    </Link>
                  </li>;
                })}
              </ul>
            </div>
          ); })}
          {memberships.isError && <p role="status" className="px-3 text-xs text-amber-300">Security navigation unavailable. <button className="underline" onClick={() => void memberships.refetch()}>Retry</button></p>}
        </nav>
        <div className="px-5 py-5 text-xs leading-relaxed text-slate-500">Document protection.<br />Policy-controlled release.</div>
      </aside>
    </>
  );
}

interface AppHeaderProps {
  sidebarOpen?: boolean;
  onSidebarOpenChange?: (open: boolean) => void;
}

export function AppHeader({ sidebarOpen = true, onSidebarOpenChange }: AppHeaderProps) {
  const location = useLocation();
  const title = location.pathname === '/agents'
    ? `Agentic security / ${new URLSearchParams(location.search).get('tab') || 'Command Center'}`
    : location.pathname === '/enterprise'
    ? `Enterprise / ${new URLSearchParams(location.search).get('tab') || 'Dashboard'}`
    : ({ '/workspace': 'Agent Workspace', '/demo-documents': 'Demo Documents', '/dashboard': 'Privacy Dashboard', '/ai-processing': 'Privacy Studio', '/protected-documents': 'My Protected Documents', '/documents': 'Documents', '/reports': 'Privacy Reports', '/approvals': 'Approvals', '/activity': 'Activity History', '/system-status': 'System Status' }[location.pathname] || 'Workspace');
  return (
    <header className="sticky top-0 z-30 border-b border-slate-700/70 bg-slate-900/95">
      <div className="flex h-[72px] items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button type="button" aria-label={sidebarOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={sidebarOpen} aria-controls="primary-navigation"
            onClick={() => onSidebarOpenChange?.(!sidebarOpen)} className="rounded-lg border border-slate-700 p-2 text-slate-400 lg:hidden">
            {sidebarOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <p className="truncate text-xs text-slate-400 sm:text-sm">{title}</p>
        </div>
        <div className="flex min-w-0 items-center gap-3">
          {!['/enterprise', '/agents', '/workspace'].includes(location.pathname) && <OrganizationSelector />}
          <UserProfileMenu />
        </div>
      </div>
    </header>
  );
}
