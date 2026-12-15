import math
from types import SimpleNamespace
import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.ai_engine.models import AIProcessingJob, PrivacyAnalysis, ProtectedDocument
from apps.ai_engine.services.copilot import answer_privacy_question
from apps.ai_engine.services.detection import detect_sensitive_entities
from apps.ai_engine.services.policy import evaluate_policy_rules, merge_policy_rules
from apps.ai_engine.services.protection import apply_protection
from apps.ai_engine.services.reidentification import assess_reidentification_risk
from apps.ai_engine.services.relationships import build_entity_relationships
from apps.ai_engine.services.risk import assess_privacy_risk
from apps.ai_engine.services.verification import verify_protected_output
from apps.enterprise.models import Organization, OrganizationMembership, PrivacyPolicy


def test_contextual_detection_exposes_safe_evidence_and_relationships():
    text = (
        'Alex Morgan works in Finance Department.\n'
        'Email: alex@example.test.\n'
        'Employee ID: EMP-2048.\n'
        'Assigned to Project Falcon.'
    )
    findings = detect_sensitive_entities(text)
    relationships = build_entity_relationships(text, findings)

    entity_types = {item['entity_type'] for item in findings}
    assert {'PERSON', 'EMAIL', 'EMPLOYEE_ID', 'DEPARTMENT', 'PROJECT'} <= entity_types
    assert any(item['relationship_type'] == 'PERSON_HAS_EMAIL' for item in relationships)
    assert any(item['relationship_type'] == 'PERSON_HAS_EMPLOYEE_ID' and item['inferred'] for item in relationships)
    assert any(item['relationship_type'] == 'PERSON_ASSOCIATED_WITH_PROJECT' for item in relationships)
    assert all('alex@example.test' not in str(item) for item in findings)
    assert all('EMP-2048' not in str(item) for item in relationships)
    assert all(0 <= item['confidence'] <= 1 and item['evidence'] for item in relationships)


def test_custom_recognizers_are_configurable_and_return_safe_references():
    with override_settings(AI_CUSTOM_RECOGNIZERS=[{
        'entity_type': 'CASE_REFERENCE',
        'pattern': r'\bCASE-(\d{5})\b',
        'sensitivity_category': 'enterprise',
        'confidence': 0.8,
    }]):
        findings = detect_sensitive_entities('Internal reference CASE-12345.')
    finding = next(item for item in findings if item['entity_type'] == 'CASE_REFERENCE')
    assert finding['detection_method'] == 'custom_regex'
    assert finding['confidence_class'] == 'PROBABLE'
    assert finding['detected_text_or_safe_reference'] == '[CASE_REFERENCE_001]'
    assert '12345' not in str(finding)


def test_detection_handles_empty_and_malformed_text_explicitly():
    assert detect_sensitive_entities('') == []
    with pytest.raises(TypeError, match='DOCUMENT_TEXT_INVALID'):
        detect_sensitive_entities(None)


def test_credit_card_luhn_filter_and_unicode_offsets():
    text = '😀 Payment 4111 1111 1111 1111 belongs to synthetic@example.test.'
    findings = detect_sensitive_entities(text)
    card = next(item for item in findings if item['entity_type'] == 'CREDIT_CARD')
    email = next(item for item in findings if item['entity_type'] == 'EMAIL')
    assert text[card['start_position']:card['end_position']] == '4111 1111 1111 1111'
    assert text[email['start_position']:email['end_position']] == 'synthetic@example.test'
    assert not any(
        item['entity_type'] == 'CREDIT_CARD'
        for item in detect_sensitive_entities('Reference number 1234567890123.')
    )


