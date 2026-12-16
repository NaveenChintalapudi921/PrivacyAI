import type { HTMLAttributes } from 'react';

export function Separator({ className = '', orientation = 'horizontal', ...props }: HTMLAttributes<HTMLDivElement> & { orientation?: 'horizontal' | 'vertical' }) {
  return (
    <div
      role="separator"
      aria-orientation={orientation}
      className={`shrink-0 bg-slate-200 dark:bg-slate-800 ${orientation === 'horizontal' ? 'h-px w-full' : 'h-full w-px'} ${className}`}
      {...props}
    />
  );
}
