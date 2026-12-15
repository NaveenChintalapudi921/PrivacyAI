from datetime import timedelta

from django.utils import timezone
from django.db import transaction
from django.db.models import Count
from apps.ai_engine.models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis
from apps.ai_engine.services.policy import evaluate_policy_rules, validate_policy_rules
from .models import (
    DocumentReview,
    Organization,
    OrganizationMembership,
    TamperEvidentAuditRecord,
)


REVIEWABLE_POLICY_HOLDS = frozenset({
    'HUMAN_REVIEW_REQUIRED',
    'HIGH_RISK_REQUIRES_REVIEW',
    'LOW_CONFIDENCE_FINDING_REQUIRES_REVIEW',
})
DOCUMENT_REVIEWER_ROLES = (
    OrganizationMembership.Role.ORGANIZATION_ADMIN,
    OrganizationMembership.Role.PRIVACY_OFFICER,
)


class DocumentReviewDecisionError(Exception):
    def __init__(self, error_code, http_status):
        self.error_code = error_code
        self.http_status = http_status
        super().__init__(error_code)


def get_organization(request):
    organization_id = request.headers.get('X-Organization-ID')
    memberships = request.user.enterprise_memberships.select_related('organization').filter(is_active=True)
    if organization_id:
        membership = memberships.filter(organization_id=organization_id).first()
    else:
        membership = memberships.order_by('created_at').first()
    return membership.organization if membership else None


def require_role(request, allowed_roles):
    organization = get_organization(request)
    if not organization:
        return None
    membership = request.user.enterprise_memberships.filter(
        organization=organization,
        is_active=True,
    ).first()
    if not membership or membership.role not in allowed_roles:
        return None
    return organization


def append_audit_for_user(user, organization, event_type, resource_reference, result):
    previous = None
    if organization:
        previous = TamperEvidentAuditRecord.objects.filter(
            organization=organization,
        ).order_by('-timestamp', '-id').first()
    timestamp = timezone.now()
    if previous and timestamp <= previous.timestamp:
        timestamp = previous.timestamp + timedelta(microseconds=1)
    record = TamperEvidentAuditRecord(
        organization=organization,
        user=user,
        event_type=event_type,
        resource_reference=resource_reference,
        result=result,
        timestamp=timestamp,
        previous_hash=previous.integrity_hash if previous else '',
    )
    record.integrity_hash = record.compute_hash()
    record.save()
    return record


def append_audit(request, organization, event_type, resource_reference, result):
    return append_audit_for_user(
        request.user,
        organization,
        event_type,
        resource_reference,
        result,
    )


def verify_audit_chain(organization):
    records = TamperEvidentAuditRecord.objects.filter(
        organization=organization,
    ).order_by('timestamp', 'id')
    expected_previous = ''
    tampered = []
    for record in records:
        if record.previous_hash != expected_previous:
            tampered.append(str(record.id))
        if record.integrity_hash != record.compute_hash():
            tampered.append(str(record.id))
        expected_previous = record.integrity_hash
    return {'verified': not tampered, 'tampered_record_ids': sorted(set(tampered))}


def evaluate_policy(policy, snapshot):
    return evaluate_policy_rules(validate_policy_rules(policy.rules or {}), snapshot)


def evaluate_policy_admission(policy, snapshot):
    normalized_rules = validate_policy_rules(policy.rules or {})
    admission_keys = {
        'require_local_only',
        'allowed_privacy_modes',
        'allowed_document_types',
        'allowed_user_roles',
    }
    admission_rules = {
        key: value
        for key, value in normalized_rules.items()
        if key in admission_keys
    }
    return evaluate_policy_rules(admission_rules, snapshot)