def test_protection_is_consistent_overlap_safe_and_policy_adaptive():
    text = '😀 contact repeat@example.test; repeat@example.test'
    findings = detect_sensitive_entities(text)
    protected, mapping, manifest = apply_protection(text, findings)
    assert protected.count('[EMAIL_001]') == 2
    assert len(mapping) == 1
    assert all(item['action'] == 'pseudonymize' for item in manifest)
    assert protected.startswith('😀 contact')

    overlapping = [
        {'finding_id': 'email', 'entity_type': 'EMAIL', 'start_position': 0, 'end_position': 15, 'confidence': 0.8},
        {'finding_id': 'secret', 'entity_type': 'CREDENTIAL', 'start_position': 0, 'end_position': 15, 'confidence': 0.99},
    ]
    output, _, decisions = apply_protection('secret-value-12', overlapping)
    assert output == '[REDACTED]'
    assert decisions[0]['action'] == 'full_redaction'

    action_text = 'Finance Department'
    action_finding = detect_sensitive_entities(action_text)
    generalized, _, action_manifest = apply_protection(
        action_text,
        action_finding,
        {'default_action': 'pseudonymize', 'entity_actions': {'DEPARTMENT': 'generalize'}},
    )
    assert generalized == '[DEPARTMENT]'
    assert action_manifest[0]['action'] == 'generalize'

    email = 'reader@example.test'
    email_finding = detect_sensitive_entities(email)
    masked, _, _ = apply_protection(email, email_finding, {'default_action': 'partial_mask'})
    tokenized, _, token_manifest = apply_protection(email, email_finding, {'default_action': 'tokenize'})
    assert masked == 'r***@example.test'
    assert tokenized == '[EMAIL_TOKEN_001]'
    assert token_manifest[0]['action'] == 'tokenize'

    credential = 'password=synthetic-secret-934'
    credential_finding = detect_sensitive_entities(credential)
    redacted, _, _ = apply_protection(credential, credential_finding)
    assert 'synthetic-secret-934' not in redacted
    assert redacted.startswith('password=')


def test_risk_boundaries_repeat_findings_and_reidentification_explanation():
    empty = assess_privacy_risk([])
    assert empty['risk_score'] == 0
    assert empty['risk_band'] == 'LOW'
    many = [
        {
            'entity_type': 'CREDENTIAL',
            'sensitivity_category': 'credential',
            'confidence': 1.0,
            'confidence_class': 'CONFIRMED',
        }
        for _ in range(5)
    ]
    risk = assess_privacy_risk(many)
    assert 0 <= risk['risk_score'] <= 100
    assert risk['risk_band'] == 'CRITICAL'
    assert risk['score_components']['repeated_findings'] > 0
    assert any(item['code'] == 'REPEATED_FINDINGS' for item in risk['risk_contributors'])
    assert risk['risk_score'] == min(100, math.ceil(sum(risk['score_components'].values())))
    assert any('human review' in action.lower() for action in risk['recommended_actions'])

    reidentification = assess_reidentification_risk([
        {'entity_type': 'DATE_OF_BIRTH'},
        {'entity_type': 'DEPARTMENT'},
        {'entity_type': 'PROJECT'},
    ])
    assert reidentification['score'] > 0
    assert reidentification['combinations']
    assert 'not a formal anonymity guarantee' in reidentification['explanation']


def test_verification_fails_when_original_identifier_remains():
    text = 'Contact synthetic@example.test.'
    findings = detect_sensitive_entities(text)
    verification = verify_protected_output(text, text, findings, [])
    assert verification['verification_passed'] is False
    assert 'ORIGINAL_VALUE_REMAINS' in verification['failed_checks']
    assert 'SENSITIVE_PATTERN_REMAINS' in verification['failed_checks']
    assert verification['residual_risk_score'] > 0


def test_redaction_marker_normalization_preserves_real_findings_and_offsets(monkeypatch):
    text = '[REDACTED]\nAlex Example\nemail: synthetic@example.test'

    def analyze(*, text, language):
        start = text.index('Alex Example')
        return [SimpleNamespace(entity_type='PERSON', start=start, end=start + len('Alex Example'), score=0.9)]

    monkeypatch.setattr(
        'apps.ai_engine.services.detection._presidio_analyzer',
        lambda: SimpleNamespace(analyze=analyze),
    )
    findings = detect_sensitive_entities(text)
    person = next(item for item in findings if item['entity_type'] == 'PERSON')
    assert text[person['start_position']:person['end_position']] == 'Alex Example'
    assert {'PERSON', 'EMAIL'} <= {item['entity_type'] for item in findings}
    verification = verify_protected_output(text, text, findings, [])
    assert not verification['verification_passed']
    assert {'ORIGINAL_VALUE_REMAINS', 'SENSITIVE_PATTERN_REMAINS'} <= set(verification['failed_checks'])

