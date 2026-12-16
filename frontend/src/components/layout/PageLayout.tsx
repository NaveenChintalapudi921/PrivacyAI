import React from 'react';
import { Link } from 'react-router-dom';

export function Breadcrumbs() {
  return (
    <nav aria-label="Breadcrumb" className="text-xs text-slate-500 dark:text-slate-400">
      <Link to="/dashboard" className="hover:text-slate-900 dark:hover:text-slate-200">Workspace</Link>
    </nav>
  );
}

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}

export function PageHeader({ title, subtitle, action }: PageHeaderProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 px-4 pb-2 pt-8 sm:px-6 lg:px-8">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-slate-600 dark:text-slate-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

interface PageContainerProps {
  children: React.ReactNode;
}

export function PageContainer({ children }: PageContainerProps) {
  return <main id="page-content" tabIndex={-1} className="min-w-0 flex-1 bg-slate-50 pb-8 dark:bg-slate-900">{children}</main>;
}
