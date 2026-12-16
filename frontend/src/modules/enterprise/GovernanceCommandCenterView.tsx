import { Link } from 'react-router-dom';
import {
  Activity,
  CheckCircle2,
  Download,
  FileCheck2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { PageHeader } from '@components/layout/PageLayout';
import { DataTable } from '@components/shared/DataTable';
import { StatusBadge } from '@components/shared/StatusBadge';
import { Button } from '@components/ui/button';
import type {
  AuditRecord,
  EnterpriseAnalytics,
  Membership,
  PrivacyIncident,
  PrivacyPolicy,
} from '../../types/enterprise';

interface GovernanceCommandCenterViewProps {
  organizationName: string;
  analytics: EnterpriseAnalytics | null;
  policies: PrivacyPolicy[];
  incidents: PrivacyIncident[];
  audit: AuditRecord[];
  auditVerified: boolean | null;
  auditTamperedIds: string[];
  compliance: unknown;
  memberships: Membership[];
  pendingReviewsCount: number;
  onRefresh: () => void;
  onExportCsv: () => void;
}

const RISK_COLORS: Record<string, string> = {
  low: '#10b981',
  medium: '#f59e0b',
  high: '#f97316',
  critical: '#ef4444',
};

export function GovernanceCommandCenterView({
  organizationName,
  analytics,
  policies,
  audit,
  auditVerified,
  auditTamperedIds,
  compliance,
  memberships,
  pendingReviewsCount,
  onRefresh,
  onExportCsv,
}: GovernanceCommandCenterViewProps) {
  const activeMembers = memberships.filter((m) => m.is_active).length;
  const activePolicies = policies.filter((p) => p.active).length;
  const docsProcessed = (analytics as unknown as { total_documents?: number; documents_processed?: number } | null)?.documents_processed
    ?? (analytics as unknown as { total_documents?: number } | null)?.total_documents
    ?? 0;

  const riskEntries = Object.entries(analytics?.risk_distribution || {}).map(([name, value]) => ({
    name: name.toUpperCase(),
    value: Number(value) || 0,
    color: RISK_COLORS[name.toLowerCase()] || '#64748b',
  })).filter((d) => d.value > 0);

  return (
    <>
      <PageHeader
        title="Privacy Governance Command Center"
        subtitle={`Monitor organizational privacy, AI governance, compliance and security activities${organizationName ? ` · ${organizationName}` : ''}.`}
        action={
          <div className="flex items-center gap-2">
            <Button type="button" onClick={onRefresh} className="border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Button type="button" onClick={onExportCsv} className="bg-emerald-600 text-white hover:bg-emerald-500">
              <Download className="h-4 w-4" /> Export Aggregate CSV
            </Button>
          </div>
        }
      />

      <div className="page-content space-y-6">
        {/* 5 Executive KPI Cards */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Active Members</span>
              <Users className="h-4 w-4 text-emerald-600" />
            </div>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{activeMembers}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Active Policies</span>
              <ShieldCheck className="h-4 w-4 text-emerald-600" />
            </div>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{activePolicies}</p>
          </div>
          <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex items-center justify-between text-xs font-medium text-amber-700">
              <span>Pending Reviews</span>
              <ShieldAlert className="h-4 w-4 text-amber-500" />
            </div>
            <p className="mt-2 text-2xl font-semibold text-amber-700">{pendingReviewsCount}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Documents Processed</span>
              <FileCheck2 className="h-4 w-4 text-teal-600" />
            </div>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{docsProcessed}</p>
          </div>
          <div className={`rounded-xl border bg-white p-4 shadow-sm transition-shadow hover:shadow-md ${auditVerified === false ? 'border-red-200' : 'border-emerald-200'}`}>
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Audit Integrity</span>
              <CheckCircle2 className={`h-4 w-4 ${auditVerified === false ? 'text-red-500' : 'text-emerald-600'}`} />
            </div>
            <p className={`mt-2 text-lg font-semibold ${auditVerified === false ? 'text-red-700' : auditVerified === true ? 'text-emerald-700' : 'text-slate-600'}`}>
              {auditVerified === true ? 'Verified' : auditVerified === false ? 'Failed' : 'Not reported'}
            </p>
          </div>
        </section>

        {/* Analytics & Risk Distribution */}
        <section className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">Risk Distribution</h2>
            {riskEntries.length > 0 ? (
              <div className="mt-4 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={riskEntries} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2}>
                      {riskEntries.map((entry) => <Cell key={entry.name} fill={entry.color} />)}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="mt-6 text-sm text-slate-500">No risk distribution data recorded for the current filter range.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">Policy & Compliance Overview</h2>
              <Link to="/enterprise?tab=Policies" className="text-xs font-medium text-emerald-700 hover:underline">View Policies</Link>
            </div>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-xs text-slate-500">Active Policies</dt><dd className="mt-1 text-lg font-semibold text-slate-900">{activePolicies}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-xs text-slate-500">Total Policies</dt><dd className="mt-1 text-lg font-semibold text-slate-900">{policies.length}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-xs text-slate-500">Compliance Status</dt><dd className="mt-1 text-sm font-semibold text-emerald-700">{compliance ? 'Evaluated' : 'Not reported'}</dd></div>
              <div className="rounded-lg bg-slate-50 p-3"><dt className="text-xs text-slate-500">Tampered Audit Records</dt><dd className="mt-1 text-lg font-semibold text-slate-900">{auditTamperedIds.length}</dd></div>
            </dl>
          </div>
        </section>

        {/* Recent Governance Activity */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-600" />
              <h2 className="font-semibold text-slate-900">Recent Governance Activity</h2>
            </div>
            <Link to="/approvals" className="text-xs font-medium text-emerald-700 hover:underline">View All Approvals</Link>
          </div>
          <DataTable
            label="Recent governance activity"
            rows={audit.slice(0, 10)}
            rowKey={(ev) => ev.id}
            emptyTitle="No governance events recorded"
            columns={[
              { key: 'event', title: 'Event', render: (ev) => <span className="font-medium text-slate-900">{ev.event_type}</span> },
              { key: 'target', title: 'Target', render: (ev) => <span className="font-mono text-xs text-slate-600">{(ev as unknown as { target_id?: string }).target_id || '—'}</span> },
              { key: 'status', title: 'Outcome', render: (ev) => <StatusBadge status={ev.result === 'SUCCESS' ? 'success' : 'info'} label={ev.result} /> },
              { key: 'time', title: 'Timestamp', render: (ev) => <span className="text-slate-500">{ev.timestamp ? new Date(ev.timestamp).toLocaleString() : '—'}</span> },
            ]}
          />
        </section>
      </div>
    </>
  );
}
