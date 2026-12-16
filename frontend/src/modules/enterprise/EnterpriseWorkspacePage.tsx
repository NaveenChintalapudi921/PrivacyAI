import { useEffect, useState, type FormEvent } from 'react';
import { isAxiosError } from 'axios';
import { useSearchParams } from 'react-router-dom';
import { enterpriseApi } from '@services/api/enterpriseApi';
import { authAPI } from '@services/api/endpoints';
import { setActiveOrganization } from '@services/organization';
import type {
  AuditRecord,
  CopilotResponse,
  DocumentReview,
  EnterpriseAnalytics,
  Membership,
  Organization,
  OrganizationInvitation,
  OrganizationRole,
  PolicyEvaluation,
  PrivacyIncident,
  PrivacyPolicy,
} from '../../types/enterprise';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { MemberManagementView } from './MemberManagementView';
import { GovernanceCommandCenterView } from './GovernanceCommandCenterView';
import { MetricCard } from '@components/shared/MetricCard';
import { StatusBadge } from '@components/shared/StatusBadge';
import { DataTable } from '@components/shared/DataTable';
import { ConfirmDialog } from '@components/shared/ConfirmDialog';
import { Building2, ShieldCheck, Users, ScrollText } from 'lucide-react';
import {
  BarChart,
  Bar,
  CartesianGrid,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';

type ComplianceData = {
  frameworks: Array<Record<string, unknown>>;
  evidence: Array<Record<string, unknown>>;
};

const TABS = ['Dashboard', 'Reviews', 'Policies', 'Incidents', 'Audit Logs', 'Compliance', 'Members'];
const REVIEWER_ROLES: OrganizationRole[] = ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER'];
const ROLES: OrganizationRole[] = [
  'ORGANIZATION_ADMIN',
  'PRIVACY_OFFICER',
  'SECURITY_ANALYST',
  'STANDARD_USER',
  'READ_ONLY_AUDITOR',
];
const POLICY_EDIT_ROLES: OrganizationRole[] = [
  'ORGANIZATION_ADMIN',
  'PRIVACY_OFFICER',
  'SECURITY_ANALYST',
];
const ROLE_LABELS: Record<OrganizationRole, string> = {
  ORGANIZATION_ADMIN: 'Organization admin',
  PRIVACY_OFFICER: 'Privacy officer',
  SECURITY_ANALYST: 'Security analyst',
  STANDARD_USER: 'Standard user',
  READ_ONLY_AUDITOR: 'Read-only auditor',
};

function getAuditFilters(eventType: string, startDate: string, endDate: string) {
  return {
    ...(eventType.trim() ? { event_type: eventType.trim() } : {}),
    ...(startDate ? { start: `${startDate}T00:00:00Z` } : {}),
    ...(endDate ? { end: `${endDate}T23:59:59.999999Z` } : {}),
  };
}

export function EnterpriseWorkspacePage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedTab = searchParams.get('tab') || 'Dashboard';
  const tab = TABS.includes(requestedTab) ? requestedTab : 'Dashboard';
  const [analytics, setAnalytics] = useState<EnterpriseAnalytics | null>(null);
  const [policies, setPolicies] = useState<PrivacyPolicy[]>([]);
  const [incidents, setIncidents] = useState<PrivacyIncident[]>([]);
  const [audit, setAudit] = useState<AuditRecord[]>([]);
  const [auditVerified, setAuditVerified] = useState<boolean | null>(null);
  const [auditTamperedIds, setAuditTamperedIds] = useState<string[]>([]);
  const [compliance, setCompliance] = useState<ComplianceData>({ frameworks: [], evidence: [] });
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [invitations, setInvitations] = useState<OrganizationInvitation[]>([]);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [activeOrganizationId, setActiveOrganizationId] = useState('');
  const [currentUserId, setCurrentUserId] = useState<string | number | null>(null);
  const [loading, setLoading] = useState(true);
  const [filterLoading, setFilterLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [showCreateOrganization, setShowCreateOrganization] = useState(false);
  const [organizationName, setOrganizationName] = useState('');
  const [organizationSlug, setOrganizationSlug] = useState('');
  const [policyName, setPolicyName] = useState('');
  const [policyDescription, setPolicyDescription] = useState('');
  const [riskThreshold, setRiskThreshold] = useState('75');
  const [maxResidualRisk, setMaxResidualRisk] = useState('100');
  const [blockedEntityTypes, setBlockedEntityTypes] = useState('');
  const [defaultProtectionAction, setDefaultProtectionAction] = useState('pseudonymize');
  const [policyEvaluations, setPolicyEvaluations] = useState<Record<string, PolicyEvaluation>>({});
  const [incidentTitle, setIncidentTitle] = useState('');
  const [incidentDescription, setIncidentDescription] = useState('');
  const [incidentSeverity, setIncidentSeverity] = useState('MEDIUM');
  const [invitedEmail, setInvitedEmail] = useState('');
  const [invitedRole, setInvitedRole] = useState<OrganizationRole>('STANDARD_USER');
  const [createdInvitationToken, setCreatedInvitationToken] = useState('');
  const [acceptToken, setAcceptToken] = useState('');
  const [auditEventType, setAuditEventType] = useState('');
  const [auditStartDate, setAuditStartDate] = useState('');
  const [auditEndDate, setAuditEndDate] = useState('');
  const [analyticsStartDate, setAnalyticsStartDate] = useState('');
  const [analyticsEndDate, setAnalyticsEndDate] = useState('');
  const [analyticsRiskLevel, setAnalyticsRiskLevel] = useState('');
  const [analyticsVerification, setAnalyticsVerification] = useState('');
  const [analyticsProcessing, setAnalyticsProcessing] = useState('');
  const [analyticsCategory, setAnalyticsCategory] = useState('');
  const [copilotQuestion, setCopilotQuestion] = useState('');
  const [copilotAnswer, setCopilotAnswer] = useState<CopilotResponse | null>(null);
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [simulationRisk, setSimulationRisk] = useState('0');
  const [simulationMode, setSimulationMode] = useState('LOCAL_ONLY');
  const [simulationVerification, setSimulationVerification] = useState('PENDING');
  const [reviewRequests, setReviewRequests] = useState<DocumentReview[]>([]);
  const [reviewReasons, setReviewReasons] = useState<Record<string, string>>({});
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewError, setReviewError] = useState('');
  const [lastReviewDecision, setLastReviewDecision] = useState<DocumentReview | null>(null);
  const [requireHumanReview, setRequireHumanReview] = useState(false);
  const [requireSeparationOfDuties, setRequireSeparationOfDuties] = useState(false);
  const [membershipToRemove, setMembershipToRemove] = useState<Membership | null>(null);

  const loadEnterpriseData = async (organizationId: string) => {
    setLoading(true);
    setError('');
    setReviewError('');
    setReviewRequests([]);
    setLastReviewDecision(null);
    setActiveOrganization(organizationId);
    try {
      const [
        analyticsResponse,
        policiesResponse,
        incidentsResponse,
        auditResponse,
        verifyResponse,
        complianceResponse,
        membershipsResponse,
        invitationsResponse,
        userResponse,
      ] = await Promise.all([
        enterpriseApi.analytics(),
        enterpriseApi.policies(),
        enterpriseApi.incidents(),
        enterpriseApi.audit(),
        enterpriseApi.verifyAudit(),
        enterpriseApi.compliance(),
        enterpriseApi.memberships(organizationId).catch(() => null),
        enterpriseApi.invitations().catch(() => null),
        authAPI.getCurrentUser(),
      ]);
      setAnalytics(analyticsResponse.data);
      setPolicies(policiesResponse.data.results);
      setIncidents(incidentsResponse.data.results);
      setAudit(auditResponse.data.results);
      setAuditVerified(verifyResponse.data.verified);
      setAuditTamperedIds(verifyResponse.data.tampered_record_ids);
      setCompliance(complianceResponse.data);
      setMemberships(membershipsResponse?.data.results ?? []);
      setInvitations(invitationsResponse?.data.results ?? []);
      setCurrentUserId(userResponse.data.id);
      setActiveOrganizationId(organizationId);
      const membership = membershipsResponse?.data.results.find(
        (item) => String(item.user) === String(userResponse.data.id) && item.is_active,
      );
      if (membership && REVIEWER_ROLES.includes(membership.role)) {
        setReviewLoading(true);
        setReviewError('');
        try {
          const reviewResponse = await enterpriseApi.reviews();
          setReviewRequests(reviewResponse.data.results);
        } catch {
          setReviewRequests([]);
          setReviewError('The approval queue could not be loaded. Confirm your organization reviewer access and retry.');
        } finally {
          setReviewLoading(false);
        }
      } else {
        setReviewRequests([]);
        setReviewError('');
      }
    } catch {
      setError('Workspace data could not be loaded. Check your organization access and try again.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    const initialize = async () => {
      try {
        const response = await enterpriseApi.organizations();
        if (!active) return;
        const rows = response.data.results;
        setOrganizations(rows);
        const storedId = localStorage.getItem('organizationId');
        const selected = rows.find((organization) => organization.id === storedId) || rows[0];
        if (selected) {
          await loadEnterpriseData(selected.id);
        } else {
          setActiveOrganization('');
          setLoading(false);
        }
      } catch {
        if (active) {
          setError('Organizations could not be loaded. Check your sign-in and try again.');
          setLoading(false);
        }
      }
    };
    void initialize();
    return () => {
      active = false;
    };
  }, []);

  const currentMembership = memberships.find(
    (membership) => String(membership.user) === String(currentUserId) && membership.is_active,
  );
  const currentRole = currentMembership?.role;
  const canEditPolicies = currentRole ? POLICY_EDIT_ROLES.includes(currentRole) : false;
  const canManageOrganization = currentRole === 'ORGANIZATION_ADMIN';
  const canReviewDocuments = currentRole ? REVIEWER_ROLES.includes(currentRole) : false;
  const changeOrganization = async (organizationId: string) => {
    setError('');
    setSuccess('');
    setCopilotAnswer(null);
    setPolicyEvaluations({});
    setMembershipToRemove(null);
    setActiveOrganizationId(organizationId);
    await loadEnterpriseData(organizationId);
  };

  const createOrganization = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.createOrganization(organizationName.trim(), organizationSlug.trim());
      const created = response.data;
      setOrganizations((current) => [...current, created]);
      setOrganizationName('');
      setOrganizationSlug('');
      setShowCreateOrganization(false);
      await loadEnterpriseData(created.id);
      setSuccess(`Organization "${created.name}" created.`);
    } catch {
      setError('Organization could not be created. Check that the name and slug are valid and unique.');
    } finally {
      setSaving(false);
    }
  };

  const createPolicy = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.createPolicy(
        policyName.trim(),
        policyDescription.trim(),
        {
          require_local_only: true,
          high_risk_threshold: Number(riskThreshold),
          block_failed_verification: true,
          require_human_review: requireHumanReview || requireSeparationOfDuties,
          require_separation_of_duties: requireSeparationOfDuties,
          max_residual_risk_score: Number(maxResidualRisk),
          blocked_entity_types: blockedEntityTypes
            .split(',')
            .map((entityType) => entityType.trim().toUpperCase())
            .filter(Boolean),
          default_action: defaultProtectionAction,
        },
      );
      setPolicies((current) => [response.data, ...current]);
      setPolicyName('');
      setPolicyDescription('');
      setBlockedEntityTypes('');
      setRequireHumanReview(false);
      setRequireSeparationOfDuties(false);
      setSuccess('Privacy policy created.');
    } catch {
      setError('Policy creation failed. Your organization role may not have permission.');
    } finally {
      setSaving(false);
    }
  };

  const evaluatePolicy = async (policy: PrivacyPolicy) => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.simulatePolicy(policy.id, {
        risk_score: Number(simulationRisk),
        privacy_mode: simulationMode,
        verification_status: simulationVerification,
      });
      setPolicyEvaluations((current) => ({ ...current, [policy.id]: response.data }));
      setSuccess(`Policy "${policy.name}" simulated using the displayed synthetic inputs.`);
    } catch {
      setError('Policy evaluation failed. Your organization role may not have permission.');
    } finally {
      setSaving(false);
    }
  };

  const applyAnalyticsFilters = async () => {
    setFilterLoading(true);
    setError('');
    try {
      const response = await enterpriseApi.analytics({
        ...(analyticsStartDate ? { start: analyticsStartDate } : {}),
        ...(analyticsEndDate ? { end: analyticsEndDate } : {}),
        ...(analyticsRiskLevel ? { risk_level: analyticsRiskLevel } : {}),
        ...(analyticsVerification ? { verification_status: analyticsVerification } : {}),
        ...(analyticsProcessing ? { processing_status: analyticsProcessing } : {}),
        ...(analyticsCategory ? { entity_category: analyticsCategory } : {}),
      });
      setAnalytics(response.data);
    } catch {
      setError('Analytics could not be filtered. Check the date range and try again.');
    } finally {
      setFilterLoading(false);
    }
  };

  const exportAnalytics = async () => {
    setSaving(true);
    setError('');
    try {
      const response = await enterpriseApi.exportAnalytics({
        ...(analyticsStartDate ? { start: analyticsStartDate } : {}),
        ...(analyticsEndDate ? { end: analyticsEndDate } : {}),
        ...(analyticsRiskLevel ? { risk_level: analyticsRiskLevel } : {}),
        ...(analyticsVerification ? { verification_status: analyticsVerification } : {}),
        ...(analyticsProcessing ? { processing_status: analyticsProcessing } : {}),
        ...(analyticsCategory ? { entity_category: analyticsCategory } : {}),
      });
      const url = URL.createObjectURL(response.data);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = 'privacy-analytics.csv';
      window.document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setSuccess('Aggregated privacy analytics export started.');
    } catch {
      setError('Analytics export failed.');
    } finally {
      setSaving(false);
    }
  };

  const askEnterpriseCopilot = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!copilotQuestion.trim() || copilotLoading) return;
    setCopilotLoading(true);
    setError('');
    setCopilotAnswer(null);
    try {
      const response = await enterpriseApi.copilot(copilotQuestion.trim());
      setCopilotAnswer(response.data);
    } catch {
      setError('Privacy Copilot could not summarize the selected organization data.');
    } finally {
      setCopilotLoading(false);
    }
  };

  const createIncident = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.createIncident(
        incidentTitle.trim(),
        incidentSeverity,
        incidentDescription.trim(),
      );
      setIncidents((current) => [response.data, ...current]);
      setIncidentTitle('');
      setIncidentDescription('');
      setSuccess('Incident recorded.');
    } catch {
      setError('Incident creation failed. Your organization role may not have permission.');
    } finally {
      setSaving(false);
    }
  };

  const createInvitation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    setCreatedInvitationToken('');
    try {
      const response = await enterpriseApi.createInvitation(invitedEmail.trim(), invitedRole);
      setInvitations((current) => [response.data.invitation, ...current]);
      setCreatedInvitationToken(response.data.accept_token);
      setInvitedEmail('');
      setSuccess('Invitation created. Copy the one-time token and deliver it to the invited person securely.');
    } catch {
      setError('Invitation creation failed. Only organization admins can invite members.');
    } finally {
      setSaving(false);
    }
  };

  const acceptInvitation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.acceptInvitation(acceptToken.trim());
      const orgResponse = await enterpriseApi.organizations();
      setOrganizations(orgResponse.data.results);
      setAcceptToken('');
      await loadEnterpriseData(response.data.organization);
      setSuccess('Invitation accepted. You now have access to the organization.');
    } catch (caught) {
      setError(isAxiosError<{ error_code?: string }>(caught) && caught.response?.data.error_code === 'INVITATION_MEMBERSHIP_CONFLICT'
        ? 'This account already has a different role or inactive membership. An organization admin must review it in Members & Permissions; accepting an invitation will not change existing access.'
        : 'Invitation could not be accepted. Check the token, signed-in email, and expiration.');
    } finally {
      setSaving(false);
    }
  };

  const revokeInvitation = async (invitation: OrganizationInvitation) => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.revokeInvitation(invitation.id);
      setInvitations((current) => current.map((item) => item.id === invitation.id ? response.data : item));
      setSuccess('Invitation revoked.');
    } catch {
      setError('Invitation could not be revoked.');
    } finally {
      setSaving(false);
    }
  };

  const changeMembershipRole = async (membership: Membership, role: OrganizationRole) => {
    if (!activeOrganizationId || role === membership.role) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.updateMembership(activeOrganizationId, membership.id, role);
      setMemberships((current) => current.map((item) => item.id === membership.id ? response.data : item));
      setSuccess('Member role updated.');
    } catch {
      setError('Member role could not be updated.');
    } finally {
      setSaving(false);
    }
  };

  const removeMembership = async (membership: Membership) => {
    if (!activeOrganizationId) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      await enterpriseApi.removeMembership(activeOrganizationId, membership.id);
      setMemberships((current) => current.map((item) =>
        item.id === membership.id ? { ...item, is_active: false } : item,
      ));
      setSuccess('Organization membership removed.');
      setMembershipToRemove(null);
    } catch {
      setError('Membership could not be removed.');
    } finally {
      setSaving(false);
    }
  };

  const applyAuditFilters = async () => {
    setFilterLoading(true);
    setError('');
    try {
      const response = await enterpriseApi.audit(getAuditFilters(auditEventType, auditStartDate, auditEndDate));
      setAudit(response.data.results);
    } catch {
      setError('Audit history could not be filtered.');
    } finally {
      setFilterLoading(false);
    }
  };

  const exportAudit = async () => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.exportAudit(getAuditFilters(auditEventType, auditStartDate, auditEndDate));
      const url = URL.createObjectURL(response.data);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = 'privacy-audit.csv';
      window.document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setSuccess('Audit CSV export started.');
    } catch {
      setError('Audit export failed.');
    } finally {
      setSaving(false);
    }
  };

  const decideReview = async (
    review: DocumentReview,
    decision: 'APPROVED' | 'REJECTED',
  ) => {
    const reason = reviewReasons[review.id] || '';
    if (decision === 'REJECTED' && !reason.trim()) {
      setReviewError('Provide a reason before rejecting a protected document release.');
      return;
    }
    setSaving(true);
    setReviewError('');
    setSuccess('');
    try {
      const response = await enterpriseApi.decideReview(review.id, decision, reason.trim());
      setReviewRequests((current) => current.filter((item) => item.id !== review.id));
      setReviewReasons((current) => {
        const next = { ...current };
        delete next[review.id];
        return next;
      });
      setLastReviewDecision(response.data);
      setSuccess(`Document release ${decision.toLowerCase()} successfully.`);
      try {
        const analyticsResponse = await enterpriseApi.analytics();
        setAnalytics(analyticsResponse.data);
      } catch {
        setError('The review decision was saved, but dashboard metrics could not be refreshed.');
      }
    } catch {
      setReviewError('The decision was not recorded. The request may already be decided or reviewer access may have changed; refresh the workspace and retry.');
    } finally {
      setSaving(false);
    }
  };

  const invitationAcceptanceForm = (
    <form onSubmit={acceptInvitation} className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-3">
      <h2 className="font-semibold text-slate-100 md:col-span-3">Accept an organization invitation</h2>
      <label className="text-xs text-slate-400 md:col-span-2">
        One-time invitation token
        <input value={acceptToken} onChange={(event) => setAcceptToken(event.target.value)} required className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
      </label>
      <button disabled={saving} className="self-end rounded bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
        {saving ? 'Checking…' : 'Accept invitation'}
      </button>
      <p className="text-xs text-slate-400 md:col-span-3">The invitation is bound to the email address of the signed-in account.</p>
    </form>
  );

  if (loading) return <PageContainer><PageHeader title="Enterprise Privacy Management" subtitle="Loading your organization workspace." /><div className="page-content"><LoadingSpinner text="Loading enterprise workspace..." /></div></PageContainer>;

  if (tab === 'Dashboard' && activeOrganizationId && !loading) {
    const activeOrg = organizations.find((o) => o.id === activeOrganizationId);
    return (
      <PageContainer>
        <GovernanceCommandCenterView
          organizationName={activeOrg?.name || ''}
          analytics={analytics}
          policies={policies}
          incidents={incidents}
          audit={audit}
          auditVerified={auditVerified}
          auditTamperedIds={auditTamperedIds}
          compliance={compliance}
          memberships={memberships}
          pendingReviewsCount={0}
          onRefresh={() => void loadEnterpriseData(activeOrganizationId)}
          onExportCsv={() => void exportAnalytics()}
        />
      </PageContainer>
    );
  }

  if (tab === 'Members' && activeOrganizationId && !loading) {
    const activeOrg = organizations.find((o) => o.id === activeOrganizationId);
    return (
      <PageContainer>
        <MemberManagementView
          organizationName={activeOrg?.name || ''}
          memberships={memberships}
          invitations={invitations}
          currentUserId={currentUserId}
          canManageOrganization={canManageOrganization}
          saving={saving}
          onRefresh={() => void loadEnterpriseData(activeOrganizationId)}
          onChangeRole={changeMembershipRole}
          onRemoveMember={(m) => setMembershipToRemove(m)}
          onCreateInvitation={async (email, role) => {
            setSaving(true);
            setError('');
            try {
              const res = await enterpriseApi.createInvitation(email, role);
              setInvitations((prev) => [res.data.invitation, ...prev]);
              return res.data.accept_token || null;
            } catch {
              setError('Could not create invitation.');
              return null;
            } finally {
              setSaving(false);
            }
          }}
          onRevokeInvitation={revokeInvitation}
        />
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <PageHeader title="Enterprise Privacy Management" subtitle="Organization-scoped policies, incidents, compliance evidence, and audit history." />
      <div className="page-content enterprise-content">
        {error && <ErrorState title="Workspace action needs attention" message={error} />}
        {success && <p role="status" className="rounded border border-emerald-800 bg-emerald-950/40 p-3 text-sm text-emerald-200">{success}</p>}

        {organizations.length > 0 && <div className="surface flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex min-w-0 flex-1 items-center gap-4">
          <Building2 className="hidden h-8 w-8 shrink-0 text-emerald-400 sm:block" />
          <div className="min-w-0 flex-1">
            <label htmlFor="active-organization" className="mb-1 block text-xs text-slate-400">Active organization</label>
            <select
              id="active-organization"
              aria-label="Active organization"
              value={activeOrganizationId}
              onChange={(event) => void changeOrganization(event.target.value)}
              className="w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              disabled={organizations.length === 0}
            >
              {organizations.map((organization) => (
                <option key={organization.id} value={organization.id}>{organization.name}</option>
              ))}
              {organizations.length === 0 && <option value="">No organizations yet</option>}
            </select>
            {currentRole && (
              <p className="mt-1 text-xs text-slate-400">Your role: {ROLE_LABELS[currentRole]}</p>
            )}
          </div>
          </div>
          <button
            type="button"
            onClick={() => setShowCreateOrganization((current) => !current)}
            className="rounded border border-slate-600 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700"
          >
            {showCreateOrganization ? 'Close organization form' : 'Create organization'}
          </button>
        </div>}
        {organizations.length === 0 && showCreateOrganization && (
          <button type="button" onClick={() => setShowCreateOrganization(false)} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300">Close organization form</button>
        )}

        {showCreateOrganization && (
          <form onSubmit={createOrganization} className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-3">
            <label className="text-xs text-slate-400">
              Organization name
              <input
                required
                value={organizationName}
                onChange={(event) => setOrganizationName(event.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="text-xs text-slate-400">
              URL slug
              <input
                required
                value={organizationSlug}
                onChange={(event) => setOrganizationSlug(event.target.value)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </label>
            <button disabled={saving} className="self-end rounded bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
              {saving ? 'Creating…' : 'Create organization'}
            </button>
          </form>
        )}

        {organizations.length === 0 && !showCreateOrganization && (
          <div className="space-y-4">
            <EmptyState title="Build your governance workspace" description="Create an organization to manage tenant-scoped policies, members, approval requests, incidents, and audit history. Already invited? Accept your one-time token below."
              icon={<Building2 className="h-7 w-7" />} action={{ label: 'Create organization', onClick: () => setShowCreateOrganization(true) }} />
            {invitationAcceptanceForm}
          </div>
        )}

        {organizations.length > 0 && (
          <>
            <div className="flex flex-wrap gap-2" role="tablist" aria-label="Enterprise workspace sections">
              {TABS.map((label) => (
                <button
                  key={label}
                  type="button"
                  role="tab"
                  aria-selected={tab === label}
                  onClick={() => setSearchParams({ tab: label })}
                  className={`rounded px-4 py-2 text-sm ${tab === label ? 'bg-emerald-600 text-white' : 'border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 text-slate-300'}`}
                >
                  {label}
                </button>
              ))}
            </div>

            {tab === 'Dashboard' && (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <MetricCard title="Active members" value={memberships.filter((item) => item.is_active).length} icon={<Users className="h-5 w-5" />} description="Active memberships in this organization." />
                  <MetricCard title="Active policies" value={policies.filter((item) => item.active).length} icon={<ShieldCheck className="h-5 w-5" />} description="Configured organization policies." />
                  <MetricCard title="Pending reviews" value={analytics ? analytics.awaiting_approval : 'Not reported'} icon={<ShieldCheck className="h-5 w-5" />} description="Server-reported approval holds." />
                  <MetricCard title="Audit chain" value={auditVerified === null ? 'Not verified' : auditVerified ? 'Verified' : 'Integrity failure'} icon={<ScrollText className="h-5 w-5" />} description="Local chain verification, not independent external anchoring." />
                </div>
                <section className="space-y-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4" aria-label="Analytics filters">
                  <h2 className="text-sm font-semibold text-slate-100">Organization analytics filters</h2>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <label className="text-xs text-slate-400">From
                      <input aria-label="Analytics from date" type="date" value={analyticsStartDate} onChange={(event) => setAnalyticsStartDate(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">Through
                      <input aria-label="Analytics through date" type="date" value={analyticsEndDate} onChange={(event) => setAnalyticsEndDate(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">Risk level
                      <select aria-label="Analytics risk level" value={analyticsRiskLevel} onChange={(event) => setAnalyticsRiskLevel(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        <option value="">All risk levels</option>
                        {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((value) => <option key={value}>{value}</option>)}
                      </select>
                    </label>
                    <label className="text-xs text-slate-400">Verification
                      <select aria-label="Analytics verification status" value={analyticsVerification} onChange={(event) => setAnalyticsVerification(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        <option value="">All verification states</option>
                        {['PASSED', 'REVIEW_REQUIRED', 'FAILED', 'PENDING'].map((value) => <option key={value}>{value}</option>)}
                      </select>
                    </label>
                    <label className="text-xs text-slate-400">Processing
                      <select aria-label="Analytics processing status" value={analyticsProcessing} onChange={(event) => setAnalyticsProcessing(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        <option value="">All processing states</option>
                        {['QUEUED', 'PROCESSING', 'COMPLETED', 'REVIEW_REQUIRED', 'FAILED', 'CANCELLED'].map((value) => <option key={value}>{value}</option>)}
                      </select>
                    </label>
                    <label className="text-xs text-slate-400">Entity category
                      <select aria-label="Analytics entity category" value={analyticsCategory} onChange={(event) => setAnalyticsCategory(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        <option value="">All categories</option>
                        {['personal', 'financial', 'health', 'credential', 'enterprise', 'quasi_identifier'].map((value) => <option key={value}>{value}</option>)}
                      </select>
                    </label>
                    <div className="flex items-end gap-2 sm:col-span-2">
                      <button type="button" disabled={filterLoading} onClick={() => void applyAnalyticsFilters()} className="rounded bg-emerald-600 px-4 py-2 text-sm text-white disabled:opacity-50">
                        {filterLoading ? 'Filtering…' : 'Apply filters'}
                      </button>
                      <button type="button" disabled={saving} onClick={() => void exportAnalytics()} className="rounded bg-slate-700 px-4 py-2 text-sm text-white disabled:opacity-50">
                        Export aggregate CSV
                      </button>
                    </div>
                  </div>
                  <p className="text-xs text-slate-500">{analytics?.privacy_note}</p>
                </section>
                {analytics ? (
                  <>
                    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                      {([
                        ['Documents', analytics.total_documents],
                        ['Analyzed documents', analytics.processed_documents],
                        ['Verified releases', analytics.successful_protections],
                        ['Awaiting approval', analytics.awaiting_approval],
                        ['Failed jobs', analytics.failed_jobs],
                        ['Sensitive entities', analytics.sensitive_entities],
                        ['High / critical risk', (analytics.risk_distribution.HIGH || 0) + (analytics.risk_distribution.CRITICAL || 0)],
                        ['Policy violations', analytics.policy_violations],
                        ['Verification failures', analytics.verification_failures],
                        ['Active incidents', analytics.active_incidents],
                        ['Selected analyses', analytics.selected_analyses],
                      ] as Array<[string, number]>).map(([label, value]) => (
                        <MetricCard key={label} title={label} value={value} />
                      ))}
                    </div>
                    <div className="grid gap-4 xl:grid-cols-2">
                      <section className="min-h-64 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                        <h2 className="mb-2 text-sm font-semibold text-slate-300">Average document risk by day</h2>
                        {analytics.risk_trends.length ? (
                          <div className="h-56">
                            <ResponsiveContainer width="100%" height="100%">
                              <LineChart data={analytics.risk_trends}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                                <XAxis dataKey="date" stroke="#94a3b8" />
                                <YAxis stroke="#94a3b8" domain={[0, 100]} />
                                <Tooltip contentStyle={{ backgroundColor: '#17243a', border: '1px solid #2b3a50', borderRadius: 10 }} labelStyle={{ color: '#f8fafc' }} />
                                <Line type="monotone" dataKey="average_risk" stroke="#3b82f6" strokeWidth={2} />
                              </LineChart>
                            </ResponsiveContainer>
                          </div>
                        ) : <p className="text-sm text-slate-400">No risk analysis data matches these filters.</p>}
                      </section>
                      <section className="min-h-64 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                        <h2 className="mb-2 text-sm font-semibold text-slate-300">Sensitive entity distribution</h2>
                        {Object.keys(analytics.entity_distribution).length ? (
                          <div className="h-56">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={Object.entries(analytics.entity_distribution).map(([entity, count]) => ({ entity, count }))}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                                <XAxis dataKey="entity" stroke="#94a3b8" />
                                <YAxis allowDecimals={false} stroke="#94a3b8" />
                                <Tooltip contentStyle={{ backgroundColor: '#17243a', border: '1px solid #2b3a50', borderRadius: 10 }} labelStyle={{ color: '#f8fafc' }} cursor={{ fill: '#1d2c43' }} />
                                <Bar dataKey="count" fill="#34d399" />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        ) : <p className="text-sm text-slate-400">No entity findings match these filters.</p>}
                      </section>
                    </div>
                    <section className="rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                      <h2 className="text-sm font-semibold text-slate-100">Privacy Copilot · deterministic mode</h2>
                      <p className="mt-1 text-xs text-slate-400">Answers are derived from tenant-scoped aggregates only. No raw document or finding value is provided to an AI provider.</p>
                      <form onSubmit={(event) => void askEnterpriseCopilot(event)} className="mt-3 flex flex-col gap-2 sm:flex-row">
                        <input aria-label="Ask enterprise privacy copilot" value={copilotQuestion} onChange={(event) => setCopilotQuestion(event.target.value)} maxLength={500} placeholder="Summarize this organization's recorded privacy risks." className="min-w-0 flex-1 rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                        <button type="submit" disabled={!copilotQuestion.trim() || copilotLoading} className="rounded bg-emerald-700 px-4 py-2 text-sm text-white disabled:opacity-50">
                          {copilotLoading ? 'Summarizing…' : 'Ask'}
                        </button>
                      </form>
                      {copilotAnswer && <p role="status" className="mt-3 rounded bg-slate-900 p-3 text-sm text-slate-300">{copilotAnswer.response} <span className="text-xs text-slate-500">({copilotAnswer.mode}; provider: {copilotAnswer.provider})</span></p>}
                    </section>
                  </>
                ) : <p className="text-sm text-slate-400">Organization analytics are unavailable.</p>}
              </>
            )}

            {tab === 'Reviews' && (
              <section className="space-y-4" aria-label="Human approval queue">
                <div className="rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                  <h2 className="font-semibold text-slate-100">Protected document release reviews</h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Only verified outputs held for review-only policy conditions are listed. Failed verification and hard policy violations cannot be approved.
                  </p>
                </div>
                {!canReviewDocuments && (
                  <p className="rounded border border-amber-900 bg-amber-950/30 p-4 text-sm text-amber-200">
                    Only active Organization Admins and Privacy Officers can inspect or decide release requests.
                  </p>
                )}
                {canReviewDocuments && reviewError && (
                  <p role="alert" className="rounded border border-rose-900 bg-rose-950/40 p-3 text-sm text-rose-200">{reviewError}</p>
                )}
                {canReviewDocuments && lastReviewDecision && (
                  <p role="status" className="rounded border border-emerald-800 bg-emerald-950/40 p-3 text-sm text-emerald-200">
                    Last decision: {lastReviewDecision.status} by reviewer {lastReviewDecision.reviewer_id} at {lastReviewDecision.decided_at ? new Date(lastReviewDecision.decided_at).toLocaleString() : 'unknown time'}.
                  </p>
                )}
                {canReviewDocuments && reviewLoading && <LoadingSpinner text="Loading approval requests..." />}
                {canReviewDocuments && !reviewLoading && reviewRequests.length === 0 && (
                  <EmptyState title="Review queue is clear" description="No eligible document releases are awaiting review for this organization." icon={<ShieldCheck className="h-6 w-6" />} />
                )}
                {canReviewDocuments && reviewRequests.map((review) => {
                  const requesterCannotApprove = (
                    review.separation_of_duties_required
                    && String(review.requester_id) === String(currentUserId)
                  );
                  return (
                    <article key={review.id} className="space-y-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <h3 className="font-semibold text-slate-100">Release request · job {review.job_id}</h3>
                          <p className="mt-1 text-xs text-slate-400">Requested {new Date(review.requested_at).toLocaleString()}</p>
                          <p className="mt-1 break-all text-xs text-slate-400">Document {review.document_id} · requester {review.requester_id}</p>
                          <p className="mt-2 text-sm text-slate-300">
                            Risk {review.risk_score}/100 ({review.risk_level}) · verification {review.verification_status}
                          </p>
                        </div>
                        <span className="rounded border border-amber-800 px-2 py-1 text-xs text-amber-200">
                          {review.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400">
                        Entity counts: {Object.entries(review.entity_summary).map(([type, count]) => `${type}: ${count}`).join(' · ') || 'None'}
                      </p>
                      <p className="text-xs text-amber-200">
                        Review holds: {review.policy_hold_codes.join(', ')}
                        {review.policy_version ? ` · policy version ${review.policy_version}` : ''}
                      </p>
                      {review.separation_of_duties_required && (
                        <p className="text-xs text-slate-400">A requester cannot approve this request.</p>
                      )}
                      <label className="block text-xs text-slate-400">
                        Decision reason (required for rejection)
                        <textarea
                          value={reviewReasons[review.id] || ''}
                          onChange={(event) => setReviewReasons((current) => ({
                            ...current,
                            [review.id]: event.target.value,
                          }))}
                          maxLength={500}
                          rows={2}
                          className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                        />
                      </label>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={saving || requesterCannotApprove || review.verification_status !== 'PASSED'}
                          onClick={() => void decideReview(review, 'APPROVED')}
                          className="rounded bg-emerald-700 px-4 py-2 text-sm text-white disabled:opacity-50"
                        >
                          Approve release
                        </button>
                        <button
                          type="button"
                          disabled={saving || !(reviewReasons[review.id] || '').trim()}
                          onClick={() => void decideReview(review, 'REJECTED')}
                          className="rounded border border-rose-800 px-4 py-2 text-sm text-rose-200 disabled:opacity-50"
                        >
                          Reject release
                        </button>
                      </div>
                    </article>
                  );
                })}
              </section>
            )}

            {tab === 'Policies' && (
              <div className="space-y-4">
                {canEditPolicies ? (
                  <form onSubmit={createPolicy} className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-3">
                    <h2 className="text-base font-semibold text-slate-100 md:col-span-3">Create an organization privacy policy</h2>
                    <label className="text-xs text-slate-400">
                      Policy name
                      <input required value={policyName} onChange={(event) => setPolicyName(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">
                      High-risk threshold (0–100)
                      <input required type="number" min="0" max="100" value={riskThreshold} onChange={(event) => setRiskThreshold(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">
                      Maximum residual risk (0–100)
                      <input required type="number" min="0" max="100" value={maxResidualRisk} onChange={(event) => setMaxResidualRisk(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400 md:col-span-2">
                      Description
                      <textarea value={policyDescription} onChange={(event) => setPolicyDescription(event.target.value)} rows={2} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">
                      Default protection action
                      <select value={defaultProtectionAction} onChange={(event) => setDefaultProtectionAction(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        {['pseudonymize', 'full_redaction', 'partial_mask', 'generalize', 'tokenize'].map((action) => <option key={action}>{action}</option>)}
                      </select>
                    </label>
                    <label className="text-xs text-slate-400 md:col-span-2">
                      Blocked entity types (comma-separated)
                      <input value={blockedEntityTypes} onChange={(event) => setBlockedEntityTypes(event.target.value)} placeholder="CREDENTIAL, GOVERNMENT_ID" className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="flex items-start gap-2 text-xs text-slate-300 md:col-span-2">
                      <input
                        type="checkbox"
                        checked={requireHumanReview}
                        onChange={(event) => setRequireHumanReview(event.target.checked)}
                        className="mt-0.5"
                      />
                      Require an authorized human reviewer before releasing protected output
                    </label>
                    <label className="flex items-start gap-2 text-xs text-slate-300 md:col-span-2">
                      <input
                        type="checkbox"
                        checked={requireSeparationOfDuties}
                        onChange={(event) => setRequireSeparationOfDuties(event.target.checked)}
                        className="mt-0.5"
                      />
                      Require a different reviewer from the document requester
                    </label>
                    <button disabled={saving} className="rounded bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 md:col-span-3">
                      {saving ? 'Saving…' : 'Create policy'}
                    </button>
                    <p className="text-xs text-slate-400 md:col-span-3">Policies require local-only processing and block failed verification. Human approval cannot override failed verification or hard policy violations. Mandatory high-sensitivity entities remain fully redacted even if a weaker default action is selected.</p>
                  </form>
                ) : (
                  <p className="rounded border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 text-sm text-slate-300">
                    Your role can view policies but cannot create or evaluate them. Policy editing is limited to admins, privacy officers, and security analysts.
                  </p>
                )}
                {canEditPolicies && (
                  <section className="grid gap-3 rounded-lg border border-emerald-900 bg-emerald-950/30 p-4 md:grid-cols-4">
                    <h2 className="font-semibold text-emerald-100 md:col-span-4">Policy simulation inputs · synthetic only</h2>
                    <label className="text-xs text-slate-400">Risk score
                      <input aria-label="Simulation risk score" type="number" min="0" max="100" value={simulationRisk} onChange={(event) => setSimulationRisk(event.target.value)} className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">Privacy mode
                      <select aria-label="Simulation privacy mode" value={simulationMode} onChange={(event) => setSimulationMode(event.target.value)} className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100">
                        <option>LOCAL_ONLY</option>
                        <option>SANITIZED_CLOUD</option>
                      </select>
                    </label>
                    <label className="text-xs text-slate-400">Verification status
                      <select aria-label="Simulation verification status" value={simulationVerification} onChange={(event) => setSimulationVerification(event.target.value)} className="mt-1 w-full rounded border border-slate-700 bg-slate-900 px-3 py-2 text-slate-100">
                        {['PENDING', 'PASSED', 'REVIEW_REQUIRED', 'FAILED'].map((value) => <option key={value}>{value}</option>)}
                      </select>
                    </label>
                    <p className="self-end text-xs text-amber-300">Simulation results are not document findings and are not saved as evaluations.</p>
                  </section>
                )}
                {policies.length === 0 && <EmptyState title="No policies configured for this organization." description={canEditPolicies ? 'Define risk thresholds and review requirements using the policy form above.' : 'An authorized policy editor can configure protection and review requirements.'} icon={<ShieldCheck className="h-6 w-6" />} />}
                {policies.map((policy) => {
                  const evaluation = policyEvaluations[policy.id];
                  return (
                    <article key={policy.id} className="rounded border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 text-sm text-slate-200">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <h3 className="font-semibold">{policy.name}</h3>
                          <p className="mt-1 text-slate-400">{policy.description || 'No description'}</p>
                          <div className="mt-3 flex flex-wrap items-center gap-3"><StatusBadge status={policy.active ? 'success' : 'info'} label={policy.active ? 'Active' : 'Inactive'} /><span className="text-xs text-slate-400">Version {policy.version}</span></div>
                          <p className="mt-3 text-xs text-slate-400">High-risk threshold: {String(policy.rules.high_risk_threshold ?? 'Not configured')} · maximum residual risk: {String(policy.rules.max_residual_risk_score ?? 'Not configured')}</p>
                        </div>
                        {canEditPolicies && (
                          <button type="button" disabled={saving || !policy.active} onClick={() => void evaluatePolicy(policy)} className="rounded bg-slate-700 px-3 py-2 text-xs text-white disabled:opacity-50">
                            Simulate policy
                          </button>
                        )}
                      </div>
                      {evaluation && (
                        <div className="mt-3 rounded bg-slate-900 p-3 text-xs">
                          <p>Simulation result: <strong>{evaluation.result}</strong></p>
                          <p>Inputs: risk {simulationRisk} · {simulationMode} · verification {simulationVerification}</p>
                          {evaluation.violations.length > 0 && <p className="mt-1 text-amber-300">Violations: {evaluation.violations.join(', ')}</p>}
                          {evaluation.explanations?.map((explanation) => <p key={explanation} className="mt-1 text-slate-400">{explanation}</p>)}
                          {evaluation.conflicts?.map((conflict) => <p key={conflict.code} className="mt-1 text-rose-300">{conflict.code}: {conflict.explanation}</p>)}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}

            {tab === 'Incidents' && (
              <div className="space-y-4">
                {canEditPolicies ? <form onSubmit={createIncident} className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-3">
                  <h2 className="font-semibold text-slate-100 md:col-span-3">Record an incident</h2>
                  <label className="text-xs text-slate-400">
                    Title
                    <input required value={incidentTitle} onChange={(event) => setIncidentTitle(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                  </label>
                  <label className="text-xs text-slate-400">
                    Severity
                    <select value={incidentSeverity} onChange={(event) => setIncidentSeverity(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                      {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((severity) => <option key={severity}>{severity}</option>)}
                    </select>
                  </label>
                  <label className="text-xs text-slate-400 md:col-span-3">
                    Description
                    <textarea required value={incidentDescription} onChange={(event) => setIncidentDescription(event.target.value)} rows={2} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                  </label>
                  <button disabled={saving || !canEditPolicies} className="rounded bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 md:col-span-3">
                    {saving ? 'Saving…' : 'Create incident'}
                  </button>
                  {!canEditPolicies && <p className="text-xs text-slate-400 md:col-span-3">Your role is read-only for incident creation and investigation changes.</p>}
                </form> : <p className="surface p-4 text-sm text-slate-400">Your role is read-only for incident creation and investigation changes.</p>}
                {incidents.length === 0 && <EmptyState title="No incidents recorded for this organization." description="Recorded incidents will appear here with their severity and status." />}
                {incidents.map((incident) => (
                  <article key={incident.id} className="rounded border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 text-sm text-slate-200">
                    <h3 className="font-semibold">{incident.title}</h3>
                    <div className="mt-3 flex flex-wrap gap-2"><StatusBadge status={['HIGH', 'CRITICAL'].includes(incident.severity) ? 'error' : 'info'} label={incident.severity} /><StatusBadge status="info" label={incident.status} /></div>
                    <p className="mt-2 text-xs text-slate-400">{incident.description}</p>
                  </article>
                ))}
              </div>
            )}

            {tab === 'Audit Logs' && (
              <section className="space-y-4">
                <div className="rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                  <p className="text-sm text-slate-300">
                    Audit chain: <strong className={auditVerified ? 'text-emerald-300' : 'text-rose-300'}>
                      {auditVerified === null ? 'Not verified' : auditVerified ? 'Verified' : 'Integrity failure detected'}
                    </strong>
                  </p>
                  {auditTamperedIds.length > 0 && <p className="mt-1 text-xs text-rose-300">Affected record IDs: {auditTamperedIds.join(', ')}</p>}
                </div>
                <div className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-4">
                  <label className="text-xs text-slate-400">
                    Event type
                    <input value={auditEventType} onChange={(event) => setAuditEventType(event.target.value)} placeholder="e.g. POLICY_CREATED" className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                  </label>
                  <label className="text-xs text-slate-400">
                    From
                    <input type="date" value={auditStartDate} onChange={(event) => setAuditStartDate(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                  </label>
                  <label className="text-xs text-slate-400">
                    Through
                    <input type="date" value={auditEndDate} onChange={(event) => setAuditEndDate(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                  </label>
                  <div className="flex items-end gap-2">
                    <button type="button" disabled={filterLoading} onClick={() => void applyAuditFilters()} className="rounded bg-emerald-600 px-3 py-2 text-xs text-white disabled:opacity-50">
                      {filterLoading ? 'Filtering…' : 'Apply'}
                    </button>
                    <button type="button" disabled={saving} onClick={() => void exportAudit()} className="rounded bg-slate-700 px-3 py-2 text-xs text-white disabled:opacity-50">
                      Export CSV
                    </button>
                  </div>
                </div>
                <p className="text-xs text-slate-500">Showing at most 200 matching records. CSV contains audit metadata and resource references, not document contents.</p>
                <DataTable label="Organization audit history" rows={audit} rowKey={(record) => record.id} emptyTitle="No audit records match these filters." emptyDescription="Adjust the event type or date range to inspect recorded organization activity."
                  columns={[
                    { key: 'event', title: 'Event', render: (record) => <span className="font-medium text-slate-100">{record.event_type}</span> },
                    { key: 'result', title: 'Result', render: (record) => <StatusBadge status={['SUCCESS', 'PASSED'].includes(record.result) ? 'success' : 'info'} label={record.result} /> },
                    { key: 'reference', title: 'Resource reference', render: (record) => <span className="break-all text-xs">{record.resource_reference || 'Not reported'}</span> },
                    { key: 'time', title: 'Recorded at', render: (record) => <span className="whitespace-nowrap text-xs">{new Date(record.timestamp).toLocaleString()}</span> },
                  ]} />
              </section>
            )}

            {tab === 'Compliance' && (
              <div className="space-y-3">
                <p className="text-sm text-amber-300">Technical evidence only. This is not legal certification.</p>
                {compliance.frameworks.map((framework, index) => (
                  <div key={String(framework.id ?? `${framework.code}-${index}`)} className="rounded border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 text-sm text-slate-200">
                    {String(framework.name)} ({String(framework.code)} {String(framework.version)})
                  </div>
                ))}
                {compliance.evidence.length === 0 && <EmptyState title="No technical evidence recorded." description="Evidence returned by the organization compliance API will appear here. This is not certification." />}
                {compliance.evidence.map((evidence, index) => (
                  <div key={String(evidence.id ?? `evidence-${index}`)} className="rounded border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 text-xs text-slate-300">
                    {String(evidence.evidence_type)} · {String(evidence.result)}
                  </div>
                ))}
              </div>
            )}

            {tab === 'Members' && (
              <div className="space-y-4">
                {invitationAcceptanceForm}

                {canManageOrganization && (
                  <form onSubmit={createInvitation} className="grid gap-3 rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4 md:grid-cols-3">
                    <h2 className="font-semibold text-slate-100 md:col-span-3">Invite a member</h2>
                    <label className="text-xs text-slate-400">
                      Invitee email
                      <input type="email" required value={invitedEmail} onChange={(event) => setInvitedEmail(event.target.value)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
                    </label>
                    <label className="text-xs text-slate-400">
                      Role
                      <select value={invitedRole} onChange={(event) => setInvitedRole(event.target.value as OrganizationRole)} className="mt-1 w-full rounded border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
                        {ROLES.map((role) => <option key={role} value={role}>{ROLE_LABELS[role]}</option>)}
                      </select>
                    </label>
                    <button disabled={saving} className="self-end rounded bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
                      {saving ? 'Creating…' : 'Create invitation'}
                    </button>
                    {createdInvitationToken && (
                      <div className="rounded border border-amber-800 bg-amber-950/40 p-3 text-xs text-amber-100 md:col-span-3">
                        Copy this token now and deliver it securely to the invitee. It is not shown again: <code className="break-all">{createdInvitationToken}</code>
                      </div>
                    )}
                  </form>
                )}
                {!canManageOrganization && <p className="text-sm text-slate-400">Only organization admins can create or revoke invitations and change member roles.</p>}

                <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><p className="text-xs font-medium text-slate-500">Total Members</p><p className="mt-1 text-2xl font-semibold text-slate-900">{memberships.length}</p></div>
                  <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm"><p className="text-xs font-medium text-emerald-700">Active Members</p><p className="mt-1 text-2xl font-semibold text-emerald-700">{memberships.filter((m) => m.is_active).length}</p></div>
                  <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><p className="text-xs font-medium text-slate-500">Administrators</p><p className="mt-1 text-2xl font-semibold text-slate-900">{memberships.filter((m) => m.is_active && m.role === 'ORGANIZATION_ADMIN').length}</p></div>
                  <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm"><p className="text-xs font-medium text-amber-700">Pending Invitations</p><p className="mt-1 text-2xl font-semibold text-amber-700">{invitations.filter((i) => i.status === 'PENDING').length}</p></div>
                </section>

                <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h2 className="mb-3 font-semibold text-slate-900">Member Directory</h2>
                  <DataTable label="Organization members" rows={memberships} rowKey={(membership) => membership.id} emptyTitle="No active members were returned."
                    columns={[
                      {
                        key: 'user',
                        title: 'Member',
                        render: (membership) => {
                          const display = membership.user_name || (String(membership.user) === String(currentUserId) ? 'You' : `User ${membership.user}`);
                          const initials = display.slice(0, 2).toUpperCase();
                          return (
                            <div className="flex items-center gap-2.5">
                              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-[11px] font-semibold text-emerald-700">{initials}</span>
                              <span className="font-medium text-slate-900">{display}{String(membership.user) === String(currentUserId) ? ' (You)' : ''}</span>
                            </div>
                          );
                        },
                      },
                      { key: 'email', title: 'Email', render: (membership) => <span className="text-slate-600">{membership.user_email || '—'}</span> },
                      { key: 'role', title: 'Organization Role', render: (membership) => canManageOrganization && membership.is_active ? <select aria-label={`Role for user ${membership.user}`} disabled={saving || String(membership.user) === String(currentUserId)} value={membership.role} onChange={(event) => void changeMembershipRole(membership, event.target.value as OrganizationRole)} className="rounded-lg border border-slate-200 px-2 py-1 text-xs">{ROLES.map((role) => <option key={role} value={role}>{ROLE_LABELS[role]}</option>)}</select> : ROLE_LABELS[membership.role] },
                      { key: 'department', title: 'Department', render: (membership) => <span className="text-slate-600">{membership.department ? membership.department.toUpperCase() : '—'}</span> },
                      { key: 'joined', title: 'Joined Date', render: (membership) => <span className="text-slate-500">{membership.created_at ? new Date(membership.created_at).toLocaleDateString() : '—'}</span> },
                      { key: 'state', title: 'Status', render: (membership) => <StatusBadge status={membership.is_active ? 'success' : 'info'} label={membership.is_active ? 'Active' : 'Inactive'} /> },
                      ...(canManageOrganization ? [{ key: 'actions', title: 'Actions', render: (membership: Membership) => membership.is_active && String(membership.user) !== String(currentUserId) ? <button type="button" disabled={saving} onClick={() => setMembershipToRemove(membership)} className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100">Remove</button> : <span className="text-xs text-slate-400">No available actions</span> }] : []),
                    ]} />
                </section>

                <section className="rounded-lg border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800 p-4">
                  <h2 className="mb-3 font-semibold text-slate-100">Invitations</h2>
                  <DataTable label="Organization invitations" rows={invitations} rowKey={(invitation) => invitation.id} emptyTitle="No invitations found." emptyDescription="Organization admins can invite members with a role-specific, one-time token."
                    columns={[
                      { key: 'email', title: 'Invited email', render: (invitation) => <span className="break-all">{invitation.invited_email}</span> },
                      { key: 'role', title: 'Role', render: (invitation) => ROLE_LABELS[invitation.role] },
                      { key: 'state', title: 'Status', render: (invitation) => <StatusBadge status={invitation.status === 'ACCEPTED' ? 'success' : 'info'} label={invitation.status} /> },
                      ...(canManageOrganization ? [{ key: 'actions', title: 'Actions', render: (invitation: OrganizationInvitation) => invitation.status === 'PENDING' ? <button type="button" disabled={saving} onClick={() => void revokeInvitation(invitation)} className="rounded border border-rose-500/30 px-3 py-2 text-xs text-rose-300">Revoke</button> : null }] : []),
                    ]} />
                </section>
              </div>
            )}
          </>
        )}
      </div>
      <ConfirmDialog open={!!membershipToRemove} onOpenChange={(open) => { if (!open) setMembershipToRemove(null); }} title="Remove organization member?" description="This revokes the selected user's membership in this organization. It does not delete their account." confirmLabel="Remove member" pending={saving} onConfirm={() => { if (membershipToRemove) void removeMembership(membershipToRemove); }} />
    </PageContainer>
  );
}
