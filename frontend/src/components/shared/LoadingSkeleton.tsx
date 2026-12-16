interface LoadingSkeletonProps {
  className?: string;
  lines?: number;
  variant?: 'card' | 'table' | 'text';
}

export function LoadingSkeleton({ className = '', lines = 3, variant = 'text' }: LoadingSkeletonProps) {
  if (variant === 'card') {
    return (
      <div className={`animate-pulse rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-800/60 ${className}`}>
        <div className="h-3 w-24 rounded bg-slate-200 dark:bg-slate-700" />
        <div className="mt-4 h-7 w-20 rounded bg-slate-200 dark:bg-slate-700" />
        <div className="mt-3 h-3 w-32 rounded bg-slate-200 dark:bg-slate-700" />
      </div>
    );
  }

  if (variant === 'table') {
    return (
      <div className={`animate-pulse space-y-3 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-800/60 ${className}`}>
        <div className="h-4 w-1/3 rounded bg-slate-200 dark:bg-slate-700" />
        {Array.from({ length: lines }).map((_, idx) => (
          <div key={idx} className="flex items-center gap-4 border-t border-slate-100 pt-3 dark:border-slate-800">
            <div className="h-3.5 w-1/4 rounded bg-slate-200 dark:bg-slate-700" />
            <div className="h-3.5 w-1/3 rounded bg-slate-200 dark:bg-slate-700" />
            <div className="h-3.5 w-1/5 rounded bg-slate-200 dark:bg-slate-700" />
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className={`animate-pulse space-y-2.5 ${className}`}>
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className={`h-3.5 rounded bg-slate-200 dark:bg-slate-700 ${idx === lines - 1 ? 'w-2/3' : 'w-full'}`}
        />
      ))}
    </div>
  );
}
