import type { ReactNode } from 'react';

function Bone({ className = '' }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`rounded-lg bg-slate-200/80 motion-safe:animate-pulse dark:bg-[#17251E] ${className}`}
    />
  );
}

export function PageHeaderSkeleton() {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 px-4 pb-2 pt-8 sm:px-8" aria-hidden="true">
      <div className="space-y-2">
        <Bone className="h-7 w-56" />
        <Bone className="h-4 w-80 max-w-full" />
      </div>
      <Bone className="h-10 w-44 rounded-lg" />
    </div>
  );
}

export function KPICardSkeleton() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
      <div className="flex items-center justify-between">
        <Bone className="h-3.5 w-28" />
        <Bone className="h-8 w-8 rounded-lg" />
      </div>
      <Bone className="mt-4 h-7 w-20" />
    </div>
  );
}

export function CardSkeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
      <Bone className="h-5 w-40" />
      {Array.from({ length: lines }).map((_, idx) => (
        <Bone key={idx} className={`h-3.5 ${idx === lines - 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </div>
  );
}

export function ChartSkeleton() {
  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
      <div className="flex items-center justify-between">
        <Bone className="h-5 w-44" />
        <Bone className="h-4 w-24" />
      </div>
      <div className="flex h-36 items-end gap-3 pt-4">
        {[45, 70, 55, 85, 60, 90, 50].map((h, i) => (
          <div key={i} className="flex-1">
            <Bone className="w-full rounded-t-md" />
            <div style={{ height: `${h}%` }} />
          </div>
        ))}
      </div>
    </div>
  );
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
      <div className="border-b border-slate-200 px-4 py-3 dark:border-[#26382E]">
        <Bone className="h-4 w-48" />
      </div>
      <div className="divide-y divide-slate-200 dark:divide-[#26382E]">
        {Array.from({ length: rows }).map((_, i) => (
          <div key={i} className="flex items-center justify-between gap-4 px-4 py-3.5">
            <Bone className="h-4 w-1/3" />
            <Bone className="h-4 w-1/5" />
            <Bone className="h-4 w-1/6" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function FormSkeleton({ fields = 3 }: { fields?: number }) {
  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-[#26382E] dark:bg-[#111C17]">
      <Bone className="h-5 w-44" />
      {Array.from({ length: fields }).map((_, i) => (
        <div key={i} className="space-y-1.5">
          <Bone className="h-3.5 w-24" />
          <Bone className="h-10 w-full" />
        </div>
      ))}
      <Bone className="h-10 w-36" />
    </div>
  );
}

export function ListSkeleton({ items = 4 }: { items?: number }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: items }).map((_, i) => (
        <CardSkeleton key={i} lines={2} />
      ))}
    </div>
  );
}

export function ProfileSkeleton() {
  return (
    <div className="flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-[#26382E] dark:bg-[#111C17]">
      <Bone className="h-12 w-12 rounded-full" />
      <div className="space-y-2">
        <Bone className="h-4 w-36" />
        <Bone className="h-3.5 w-48" />
      </div>
    </div>
  );
}

function SkeletonWrapper({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="status" aria-label={label} className="space-y-6">
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

export function DashboardSkeleton() {
  return (
    <SkeletonWrapper label="Loading dashboard">
      <PageHeaderSkeleton />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 8 }).map((_, i) => <KPICardSkeleton key={i} />)}
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2"><ChartSkeleton /></div>
        <CardSkeleton lines={4} />
      </div>
      <TableSkeleton rows={5} />
    </SkeletonWrapper>
  );
}

export function AgentWorkspaceSkeleton() {
  return (
    <SkeletonWrapper label="Loading agent workspace">
      <PageHeaderSkeleton />
      <CardSkeleton lines={3} />
      <ListSkeleton items={3} />
    </SkeletonWrapper>
  );
}

export function PrivacyStudioSkeleton() {
  return (
    <SkeletonWrapper label="Loading privacy studio">
      <PageHeaderSkeleton />
      <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
        <FormSkeleton fields={2} />
        <CardSkeleton lines={5} />
      </div>
    </SkeletonWrapper>
  );
}

export function DocumentsSkeleton() {
  return (
    <SkeletonWrapper label="Loading documents">
      <PageHeaderSkeleton />
      <TableSkeleton rows={6} />
    </SkeletonWrapper>
  );
}

export function ApprovalsSkeleton() {
  return (
    <SkeletonWrapper label="Loading approvals">
      <PageHeaderSkeleton />
      <ListSkeleton items={4} />
    </SkeletonWrapper>
  );
}

export function ReportsSkeleton() {
  return (
    <SkeletonWrapper label="Loading privacy reports">
      <PageHeaderSkeleton />
      <ChartSkeleton />
      <TableSkeleton rows={4} />
    </SkeletonWrapper>
  );
}

export function ActivityHistorySkeleton() {
  return (
    <SkeletonWrapper label="Loading activity history">
      <PageHeaderSkeleton />
      <TableSkeleton rows={6} />
    </SkeletonWrapper>
  );
}

export function EnterpriseSkeleton() {
  return (
    <SkeletonWrapper label="Loading enterprise workspace">
      <PageHeaderSkeleton />
      <FormSkeleton fields={3} />
      <TableSkeleton rows={4} />
    </SkeletonWrapper>
  );
}

export const MembersSkeleton = EnterpriseSkeleton;
export const PolicyManagementSkeleton = EnterpriseSkeleton;
export const AgentAdministrationSkeleton = EnterpriseSkeleton;
