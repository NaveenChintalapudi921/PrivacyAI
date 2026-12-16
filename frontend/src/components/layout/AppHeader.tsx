import { useEffect, useRef } from 'react';
import {
  Activity, Bell, BrainCircuit, ChevronLeft, ChevronRight, ClipboardCheck, FileCheck2, FileText, LayoutDashboard, Menu,
  Moon, ScrollText, Shield, Sun, Users, X, type LucideIcon,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import { useCurrentUser, useEffectivePermissions } from '@hooks/useAuth';
import { useTheme } from '@hooks/useTheme';
import { useActiveOrganization } from '@services/organization';
import type { OrganizationRole } from '../../types/enterprise';
import { UserProfileMenu } from './UserProfileMenu';
import { OrganizationSelector } from '@components/shared/OrganizationSelector';

type NavigationItem = { label: string; path: string; icon: LucideIcon; roles?: OrganizationRole[]; permission?: string };
const reviewers: OrganizationRole[] = ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER'];
const securityRoles: OrganizationRole[] = [...reviewers, 'SECURITY_ANALYST', 'READ_ONLY_AUDITOR'];
const navigationItems: Array<{ section: string; items: NavigationItem[] }> = [
  { section: 'Workspace', items: [
    { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
    { label: 'Agent Workspace', path: '/workspace', icon: Shield },
    { label: 'Documents', path: '/documents', icon: FileText },
    { label: 'Privacy Studio', path: '/ai-processing', icon: FileCheck2 },
    { label: 'My Protected Documents', path: '/protected-documents', icon: FileCheck2 },
    { label: 'Demo Documents', path: '/demo-documents', icon: FileText },
  ] },
  { section: 'Governance', items: [
    { label: 'Approvals', path: '/approvals', icon: ClipboardCheck },
    { label: 'Privacy Reports', path: '/reports', icon: ScrollText },
    { label: 'Activity History', path: '/activity', icon: Activity },
  ] },
  { section: 'Administration', items: [
    { label: 'Members & Permissions', path: '/enterprise?tab=Members', icon: Users },
    { label: 'Policy Management', path: '/enterprise?tab=Policies', icon: Shield, roles: securityRoles },
    { label: 'Agent Administration', path: '/agents?tab=Command%20Center', icon: Shield, roles: ['ORGANIZATION_ADMIN'] },
  ] },
  { section: 'AI Management', items: [
    { label: 'AI Provider Management', path: '/ai-providers', icon: BrainCircuit, roles: ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER'] },
  ] },
];

interface AppSidebarProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  collapsed?: boolean;
  onCollapsedChange?: (collapsed: boolean) => void;
}

export function AppSidebar({ open = true, onOpenChange, collapsed = false, onCollapsedChange }: AppSidebarProps) {
  const location = useLocation();
  const organizationId = useActiveOrganization();
  const user = useCurrentUser();
  const effectivePerms = useEffectivePermissions(!!organizationId && !!user.data?.data.id);
  const effectivePermissions = effectivePerms.data?.permissions ?? [];
  const role = effectivePerms.data?.roles?.[0] as OrganizationRole | undefined;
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
      <aside ref={sidebar} aria-label="Main navigation" className={`fixed inset-y-0 left-0 z-50 flex h-[100dvh] flex-col border-r border-slate-200 bg-white transition-all duration-200 dark:border-slate-800 dark:bg-[#0d1526] lg:visible lg:translate-x-0 ${collapsed ? 'w-20' : 'w-64'} ${open ? 'visible translate-x-0' : 'invisible -translate-x-full'}`}>
        <div className="flex h-[72px] shrink-0 items-center justify-between border-b border-slate-200/80 px-4 dark:border-slate-800/80">
          <Link to="/dashboard" onClick={() => onOpenChange?.(false)} className="flex items-center gap-3 overflow-hidden text-slate-900 hover:text-emerald-600 dark:text-slate-50 dark:hover:text-white">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-emerald-500/30 bg-emerald-500/10"><Shield className="h-5 w-5 text-emerald-500 dark:text-emerald-400" /></span>
            {!collapsed && <span><span className="block text-sm font-semibold tracking-tight">PrivacyShield AI</span><span className="block text-[10px] tracking-[0.14em] text-slate-500 dark:text-slate-400">ENTERPRISE GOVERNANCE</span></span>}
          </Link>
          <button type="button" aria-label="Dismiss navigation" onClick={() => onOpenChange?.(false)} className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden"><X className="h-5 w-5" /></button>
          {onCollapsedChange && (
            <button
              type="button"
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              onClick={() => onCollapsedChange(!collapsed)}
              className="hidden rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:inline-flex"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
          )}
        </div>
        <nav id="primary-navigation" className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {navigationItems.map((group) => {
            const items = group.items.filter((item) => {
              if (item.permission && effectivePermissions.length > 0) {
                return effectivePermissions.includes(item.permission);
              }
              return !item.roles || (!!role && item.roles.includes(role));
            });
            if (!items.length) return null;
            return (
            <div key={group.section}>
              {!collapsed && <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400 dark:text-slate-500">{group.section}</p>}
              <ul className="space-y-1">
                {items.map((item) => {
                  const target = new URL(item.path, window.location.origin);
                  const itemTab = target.searchParams.get('tab');
                  const selected = location.pathname === target.pathname && (!itemTab || itemTab === activeTab) && (target.hash ? target.hash === location.hash : !location.hash);
                  const Icon = item.icon;
                  return <li key={item.label}>
                    <Link to={item.path} title={collapsed ? item.label : undefined} aria-current={selected ? 'page' : undefined} onClick={() => onOpenChange?.(false)}
                      className={`relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${collapsed ? 'justify-center' : ''} ${selected ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-200 before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-emerald-500 dark:before:bg-emerald-400' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/80 dark:hover:text-slate-100'}`}>
                      <Icon className={`h-[18px] w-[18px] shrink-0 ${selected ? 'text-emerald-600 dark:text-emerald-400' : ''}`} />{!collapsed && <span>{item.label}</span>}
                    </Link>
                  </li>;
                })}
              </ul>
            </div>
          ); })}
          {effectivePerms.isError && !collapsed && <p role="status" className="px-3 text-xs text-amber-600 dark:text-amber-300">Security navigation unavailable. <button className="underline" onClick={() => void effectivePerms.refetch()}>Retry</button></p>}
        </nav>
        <div className="border-t border-slate-200/80 px-5 py-4 text-xs leading-relaxed text-slate-500 dark:border-slate-800/80">
          {!collapsed ? <>Document protection.<br />Policy-controlled release.</> : <span className="block text-center">PS</span>}
        </div>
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
  const { theme, toggleTheme } = useTheme();
  const title = location.pathname === '/agents'
    ? `Agentic security / ${new URLSearchParams(location.search).get('tab') || 'Command Center'}`
    : location.pathname === '/enterprise'
    ? `Enterprise / ${new URLSearchParams(location.search).get('tab') || 'Dashboard'}`
    : ({ '/workspace': 'Agent Workspace', '/demo-documents': 'Demo Documents', '/dashboard': 'Overview', '/ai-processing': 'Privacy Studio', '/protected-documents': 'My Protected Documents', '/documents': 'Documents', '/reports': 'Privacy Reports', '/approvals': 'Approvals', '/activity': 'Audit & Monitoring', '/system-status': 'System Status' }[location.pathname] || 'Workspace');
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-sm dark:border-slate-800/80 dark:bg-slate-900/95">
      <div className="flex h-[72px] items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <button type="button" aria-label={sidebarOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={sidebarOpen} aria-controls="primary-navigation"
            onClick={() => onSidebarOpenChange?.(!sidebarOpen)} className="rounded-lg border border-slate-300 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden">
            {sidebarOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <div className="flex min-w-0 items-center gap-2 text-xs text-slate-500 dark:text-slate-400 sm:text-sm">
            <Link to="/dashboard" className="hidden font-medium text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200 sm:inline">PrivacyShield</Link>
            <span className="hidden text-slate-400 dark:text-slate-600 sm:inline">/</span>
            <p className="truncate font-medium text-slate-900 dark:text-slate-100">{title}</p>
          </div>
        </div>
        <div className="flex min-w-0 items-center gap-2 sm:gap-3">
          {!['/enterprise', '/agents', '/workspace'].includes(location.pathname) && <OrganizationSelector />}
          <Link
            to="/approvals"
            aria-label="Approvals and notifications"
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <Bell className="h-4 w-4" />
          </Link>
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <UserProfileMenu />
        </div>
      </div>
    </header>
  );
}