def validate_policy_snapshot(snapshot):
    allowed = {
        'risk_score',
        'privacy_mode',
        'verification_status',
        'residual_risk_score',
        'entity_types',
        'sensitivity_categories',
        'document_type',
        'user_role',
        'entity_confidences',
    }
    if not isinstance(snapshot, dict) or set(snapshot) - allowed:
        raise ValueError('POLICY_SNAPSHOT_INVALID')
    normalized = {}
    for key in ('risk_score', 'residual_risk_score'):
        if key in snapshot:
            value = snapshot[key]
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                raise ValueError('POLICY_SNAPSHOT_INVALID')
            normalized[key] = value
    for key, maximum in (
        ('entity_types', 64),
        ('sensitivity_categories', 32),
    ):
        if key in snapshot:
            values = snapshot[key]
            if not isinstance(values, list) or len(values) > 500 or any(
                not isinstance(value, str) or not value or len(value) > maximum for value in values
            ):
                raise ValueError('POLICY_SNAPSHOT_INVALID')
            normalized[key] = [value.upper() if key == 'entity_types' else value.lower() for value in values]
    for key, allowed_values in (
        ('privacy_mode', {'LOCAL_ONLY', 'SANITIZED_CLOUD'}),
        ('verification_status', {'PASSED', 'FAILED', 'REVIEW_REQUIRED', 'PENDING'}),
        ('document_type', {'TXT', 'PDF', 'DOCX', 'CSV'}),
    ):
        if key in snapshot:
            value = str(snapshot[key]).upper()
            if value not in allowed_values:
                raise ValueError('POLICY_SNAPSHOT_INVALID')
            normalized[key] = value
    if 'user_role' in snapshot:
        role = str(snapshot['user_role'])
        if len(role) > 32:
            raise ValueError('POLICY_SNAPSHOT_INVALID')
        normalized['user_role'] = role
    if 'entity_confidences' in snapshot:
        values = snapshot['entity_confidences']
        if not isinstance(values, list) or len(values) > 500 or any(
            not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1
            for value in values
        ):
            raise ValueError('POLICY_SNAPSHOT_INVALID')
        normalized['entity_confidences'] = [float(value) for value in values]
    return normalized


def _reviewable_policy_holds(analysis):
    report = analysis.report_data if isinstance(analysis.report_data, dict) else {}
    if analysis.verification_status != 'PASSED' or report.get('verification_status') != 'PASSED':
        return None
    if report.get('release_status') != 'REVIEW_REQUIRED':
        return None
    verification = report.get('verification')
    if not isinstance(verification, dict):
        return None
    failed_checks = verification.get('failed_checks', [])
    if not isinstance(failed_checks, list) or failed_checks:
        return None
    evaluation = report.get('policy_evaluation')
    if not isinstance(evaluation, dict) or evaluation.get('result') != 'VIOLATION':
        return None
    if evaluation.get('conflicts'):
        return None
    violations = evaluation.get('violations')
    if (
        not isinstance(violations, list)
        or not violations
        or any(not isinstance(code, str) or code not in REVIEWABLE_POLICY_HOLDS for code in violations)
    ):
        return None
    return sorted(set(violations))


def create_document_review_for_job(job_id, *, separation_of_duties_required=False):
    with transaction.atomic():
        initial_job = (
            AIProcessingJob.objects.select_related('organization')
            .filter(id=job_id)
            .first()
        )
        if (
            not initial_job
            or not initial_job.organization_id
            or initial_job.status != AIProcessingJob.Status.REVIEW_REQUIRED
        ):
            return None

        organization = Organization.objects.select_for_update().get(id=initial_job.organization_id)
        job = (
            AIProcessingJob.objects.select_for_update()
            .get(id=job_id, organization=organization)
        )
        document = ProtectedDocument.objects.select_for_update().filter(job=job).first()
        if (
            job.status != AIProcessingJob.Status.REVIEW_REQUIRED
            or not document
            or document.user_id != job.user_id
            or document.organization_id != organization.id
        ):
            return None
        existing = DocumentReview.objects.filter(job=job).first()
        if existing:
            return existing
        analysis = PrivacyAnalysis.objects.filter(document=document).first()
        hold_codes = _reviewable_policy_holds(analysis) if analysis else None
        if hold_codes is None:
            return None

        review = DocumentReview.objects.create(
            organization=organization,
            job=job,
            requested_by=job.user,
            policy_hold_codes=hold_codes,
            policy_version=job.policy_version,
            separation_of_duties_required=bool(separation_of_duties_required),
        )
        report = dict(analysis.report_data)
        report['approval'] = {
            'status': DocumentReview.Status.PENDING,
            'requested_at': review.requested_at.isoformat(),
            'separation_of_duties_required': review.separation_of_duties_required,
        }
        analysis.report_data = report
        analysis.save(update_fields=['report_data'])
        append_audit_for_user(
            job.user,
            organization,
            'DOCUMENT_REVIEW_REQUESTED',
            f'job:{job.id}',
            DocumentReview.Status.PENDING,
        )
        return review


def serialize_document_review(review):
    analysis = review.job.document.analysis
    summary = analysis.findings_summary if isinstance(analysis.findings_summary, dict) else {}
    entity_summary = {
        str(entity_type): count
        for entity_type, count in summary.items()
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0
    }
    return {
        'id': str(review.id),
        'job_id': str(review.job_id),
        'document_id': str(review.job.document.id),
        'requester_id': str(review.requested_by_id),
        'status': review.status,
        'requested_at': review.requested_at.isoformat(),
        'risk_score': analysis.risk_score,
        'risk_level': analysis.risk_level,
        'verification_status': analysis.verification_status,
        'entity_summary': entity_summary,
        'policy_hold_codes': list(review.policy_hold_codes),
        'policy_version': review.policy_version,
        'separation_of_duties_required': review.separation_of_duties_required,
        'reviewer_id': str(review.reviewer_id) if review.reviewer_id else None,
        'reviewer_role': review.reviewer_role or None,
        'decided_at': review.decided_at.isoformat() if review.decided_at else None,
        'decision_reason': review.decision_reason,
    }