def test_policy_thresholds_conflicts_and_restrictive_merge():
    rules = {
        'require_local_only': True,
        'allowed_privacy_modes': ['SANITIZED_CLOUD'],
        'high_risk_threshold': 60,
        'max_residual_risk_score': 10,
        'block_failed_verification': True,
    }
    result = evaluate_policy_rules(rules, {
        'risk_score': 60,
        'residual_risk_score': 20,
        'privacy_mode': 'SANITIZED_CLOUD',
        'verification_status': 'REVIEW_REQUIRED',
    })
    assert result['result'] == 'VIOLATION'
    assert {'HIGH_RISK_REQUIRES_REVIEW', 'LOCAL_ONLY_REQUIRED', 'RESIDUAL_RISK_TOO_HIGH', 'VERIFICATION_REQUIRED'} <= set(result['violations'])
    assert 'LOCAL_ONLY_MODE_CONFLICT' in {item['code'] for item in result['conflicts']}

    merged = merge_policy_rules([
        {'default_action': 'partial_mask'},
        {'default_action': 'partial_mask'},
        {'default_action': 'full_redaction'},
        {'default_action': 'pseudonymize'},
        {'allowed_user_roles': ['ORGANIZATION_ADMIN', 'PRIVACY_OFFICER']},
        {'allowed_user_roles': ['ORGANIZATION_ADMIN']},
        {'high_risk_threshold': 80},
        {'high_risk_threshold': 60},
    ])
    assert merged['high_risk_threshold'] == 60
    assert merged['default_action'] == 'full_redaction'
    assert merged['allowed_user_roles'] == ['ORGANIZATION_ADMIN']

    denied_all = merge_policy_rules([
        {'allowed_user_roles': ['ORGANIZATION_ADMIN']},
        {'allowed_user_roles': ['PRIVACY_OFFICER']},
    ])
    outcome = evaluate_policy_rules(denied_all, {'user_role': 'ORGANIZATION_ADMIN'})
    assert outcome['result'] == 'VIOLATION'
    assert 'USER_ROLE_NOT_ALLOWED' in outcome['violations']
    review_required = evaluate_policy_rules(
        {'require_human_review': True},
        {'verification_status': 'PASSED'},
    )
    assert review_required['result'] == 'VIOLATION'
    assert 'HUMAN_REVIEW_REQUIRED' in review_required['violations']
    compliant = evaluate_policy_rules({}, {'verification_status': 'PENDING'})
    assert 'verify' in compliant['recommended_actions'][0].lower()


@pytest.mark.django_db
def test_job_start_evaluates_document_type_and_membership_role_policy():
    user = get_user_model().objects.create_user(
        username='phase5policyuser',
        email='phase5policyuser@example.test',
        password='StrongPhaseFive!934',
    )
    organization = Organization.objects.create(name='Phase Five Policy Org', slug='phase-five-policy-org')
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )
    PrivacyPolicy.objects.create(
        organization=organization,
        name='Restrict roles and file types',
        rules={
            'allowed_user_roles': ['PRIVACY_OFFICER'],
            'allowed_document_types': ['PDF'],
        },
        created_by=user,
    )
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    uploaded = client.post(
        '/api/v1/ai/documents/upload/',
        {'file': SimpleUploadedFile('synthetic.txt', b'Synthetic content.', content_type='text/plain')},
        format='multipart',
    )
    assert uploaded.status_code == 201
    response = client.post(
        '/api/v1/ai/jobs/',
        {
            'document_id': uploaded.data['document']['id'],
            'privacy_mode': 'LOCAL_ONLY',
            'provider': 'ollama',
            'external_processing_consent': False,
        },
        format='json',
    )
    assert response.status_code == 400
    assert response.data['error_code'] == 'POLICY_VIOLATION'


