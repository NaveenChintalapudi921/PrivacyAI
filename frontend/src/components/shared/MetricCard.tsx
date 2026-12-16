import React from 'react';
import { StatusBadge, StatusType } from './StatusBadge';

interface MetricCardProps {
  title: string;
  value: string | number;
  status?: StatusType;
  statusLabel?: string;
  icon?: React.ReactNode;
  description?: string;
  trend?: 'up' | 'down' | 'stable';
}

export function MetricCard({
  title,
  value,
  status,
  statusLabel,
  icon,
  description,
}: MetricCardProps) {
  return (
    <div className="min-w-0 rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition-colors dark:border-slate-800 dark:bg-slate-800/80">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">{title}</p>
          <p className="mt-2.5 break-words text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">{value}</p>
        </div>
        {icon && <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 p-2 text-emerald-600 dark:text-emerald-400">{icon}</div>}
      </div>
      {description && <p className="mt-3 text-xs leading-relaxed text-slate-600 dark:text-slate-400">{description}</p>}
      {status && statusLabel && (
        <div className="mt-4">
          <StatusBadge status={status} label={statusLabel} />
        </div>
      )}
    </div>
  );
}
