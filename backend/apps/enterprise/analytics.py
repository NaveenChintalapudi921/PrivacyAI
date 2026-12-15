from collections import Counter, defaultdict
from django.utils.dateparse import parse_date

from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
from .models import DocumentReview, PolicyEvaluation, PrivacyIncident


_CATEGORY_BY_TYPE = {
    'CREDIT_CARD': 'financial',
    'BANK_ACCOUNT': 'financial',
    'TAX_IDENTIFIER': 'financial',
    'PATIENT_ID': 'health',
    'MEDICAL_RECORD_ID': 'health',
    'CREDENTIAL': 'credential',
    'EMPLOYEE_ID': 'enterprise',
    'PROJECT': 'enterprise',
    'DEPARTMENT': 'quasi_identifier',
    'ROLE': 'quasi_identifier',
}


def _date_filter(value: str | None, field: str):
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValueError(f'{field.upper()}_INVALID')
    return parsed


def build_organization_analytics(organization, params) -> dict:
    start_date = _date_filter(params.get('start'), 'start')
    end_date = _date_filter(params.get('end'), 'end')
    if start_date and end_date and start_date > end_date:
        raise ValueError('DATE_RANGE_INVALID')

    risk_level = str(params.get('risk_level', '')).upper()
    verification_status = str(params.get('verification_status', '')).upper()
    processing_status = str(params.get('processing_status', '')).upper()
    entity_category = str(params.get('entity_category', '')).lower()
    risk_levels = {'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'}
    statuses = {choice[0] for choice in AIProcessingJob.Status.choices}
    verification_values = {'PASSED', 'REVIEW_REQUIRED', 'FAILED', 'PENDING'}
    categories = {'personal', 'financial', 'health', 'credential', 'enterprise', 'quasi_identifier'}
    if risk_level and risk_level not in risk_levels:
        raise ValueError('RISK_LEVEL_INVALID')
    if verification_status and verification_status not in verification_values:
        raise ValueError('VERIFICATION_STATUS_INVALID')
    if processing_status and processing_status not in statuses:
        raise ValueError('PROCESSING_STATUS_INVALID')
    if entity_category and entity_category not in categories:
        raise ValueError('ENTITY_CATEGORY_INVALID')

    analyses = PrivacyAnalysis.objects.filter(document__organization=organization).select_related(
        'document',
        'document__job',
    )
    if start_date:
        analyses = analyses.filter(created_at__date__gte=start_date)
    if end_date:
        analyses = analyses.filter(created_at__date__lte=end_date)
    if verification_status:
        analyses = analyses.filter(verification_status=verification_status)
    if processing_status:
        analyses = analyses.filter(document__job__status=processing_status)

    risk_counts = Counter()
    entity_counts = Counter()
    category_counts = Counter()
    verification_counts = Counter()
    daily_risks = defaultdict(list)
    processed_count = 0
    entity_total = 0
    selected_count = 0
    document_policy_violations = 0

    for analysis in analyses.iterator(chunk_size=500):
        report = analysis.report_data if isinstance(analysis.report_data, dict) else {}
        band = str(report.get('risk_band') or analysis.risk_level).upper()
        if band == 'MODERATE':
            band = 'MEDIUM'
        if risk_level and band != risk_level:
            continue
        report_findings = report.get('findings', [])
        if entity_category and not any(
            item.get('sensitivity_category', _CATEGORY_BY_TYPE.get(item.get('entity_type'), 'personal')) == entity_category
            for item in report_findings if isinstance(item, dict)
        ):
            continue
        policy_evaluation = report.get('policy_evaluation')
        if (
            isinstance(policy_evaluation, dict)
            and policy_evaluation.get('result') == 'VIOLATION'
        ):
            document_policy_violations += 1
        selected_count += 1
        processed_count += 1
        risk_counts[band] += 1
        verification_counts[str(analysis.verification_status).upper()] += 1
        daily_risks[analysis.created_at.date().isoformat()].append(int(analysis.risk_score))
        if report_findings:
            for item in report_findings:
                if not isinstance(item, dict):
                    continue
                entity_type = str(item.get('entity_type', 'UNKNOWN')).upper()
                category = str(item.get('sensitivity_category') or _CATEGORY_BY_TYPE.get(entity_type, 'personal'))
                if entity_category and category != entity_category:
                    continue
                entity_counts[entity_type] += 1
                category_counts[category] += 1
                entity_total += 1
        else:
            summary = report.get('entity_summary', {})
            if isinstance(summary, dict):
                for entity_type, count in summary.items():
                    normalized_count = max(0, int(count))
                    category = _CATEGORY_BY_TYPE.get(str(entity_type).upper(), 'personal')
                    if entity_category and category != entity_category:
                        continue
                    entity_counts[str(entity_type).upper()] += normalized_count
                    category_counts[category] += normalized_count
                    entity_total += normalized_count

    documents = ProtectedDocument.objects.filter(organization=organization)
    jobs = AIProcessingJob.objects.filter(organization=organization)
    if start_date:
        documents = documents.filter(created_at__date__gte=start_date)
        jobs = jobs.filter(created_at__date__gte=start_date)
    if end_date:
        documents = documents.filter(created_at__date__lte=end_date)
        jobs = jobs.filter(created_at__date__lte=end_date)
    if processing_status:
        documents = documents.filter(job__status=processing_status)
        jobs = jobs.filter(status=processing_status)

    policy_evaluations = PolicyEvaluation.objects.filter(organization=organization)
    incidents = PrivacyIncident.objects.filter(organization=organization)
    reviews = DocumentReview.objects.filter(organization=organization)
    if start_date:
        policy_evaluations = policy_evaluations.filter(created_at__date__gte=start_date)
        incidents = incidents.filter(created_at__date__gte=start_date)
        reviews = reviews.filter(requested_at__date__gte=start_date)
    if end_date:
        policy_evaluations = policy_evaluations.filter(created_at__date__lte=end_date)
        incidents = incidents.filter(created_at__date__lte=end_date)
        reviews = reviews.filter(requested_at__date__lte=end_date)

    job_status_counts = {}
    for job_status in AIProcessingJob.Status.values:
        job_status_counts[job_status] = jobs.filter(status=job_status).count()
    violations = policy_evaluations.filter(result='VIOLATION').count() + document_policy_violations
    verification_failures = sum(
        count for status, count in verification_counts.items() if status != 'PASSED'
    )
    return {
        'total_documents': documents.count(),
        'processed_documents': processed_count,
        'successful_protections': documents.filter(
            job__status=AIProcessingJob.Status.COMPLETED,
            analysis__verification_status='PASSED',
        ).count(),
        'failed_jobs': jobs.filter(status=AIProcessingJob.Status.FAILED).count(),
        'awaiting_approval': reviews.filter(status=DocumentReview.Status.PENDING).count(),
        'selected_analyses': selected_count,
        'sensitive_entities': entity_total,
        'risk_distribution': dict(risk_counts),
        'entity_distribution': dict(entity_counts),
        'entity_category_distribution': dict(category_counts),
        'verification_distribution': dict(verification_counts),
        'verification_failures': verification_failures,
        'risk_trends': [
            {
                'date': day,
                'average_risk': round(sum(scores) / len(scores), 1),
                'maximum_risk': max(scores),
                'documents': len(scores),
            }
            for day, scores in sorted(daily_risks.items())
        ],
        'processing_trends': [
            {'status': status, 'count': count}
            for status, count in sorted(job_status_counts.items())
        ],
        'policy_violations': violations,
        'active_incidents': incidents.exclude(status__in=['RESOLVED', 'CLOSED']).count(),
        'incident_severity_distribution': {
            severity: incidents.filter(severity=severity).count()
            for severity in PrivacyIncident.Severity.values
        },
        'filters_applied': {
            'start': start_date.isoformat() if start_date else None,
            'end': end_date.isoformat() if end_date else None,
            'risk_level': risk_level or None,
            'verification_status': verification_status or None,
            'processing_status': processing_status or None,
            'entity_category': entity_category or None,
        },
        'privacy_note': 'Aggregated metadata only; no document text or detected values are returned.',
    }
