from io import BytesIO
import os
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from pypdf import PdfReader
from docx import Document as DocxDocument

from .models import (
    AIProcessingJob,
    ProtectedDocument,
    SensitiveFinding,
    PrivacyAnalysis,
    ProcessingAttempt,
    PseudonymizationAudit,
    PseudonymizationMapping,
)
from .tools import build_pseudonymization_mapping
from .privacy_graph import run_privacy_graph
from .pseudonymization import encrypt_mapping, MappingEncryptionUnavailable
from .services.policy import merge_policy_rules
from .storage import (
    PrivateObjectNotFound,
    PrivateStorageError,
    delete_private_file,
    private_storage_root,
    read_private_file,
    save_private_bytes,
    save_private_upload,
)


ALLOWED_EXTENSIONS = {'.txt': 'TXT', '.pdf': 'PDF', '.docx': 'DOCX', '.csv': 'CSV'}


def validate_upload(upload):
    name = (upload.name or '').lower()
    extension = Path(name).suffix
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError('DOCUMENT_UNSUPPORTED')
    max_mb = int(os.getenv('AI_MAX_UPLOAD_MB', '10'))
    if upload.size > max_mb * 1024 * 1024:
        raise ValueError('DOCUMENT_TOO_LARGE')
    allowed_mime_types = {
        '.txt': {'text/plain'},
        '.csv': {'text/csv', 'application/vnd.ms-excel', 'text/plain'},
        '.pdf': {'application/pdf'},
        '.docx': {
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/zip',
            'application/octet-stream',
        },
    }
    if upload.content_type not in allowed_mime_types[extension]:
        raise ValueError('DOCUMENT_INVALID')
    head = upload.read(8)
    upload.seek(0)
    if extension == '.pdf' and not head.startswith(b'%PDF'):
        raise ValueError('DOCUMENT_INVALID')
    if extension == '.docx' and not head.startswith(b'PK'):
        raise ValueError('DOCUMENT_INVALID')
    return ALLOWED_EXTENSIONS[extension]


def extract_text(content: bytes, file_type: str) -> str:
    if file_type == 'PDF':
        reader = PdfReader(BytesIO(content))
        return '\n'.join(page.extract_text() or '' for page in reader.pages)
    if file_type == 'DOCX':
        doc = DocxDocument(BytesIO(content))
        return '\n'.join(paragraph.text for paragraph in doc.paragraphs)
    return content.decode('utf-8', errors='replace')


def job_is_running(job_id):
    return AIProcessingJob.objects.filter(
        id=job_id,
        status=AIProcessingJob.Status.PROCESSING,
    ).exists()


