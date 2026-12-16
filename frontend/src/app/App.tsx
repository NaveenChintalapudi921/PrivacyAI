import { Fragment, useState } from 'react';
import type { ReactNode } from 'react';
import { AppSidebar, AppHeader } from '@components/layout/AppHeader';
import { useActiveOrganization } from '@services/organization';

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const organizationId = useActiveOrganization();

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-900 dark:text-slate-50">
      <a href="#page-content" className="sr-only z-50 rounded-lg bg-emerald-600 p-3 text-white focus:not-sr-only focus:fixed focus:left-4 focus:top-4">
        Skip to content
      </a>
      <AppSidebar
        open={sidebarOpen}
        onOpenChange={setSidebarOpen}
        collapsed={sidebarCollapsed}
        onCollapsedChange={setSidebarCollapsed}
      />
      <div className={`flex min-w-0 flex-1 flex-col transition-all duration-200 ${sidebarCollapsed ? 'lg:pl-20' : 'lg:pl-64'}`}>
        <AppHeader sidebarOpen={sidebarOpen} onSidebarOpenChange={setSidebarOpen} />
        <Fragment key={organizationId}>{children}</Fragment>
      </div>
    </div>
  );
}
