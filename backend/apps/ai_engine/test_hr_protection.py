from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from reportlab.pdfgen import canvas
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
from apps.ai_engine.privacy import extract_text, process_job
from apps.ai_engine.services.detection import detect_sensitive_entities
from apps.ai_engine.services.protection import apply_protection
from apps.ai_engine.services.relationships import build_entity_relationships
from apps.ai_engine.services.verification import verify_protected_output
from apps.enterprise.models import Organization, OrganizationMembership, TamperEvidentAuditRecord


HR_TEXT = """Employee: [PERSON_001]: EMP-DEMO-3307
Work email: [EMAIL_001]
Phone: [PHONE_NUMBER_001]
Address: [PHYSICAL_ADDRESS_001], Demo Layout, Bengaluru 560001
Date of birth: [DATE_TIME_001]
Emergency contact: [PERSON_002], +91 90000 10003
Department: Finance Operations
Role: Accounts Analyst
Salary: INR 8,40,000
PAN-like value: ABCDE1234F
Bank account test value: 000123456789
IFSC-like test value: DEMO0000123"""

SENSITIVE_VALUES = (
    'EMP-DEMO-3307', 'Demo Layout, Bengaluru 560001', '+91 90000 10003',
    '8,40,000', 'ABCDE1234F', '000123456789', 'DEMO0000123',
)


@pytest.mark.parametrize(('text', 'entity'), [
    ('Employee ID: EMP-DEMO-3307', 'EMPLOYEE_ID'),
    ('Emergency contact: Alex Example, +91 90000 10003', 'PHONE'),
    ('Mobile: 9000010003', 'PHONE'),
    ('Date of birth: 12/04/1990', 'DATE_OF_BIRTH'),
    ('Address: Demo Layout, Bengaluru 560001', 'PHYSICAL_ADDRESS'),
    ('Salary: INR 8,40,000', 'SALARY'),
    ('PAN-like value: ABCDE1234F', 'TAX_IDENTIFIER'),
    ('Bank account test value: 000123456789', 'BANK_ACCOUNT'),
    ('IFSC-like test value: DEMO0000123', 'IFSC'),
])
def test_contextual_hr_fields_are_detected(text, entity, monkeypatch):
    monkeypatch.setattr('apps.ai_engine.services.detection._presidio_analyzer', lambda: None)
    assert entity in {item['entity_type'] for item in detect_sensitive_entities(text)}


def test_repeated_values_and_relationships_are_protected(monkeypatch):
    monkeypatch.setattr('apps.ai_engine.services.detection._presidio_analyzer', lambda: None)
    text = 'Employee: Alex Example\nEmployee ID: EMP-DEMO-3307\nSalary: INR 8,40,000\nReference EMP-DEMO-3307'
    findings = detect_sensitive_entities(text)
    relationships = build_entity_relationships(text, findings)
    protected, _, manifest = apply_protection(text, findings)
    assert 'EMP-DEMO-3307' not in protected
    assert protected.count('[EMPLOYEE_ID_001]') == 2
    assert any(item['relationship_type'] == 'PERSON_HAS_EMPLOYEE_ID' for item in relationships)
    assert any(item['relationship_type'] == 'PERSON_HAS_SALARY' for item in relationships)
    assert verify_protected_output(text, protected, findings, manifest)['verification_passed']


def test_emergency_contact_relationship_is_explicit(monkeypatch):
    monkeypatch.setattr('apps.ai_engine.services.detection._presidio_analyzer', lambda: None)
    text = 'Emergency contact: Alex Example, +91 90000 10003'
    findings = detect_sensitive_entities(text)
    relationships = build_entity_relationships(text, findings)
    assert any(item['relationship_type'] == 'PERSON_HAS_PHONE' and not item['inferred'] for item in relationships)


def test_independent_verifier_catches_values_missed_by_detector(monkeypatch):
    monkeypatch.setattr('apps.ai_engine.services.verification.detect_sensitive_entities', lambda text: [])
    result = verify_protected_output(HR_TEXT, HR_TEXT, [], [])
    assert not result['verification_passed']
    assert 'INDEPENDENT_SENSITIVE_DATA_REMAINS' in result['failed_checks']
    assert {'EMPLOYEE_ID', 'PHONE', 'SALARY', 'TAX_IDENTIFIER', 'BANK_ACCOUNT', 'IFSC'} <= set(result['remaining_sensitive_entities'])


def test_ordinary_business_values_are_not_reclassified(monkeypatch):
    monkeypatch.setattr('apps.ai_engine.services.detection._presidio_analyzer', lambda: None)
    text = 'Department: Finance Operations\nRole: Accounts Analyst\nEmployee count: 10\nInvoice total: INR 5,000\nProject reference: FIN-2026-001\nReference: 9000010003'
    findings = detect_sensitive_entities(text)
    assert not ({'PERSON', 'PHONE', 'EMPLOYEE_ID', 'SALARY', 'BANK_ACCOUNT', 'TAX_IDENTIFIER', 'IFSC'} & {
        item['entity_type'] for item in findings
    })
    protected, _, manifest = apply_protection(text, findings)
    assert 'Invoice total: INR 5,000' in protected
    assert 'Employee count: 10' in protected
    assert verify_protected_output(text, protected, findings, manifest)['verification_passed']