def process_job(job: AIProcessingJob, document: ProtectedDocument):
    now = timezone.now()
    if not AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.PROCESSING,
    ).update(
        started_at=job.started_at or now,
        worker_lock_at=now,
        progress_stage='validate_document',
    ):
        return
    try:
        original_content = read_private_file(document.original_file_reference, document.user)
    except PrivateObjectNotFound:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='DOCUMENT_NOT_FOUND',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return
    except PrivateStorageError:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='STORAGE_UNAVAILABLE',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return

    try:
        text = extract_text(original_content, document.file_type)
    except Exception:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='DOCUMENT_INVALID',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return
    if not text.strip():
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='DOCUMENT_INVALID',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return
    max_text_characters = int(os.getenv('AI_MAX_TEXT_CHARACTERS', '2000000'))
    if len(text) > max_text_characters:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='DOCUMENT_TOO_LARGE',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return

    if not job_is_running(job.id):
        return
    AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.PROCESSING,
    ).update(progress_stage='detect_sensitive_data', worker_lock_at=timezone.now())
    policy_rules = {}
    user_role = ''
    if document.organization_id:
        from apps.enterprise.models import OrganizationMembership, PrivacyPolicy
        active_policies = PrivacyPolicy.objects.filter(
            organization_id=document.organization_id,
            active=True,
        ).order_by('created_at')
        policy_rules = merge_policy_rules([policy.rules for policy in active_policies])
        user_role = OrganizationMembership.objects.filter(
            organization_id=document.organization_id,
            user_id=document.user_id,
            is_active=True,
        ).values_list('role', flat=True).first() or ''
    graph_state = run_privacy_graph(
        text,
        int(os.getenv('AI_MAX_PROTECTION_ATTEMPTS', '2')),
        policy_rules=policy_rules,
        document_type=document.file_type,
        user_role=user_role,
    )
    if graph_state['processing_status'] == 'failed':
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code=graph_state['error_code'] or 'PROTECTION_FAILED',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return
    if not job_is_running(job.id):
        return
    findings = graph_state['findings']
    for finding in findings:
        SensitiveFinding.objects.create(
            document=document,
            entity_type=finding['entity_type'],
            confidence=finding['confidence'],
            start_position=finding['start_position'],
            end_position=finding['end_position'],
            sensitivity_level=finding['sensitivity_level'],
            detection_source=finding['detection_source'],
            safe_reference=finding['detected_text_or_safe_reference'],
            risk_level=finding.get('risk_level', 'Medium'),
            explanation=finding.get('explanation', ''),
            recommended_protection=finding.get('recommended_protection', 'mask'),
            relationships=finding.get('relationships', []),
        )

    AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.PROCESSING,
    ).update(progress_stage='assess_privacy_risk', worker_lock_at=timezone.now())
    risk = graph_state['risk_assessment']
    AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.PROCESSING,
    ).update(progress_stage='protect_document', worker_lock_at=timezone.now())
    protected_text = graph_state['protected_text']
    mapping_available = False
    if findings:
        try:
            encrypted = encrypt_mapping(graph_state.get('protection_mapping') or build_pseudonymization_mapping(
                text,
                findings,
                policy_rules,
            ))
            PseudonymizationMapping.objects.create(document=document, encrypted_mapping=encrypted)
            mapping_available = True
        except MappingEncryptionUnavailable:
            mapping_available = False
            PseudonymizationAudit.objects.create(
                user=document.user,
                document=document,
                action='MAPPING_ENCRYPTION',
                result='FAILED_CLOSED',
            )
    verification_result = graph_state['verification_result']
    remaining = [
        {'entity_type': entity} for entity in verification_result['remaining_sensitive_entities']
    ]
    verification_passed = verification_result['verification_passed']

    if not job_is_running(job.id):
        return
    try:
        output_reference = save_private_bytes(
            protected_text.encode('utf-8'),
            document.user,
            'text/plain',
        )
    except PrivateStorageError:
        AIProcessingJob.objects.filter(
            id=job.id,
            status=AIProcessingJob.Status.PROCESSING,
        ).update(
            status=AIProcessingJob.Status.FAILED,
            error_code='STORAGE_UNAVAILABLE',
            completed_at=timezone.now(),
            worker_lock_at=None,
        )
        return
    if not job_is_running(job.id):
        delete_private_file(output_reference, document.user)
        return
    document.protected_file_reference = output_reference
    document.save(update_fields=['protected_file_reference'])
    if document.organization_id:
        from apps.enterprise.models import DocumentVersion
        from apps.enterprise.models import DocumentActivity
        existing = DocumentVersion.objects.filter(document=document).count()
        DocumentVersion.objects.create(
            document=document,
            organization=document.organization,
            version_number=existing + 1,
            original_reference=document.original_file_reference,
            protected_reference=output_reference,
            checksum=document.checksum,
            metadata={'verification_status': 'PASSED' if verification_passed else 'REVIEW_REQUIRED'},
            created_by=document.user,
        )
        DocumentActivity.objects.create(
            organization=document.organization,
            document=document,
            user=document.user,
            action='PROTECTED_VERSION_CREATED',
            metadata={'verification_status': 'PASSED' if verification_passed else 'REVIEW_REQUIRED'},
        )

    report = {
        'document_id': str(document.id),
        'job_id': str(job.id),
        'total_detected_entities': len(findings),
        'entity_summary': {kind: sum(1 for item in findings if item['entity_type'] == kind) for kind in {item['entity_type'] for item in findings}},
        'risk_score': risk['risk_score'],
        'risk_level': risk['risk_level'],
        'risk_band': risk.get('risk_band', risk['risk_level'].upper()),
        'risk_contributors': risk.get('risk_contributors', []),
        'findings': [
            {
                'finding_id': item.get('finding_id', ''),
                'entity_type': item['entity_type'],
                'safe_reference': item['detected_text_or_safe_reference'],
                'start_position': item['start_position'],
                'end_position': item['end_position'],
                'confidence': item['confidence'],
                'confidence_class': item.get('confidence_class', 'PROBABLE'),
                'sensitivity_category': item.get('sensitivity_category', 'personal'),
                'detection_method': item.get('detection_method', item.get('detection_source', 'unknown')),
                'explanation': item.get('explanation', ''),
                'recommended_protection': item.get('recommended_protection', 'pseudonymize'),
                'relationships': item.get('relationships', []),
            }
            for item in findings
        ],
        'relationships': graph_state.get('relationships', []),
        'protection_methods': sorted({item['action'] for item in graph_state.get('protection_manifest', [])}),
        'protection_decisions': [
            {
                'finding_id': item.get('finding_id', ''),
                'entity_type': item.get('entity_type', ''),
                'action': item.get('action', ''),
                'replacement': item.get('replacement', ''),
            }
            for item in graph_state.get('protection_manifest', [])
        ],
        'verification_status': 'PASSED' if verification_passed else 'REVIEW_REQUIRED',
        'remaining_sensitive_entities': [item['entity_type'] for item in remaining],
        'verification': {
            key: verification_result.get(key)
            for key in (
                'verification_explanation',
                'failed_checks',
                'recommended_actions',
                'residual_risk_score',
                'residual_risk_level',
                'residual_risk',
                'reidentification_risk',
                'evidence_references',
            )
        },
        'residual_risk_score': verification_result.get('residual_risk_score', 0),
        'residual_risk_level': verification_result.get('residual_risk_level', 'LOW'),
        'reidentification_risk': verification_result.get(
            'reidentification_risk',
            risk.get('reidentification', {}),
        ),
        'initial_reidentification_risk': risk.get('reidentification', {}),
        'policy_evaluation': graph_state.get('policy_evaluation', {}),
        'release_status': 'READY' if graph_state.get('processing_status') == 'completed' else 'REVIEW_REQUIRED',
        'restoration_available': mapping_available,
        'anonymity_guarantee': False,
        'recommendations': risk['recommended_actions'],
        'processing_summary': 'Local deterministic processing completed.',
        'created_at': timezone.now().isoformat(),
    }
    PrivacyAnalysis.objects.update_or_create(
        document=document,
        defaults={
            'risk_score': risk['risk_score'],
            'risk_level': risk['risk_level'],
            'findings_summary': report['entity_summary'],
            'protection_summary': {'methods': report['protection_methods']},
            'verification_status': 'PASSED' if verification_passed else 'REVIEW_REQUIRED',
            'report_data': report,
            'risk_components': risk,
        },
    )
    ProcessingAttempt.objects.create(
        job=job,
        stage='verify_protection',
        attempt_number=1,
        status='PASSED' if verification_passed else 'REVIEW_REQUIRED',
        safe_error_code='' if verification_passed else 'VERIFICATION_FAILED',
    )
    final_status = (
        AIProcessingJob.Status.COMPLETED
        if verification_passed and graph_state.get('processing_status') == 'completed'
        else AIProcessingJob.Status.REVIEW_REQUIRED
    )
    AIProcessingJob.objects.filter(
        id=job.id,
        status=AIProcessingJob.Status.PROCESSING,
    ).update(
        status=final_status,
        progress_stage='persist_results',
        completed_at=timezone.now(),
        worker_lock_at=None,
    )
    if document.organization_id:
        from apps.enterprise.services import (
            append_audit_for_user,
            create_document_review_for_job,
        )
        if final_status == AIProcessingJob.Status.REVIEW_REQUIRED:
            create_document_review_for_job(
                job.id,
                separation_of_duties_required=policy_rules.get(
                    'require_separation_of_duties',
                    False,
                ),
            )
        append_audit_for_user(
            document.user,
            document.organization,
            'DOCUMENT_PRIVACY_ANALYSIS_COMPLETED',
            f'job:{job.id}',
            'PASSED' if final_status == AIProcessingJob.Status.COMPLETED else 'REVIEW_REQUIRED',
        )
