import { AlertCircle } from 'lucide-react';

interface ErrorStateProps {
  title?: string;
  message: string;
  retry?: () => void;
}

export function ErrorState({ title = 'Error', message, retry }: ErrorStateProps) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-rose-500/20 bg-rose-500/5 p-4">
      <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
      <div className="min-w-0 flex-1">
      <h3 className="font-medium text-rose-200">{title}</h3>
      <p className="mt-1 break-words text-sm leading-relaxed text-slate-300">{message}</p>
      {retry && (
        <button
          onClick={retry}
          type="button"
          className="mt-3 rounded-lg border border-rose-500/30 px-3 py-2 text-sm font-medium text-rose-200 hover:bg-rose-500/10"
        >
          Try Again
        </button>
      )}
      </div>
    </div>
  );
}
