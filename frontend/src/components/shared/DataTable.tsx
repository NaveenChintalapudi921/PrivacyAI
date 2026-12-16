import type { ReactNode } from 'react';
import { EmptyState } from './EmptyState';

type Column<T> = {
  key: string;
  title: string;
  render: (row: T) => ReactNode;
};

export function DataTable<T>({ label, columns, rows, rowKey, emptyTitle, emptyDescription }: {
  label: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  emptyTitle: string;
  emptyDescription?: string;
}) {
  if (!rows.length) return <EmptyState title={emptyTitle} description={emptyDescription} />;
  return (
    <div tabIndex={0} role="region" aria-label={label} className="surface max-w-full overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{label}</caption>
        <thead className="border-b border-slate-200 bg-slate-100 text-xs uppercase tracking-wider text-slate-600 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-400">
          <tr>{columns.map((column) => <th scope="col" key={column.key} className="whitespace-nowrap px-5 py-3.5 font-semibold">{column.title}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/70">
          {rows.map((row) => <tr key={rowKey(row)} className="transition-colors hover:bg-slate-50 dark:hover:bg-slate-700/20">
            {columns.map((column) => <td key={column.key} className="px-5 py-4 align-top text-slate-800 dark:text-slate-200">{column.render(row)}</td>)}
          </tr>)}
        </tbody>
      </table>
    </div>
  );
}