def decide_document_review(review_id, organization, reviewer, decision, reason):
    if decision not in (DocumentReview.Status.APPROVED, DocumentReview.Status.REJECTED):
        raise DocumentReviewDecisionError('REVIEW_DECISION_INVALID', 400)
    if not isinstance(reason, str) or len(reason) > 500:
        raise DocumentReviewDecisionError('REVIEW_REASON_INVALID', 400)
    if decision == DocumentReview.Status.REJECTED and not reason.strip():
        raise DocumentReviewDecisionError('REVIEW_REASON_REQUIRED', 400)

    now = timezone.now()
    with transaction.atomic():
        Organization.objects.select_for_update().get(id=organization.id)
        try:
            review = (
                DocumentReview.objects.select_for_update()
                .select_related('job', 'requested_by')
                .get(id=review_id, organization=organization)
            )
        except DocumentReview.DoesNotExist as exc:
            raise DocumentReviewDecisionError('REVIEW_NOT_FOUND', 404) from exc

        if review.status != DocumentReview.Status.PENDING:
            raise DocumentReviewDecisionError('REVIEW_ALREADY_DECIDED', 409)

        membership = OrganizationMembership.objects.select_for_update().filter(
            organization=organization,
            user=reviewer,
            is_active=True,
        ).first()
        if not membership or membership.role not in DOCUMENT_REVIEWER_ROLES:
            raise DocumentReviewDecisionError('PERMISSION_DENIED', 403)
        if (
            decision == DocumentReview.Status.APPROVED
            and review.separation_of_duties_required
            and review.requested_by_id == reviewer.id
        ):
            raise DocumentReviewDecisionError('REQUESTER_CANNOT_APPROVE', 403)
        if review.job.status != AIProcessingJob.Status.REVIEW_REQUIRED:
            raise DocumentReviewDecisionError('REVIEW_JOB_STATE_INVALID', 409)
        document = ProtectedDocument.objects.select_for_update().filter(job=review.job).first()
        if (
            review.job.organization_id != organization.id
            or not document
            or review.job.user_id != document.user_id
            or document.organization_id != organization.id
        ):
            raise DocumentReviewDecisionError('REVIEW_NOT_ELIGIBLE', 409)

        analysis = PrivacyAnalysis.objects.select_for_update().filter(
            document=document,
        ).first()
        current_holds = _reviewable_policy_holds(analysis) if analysis else None
        saved_holds = review.policy_hold_codes
        if not isinstance(saved_holds, list) or any(not isinstance(code, str) for code in saved_holds):
            saved_holds = None
        if (
            current_holds is None
            or saved_holds is None
            or current_holds != sorted(set(saved_holds))
        ):
            raise DocumentReviewDecisionError('REVIEW_NOT_ELIGIBLE', 409)

        updated = DocumentReview.objects.filter(
            id=review.id,
            status=DocumentReview.Status.PENDING,
        ).update(
            status=decision,
            reviewer=reviewer,
            reviewer_role=membership.role,
            decision_reason=reason.strip(),
            decided_at=now,
        )
        if not updated:
            raise DocumentReviewDecisionError('REVIEW_ALREADY_DECIDED', 409)

        if decision == DocumentReview.Status.APPROVED:
            job_updated = AIProcessingJob.objects.filter(
                id=review.job_id,
                status=AIProcessingJob.Status.REVIEW_REQUIRED,
            ).update(
                status=AIProcessingJob.Status.COMPLETED,
                progress_stage='review_approved',
            )
            if not job_updated:
                raise DocumentReviewDecisionError('REVIEW_JOB_STATE_INVALID', 409)

        review.refresh_from_db()
        report = dict(analysis.report_data)
        report['release_status'] = (
            'READY' if decision == DocumentReview.Status.APPROVED else 'REJECTED'
        )
        report['approval'] = {
            'status': decision,
            'requested_at': review.requested_at.isoformat(),
            'reviewer_id': str(reviewer.id),
            'reviewer_role': membership.role,
            'decided_at': now.isoformat(),
            'separation_of_duties_required': review.separation_of_duties_required,
        }
        analysis.report_data = report
        analysis.save(update_fields=['report_data'])
        append_audit_for_user(
            reviewer,
            organization,
            f'DOCUMENT_REVIEW_{decision}',
            f'job:{review.job_id}',
            decision,
        )
        return review