@pytest.mark.django_db
def test_independent_verification_blocks_release_and_records_audit(tmp_path, monkeypatch):
    monkeypatch.setattr('apps.ai_engine.tools._detect_sensitive_entities', lambda text: [])
    monkeypatch.setattr('apps.ai_engine.services.verification.detect_sensitive_entities', lambda text: [])
    user = get_user_model().objects.create_user(username='synthetic-residual', email='residual@example.test')
    org = Organization.objects.create(name='Synthetic Residual', slug='synthetic-residual')
    OrganizationMembership.objects.create(organization=org, user=user, role='STANDARD_USER')
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
        uploaded = client.post('/api/v1/ai/documents/upload/', {
            'file': SimpleUploadedFile('synthetic.txt', HR_TEXT.encode(), content_type='text/plain'),
        }, format='multipart')
        document = ProtectedDocument.objects.select_related('job').get(pk=uploaded.data['document']['id'])
        document.job.status = AIProcessingJob.Status.PROCESSING
        document.job.save(update_fields=['status'])
        process_job(document.job, document)
        document.job.refresh_from_db()
        document.refresh_from_db()
        assert document.job.status == AIProcessingJob.Status.REVIEW_REQUIRED
        assert document.analysis.verification_status == 'REVIEW_REQUIRED'
        assert 'INDEPENDENT_SENSITIVE_DATA_REMAINS' in document.analysis.report_data['verification']['failed_checks']
        assert all(value not in str(document.analysis.report_data) for value in SENSITIVE_VALUES)
        assert client.get(f'/api/v1/ai/documents/{document.id}/download/').status_code == 409
        assert TamperEvidentAuditRecord.objects.filter(
            organization=org, event_type='DOCUMENT_PRIVACY_ANALYSIS_COMPLETED', result='REVIEW_REQUIRED',
        ).exists()


@pytest.mark.django_db
def test_previously_verified_output_is_rechecked_before_release(tmp_path):
    user = get_user_model().objects.create_user(username='synthetic-legacy', email='legacy@example.test')
    org = Organization.objects.create(name='Synthetic Legacy', slug='synthetic-legacy')
    OrganizationMembership.objects.create(organization=org, user=user, role='STANDARD_USER')
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
        uploaded = client.post('/api/v1/ai/documents/upload/', {
            'file': SimpleUploadedFile('synthetic.txt', b'Original text', content_type='text/plain'),
        }, format='multipart')
        document = ProtectedDocument.objects.select_related('job').get(pk=uploaded.data['document']['id'])
        output = tmp_path / 'old-protected.txt'
        output.write_text('Salary: INR 8,40,000', encoding='utf-8')
        document.protected_file_reference = str(output)
        document.save(update_fields=['protected_file_reference'])
        document.job.status = AIProcessingJob.Status.COMPLETED
        document.job.save(update_fields=['status'])
        PrivacyAnalysis.objects.create(
            document=document, risk_score=0, risk_level='Low', findings_summary={},
            protection_summary={}, verification_status='PASSED', report_data={'release_status': 'READY'},
        )
        response = client.get(f'/api/v1/ai/documents/{document.id}/download/')
        assert response.status_code == 409
        assert response.data['error_code'] == 'VERIFICATION_FAILED'
        assert TamperEvidentAuditRecord.objects.filter(
            organization=org, event_type='DOCUMENT_RELEASE_BLOCKED', result='VERIFICATION_FAILED',
        ).exists()


@pytest.mark.django_db
def test_synthetic_hr_pdf_complete_private_workflow(tmp_path):
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    text = pdf.beginText(40, 800)
    for line in HR_TEXT.splitlines():
        text.textLine(line)
    pdf.drawText(text)
    pdf.save()
    pdf_content = buffer.getvalue()
    extracted = extract_text(pdf_content, 'PDF')
    assert all(value in extracted for value in SENSITIVE_VALUES)

    user = get_user_model().objects.create_user(username='synthetic-hr-pdf', email='hr-pdf@example.test')
    org = Organization.objects.create(name='Synthetic HR', slug='synthetic-hr')
    OrganizationMembership.objects.create(organization=org, user=user, role='STANDARD_USER')
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(org.id))
    with override_settings(PRIVATE_MEDIA_ROOT=tmp_path):
        uploaded = client.post('/api/v1/ai/documents/upload/', {
            'file': SimpleUploadedFile('synthetic.pdf', pdf_content, content_type='application/pdf'),
        }, format='multipart')
        assert uploaded.status_code == 201
        document = ProtectedDocument.objects.select_related('job').get(pk=uploaded.data['document']['id'])
        document.job.status = AIProcessingJob.Status.PROCESSING
        document.job.save(update_fields=['status'])
        process_job(document.job, document)
        document.job.refresh_from_db()
        assert document.job.status == AIProcessingJob.Status.COMPLETED
        response = client.get(f'/api/v1/ai/documents/{document.id}/download/')
        assert response.status_code == 200
        protected = response.content.decode('utf-8')
        assert all(value not in protected for value in SENSITIVE_VALUES)
        assert 'Finance Operations' in protected
        assert TamperEvidentAuditRecord.objects.filter(
            organization=org, event_type='DOCUMENT_PRIVACY_ANALYSIS_COMPLETED',
        ).exists()