@pytest.mark.django_db
def test_job_start_does_not_apply_release_gates_before_processing(monkeypatch):
    user = get_user_model().objects.create_user(
        username='phase5releasegate',
        email='phase5releasegate@example.test',
        password='StrongPhaseFive!934',
    )
    organization = Organization.objects.create(name='Phase Five Release Org', slug='phase-five-release-org')
    OrganizationMembership.objects.create(
        organization=organization,
        user=user,
        role=OrganizationMembership.Role.ORGANIZATION_ADMIN,
    )
    PrivacyPolicy.objects.create(
        organization=organization,
        name='Review output after processing',
        rules={'block_failed_verification': True, 'require_human_review': True},
        created_by=user,
    )
    client = APIClient()
    client.force_authenticate(user)
    client.credentials(HTTP_X_ORGANIZATION_ID=str(organization.id))
    uploaded = client.post(
        '/api/v1/ai/documents/upload/',
        {'file': SimpleUploadedFile('synthetic.txt', b'Synthetic content.', content_type='text/plain')},
        format='multipart',
    )
    monkeypatch.setattr('apps.ai_engine.views.queue_job', lambda *args, **kwargs: True)

    response = client.post(
        '/api/v1/ai/jobs/',
        {
            'document_id': uploaded.data['document']['id'],
            'privacy_mode': 'LOCAL_ONLY',
            'provider': 'ollama',
            'external_processing_consent': False,
        },
        format='json',
    )
    assert response.status_code == 200
    assert response.data['status'] == AIProcessingJob.Status.QUEUED


def test_human_review_policy_holds_completed_graph_output():
    from apps.ai_engine.privacy_graph import run_privacy_graph

    result = run_privacy_graph(
        'Synthetic document with no personal identifiers.',
        policy_rules={'require_human_review': True},
    )
    assert result['verification_result']['verification_passed'] is True
    assert result['policy_evaluation']['result'] == 'VIOLATION'
    assert result['processing_status'] == 'review_required'


def test_copilot_returns_deterministic_non_provider_answer():
    result = answer_privacy_question(
        'Why was this report classified as high risk?',
        report={
            'risk_score': 88,
            'risk_band': 'CRITICAL',
            'verification_status': 'PASSED',
            'risk_contributors': [{'entity_type': 'CREDENTIAL', 'explanation': 'Credential risk.'}],
            'protection_methods': ['full_redaction'],
            'findings': [{'entity_type': 'CREDENTIAL', 'safe_reference': '[CREDENTIAL_001]'}],
        },
    )
    assert result['mode'] == 'DETERMINISTIC'
    assert result['provider'] == 'none'
    assert result['raw_document_transmitted'] is False
    assert result['sensitive_values_in_prompt'] is False
    assert 'Credential risk.' in result['response']


@pytest.mark.django_db
def test_document_copilot_uses_safe_report_without_provider_calls(monkeypatch):
    user = get_user_model().objects.create_user(
        username='phase5copilot',
        email='phase5copilot@example.test',
        password='StrongPhaseFive!934',
    )
    job = AIProcessingJob.objects.create(user=user, status=AIProcessingJob.Status.COMPLETED)
    document = ProtectedDocument.objects.create(
        user=user,
        job=job,
        original_file_reference='synthetic-original',
        original_filename='synthetic.txt',
        file_type='TXT',
        file_size=12,
        checksum='synthetic-checksum',
    )
    PrivacyAnalysis.objects.create(
        document=document,
        risk_score=45,
        risk_level='High',
        findings_summary={'EMAIL': 1},
        protection_summary={},
        verification_status='PASSED',
        report_data={
            'risk_score': 45,
            'risk_band': 'HIGH',
            'verification_status': 'PASSED',
            'findings': [{'entity_type': 'EMAIL', 'safe_reference': '[EMAIL_001]'}],
            'risk_contributors': [],
            'protection_methods': ['pseudonymize'],
            'remaining_sensitive_entities': [],
        },
    )

    def forbidden_provider(*args, **kwargs):
        raise AssertionError('The deterministic copilot must not call an AI provider.')

    monkeypatch.setattr('apps.ai_engine.views.ProviderFactory.create', forbidden_provider)
    client = APIClient()
    client.force_authenticate(user)
    response = client.post(
        f'/api/v1/ai/jobs/{job.id}/copilot/',
        {'question': 'Explain this report.'},
        format='json',
    )
    assert response.status_code == 200
    assert response.data['mode'] == 'DETERMINISTIC'
    assert response.data['provider'] == 'none'
    assert response.data['raw_document_transmitted'] is False
    assert response.data['sensitive_values_in_prompt'] is False
