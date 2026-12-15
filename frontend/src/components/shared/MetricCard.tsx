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
    <div className="surface min-w-0 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-400">{title}</p>
          <p className="mt-3 break-words text-2xl font-semibold tracking-tight text-slate-100">{value}</p>
        </div>
        {icon && <div className="rounded-lg bg-blue-500/10 p-2 text-blue-400">{icon}</div>}
      </div>
      {description && <p className="mt-3 text-xs leading-relaxed text-slate-400">{description}</p>}
      {status && statusLabel && (
        <div className="mt-4">
          <StatusBadge status={status} label={statusLabel} />
        </div>
      )}
    </div>
  );
}
