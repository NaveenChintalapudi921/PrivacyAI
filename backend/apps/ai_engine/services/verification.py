from typing import Any

from .detection import detect_sensitive_entities
from .reidentification import assess_reidentification_risk
from .risk import assess_privacy_risk
from .residual import inspect_residual_types
from .detection import SENSITIVITY_CATEGORIES


def verify_protected_output(
    original_text: str,
    protected_text: str,
    original_findings: list[dict[str, Any]],
    protection_manifest: list[dict[str, Any]],
    relationships: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    remaining = detect_sensitive_entities(protected_text)
    independent_types = inspect_residual_types(protected_text)
    failed_checks: list[str] = []
    protected_folded = protected_text.casefold()
    for finding in original_findings:
        original_value = original_text[finding['start_position']:finding['end_position']]
        if original_value and original_value.casefold() in protected_folded:
            failed_checks.append('ORIGINAL_VALUE_REMAINS')
            break
    if remaining:
        failed_checks.append('SENSITIVE_PATTERN_REMAINS')
    if independent_types:
        failed_checks.append('INDEPENDENT_SENSITIVE_DATA_REMAINS')
    missing_replacements = [
        item for item in protection_manifest
        if item.get('replacement') and item['replacement'] not in protected_text
    ]
    if missing_replacements:
        failed_checks.append('PROTECTION_REPLACEMENT_MISSING')

    residual_relationships = []
    detected_types = {item['entity_type'] for item in remaining}
    independent_findings = [{
        'entity_type': entity,
        'sensitivity_category': SENSITIVITY_CATEGORIES.get(entity, 'personal'),
        'confidence': 0.9,
    } for entity in sorted(independent_types - detected_types)]
    residual_risk = assess_privacy_risk(remaining + independent_findings, residual_relationships)
    reidentification = assess_reidentification_risk(remaining + independent_findings, residual_relationships)
    failed_checks = sorted(set(failed_checks))
    passed = not failed_checks
    return {
        'verification_passed': passed,
        'verification_status': 'PASSED' if passed else 'REVIEW_REQUIRED',
        'verification_score': max(0, 100 - 30 * len(failed_checks)),
        'verification_method': 'Independent local scan plus original-value leakage and replacement-consistency checks.',
        'verification_explanation': (
            'No configured sensitive patterns or original detected values remained in the protected output. '
            'This is not proof of absolute anonymity.'
            if passed else 'One or more independent protection checks failed; protected download must remain blocked.'
        ),
        'remaining_sensitive_entities': sorted(detected_types | independent_types),
        'findings_remaining': [
            {
                'finding_id': item.get('finding_id', ''),
                'entity_type': item['entity_type'],
                'safe_reference': item['detected_text_or_safe_reference'],
                'start_position': item['start_position'],
                'end_position': item['end_position'],
                'confidence': item['confidence'],
            }
            for item in remaining
        ],
        'failed_checks': failed_checks,
        'recommended_actions': (
            [] if passed else ['Apply stronger protection to the remaining findings and rerun verification.']
        ),
        'residual_risk_score': residual_risk['risk_score'],
        'residual_risk_level': residual_risk['risk_band'],
        'residual_risk': residual_risk,
        'reidentification_risk': reidentification,
        'evidence_references': [
            item.get('finding_id', '') for item in original_findings if item.get('finding_id')
        ],
    }
