import { Check, AlertCircle, Info } from 'lucide-react';

export type StatusType = 'success' | 'warning' | 'error' | 'info';

interface StatusBadgeProps {
  status: StatusType;
  label: string;
}

export function StatusBadge({ status, label }: StatusBadgeProps) {
  const statusClasses = {
    success: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20',
    warning: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
    error: 'bg-rose-500/10 text-rose-300 border-rose-500/20',
    info: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20',
  };

  const icons = {
    success: <Check className="h-3 w-3" />,
    warning: <AlertCircle className="h-3 w-3" />,
    error: <AlertCircle className="h-3 w-3" />,
    info: <Info className="h-3 w-3" />,
  };

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${statusClasses[status]}`}
    >
      {icons[status]}
      {label}
    </span>
  );
}
