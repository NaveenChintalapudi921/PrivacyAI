import React from 'react';
import { InboxIcon } from 'lucide-react';

interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  action?: {
    label: string;
    onClick: () => void;
  };
}

export function EmptyState({
  title,
  description,
  icon,
  action,
}: EmptyStateProps) {
  return (
    <div className="surface flex flex-col items-center justify-center px-5 py-10 text-center">
      <div className="mb-4 rounded-xl border border-slate-700 bg-slate-900 p-3 text-emerald-400">{icon || <InboxIcon className="h-6 w-6" />}</div>
      <h3 className="mb-2 font-semibold text-slate-100">{title}</h3>
      {description && <p className="mb-5 max-w-md text-sm leading-relaxed text-slate-400">{description}</p>}
      {action && (
        <button
          onClick={action.onClick}
          type="button"
          className="rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-emerald-500"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}
