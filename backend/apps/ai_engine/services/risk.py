import math
from collections import Counter
from typing import Any

from .reidentification import assess_reidentification_risk


_BASE_POINTS = {
    'credential': 34,
    'financial': 30,
    'health': 26,
    'personal': 20,
    'enterprise': 12,
    'quasi_identifier': 9,
}


def assess_privacy_risk(
    findings: list[dict[str, Any]],
    relationships: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    relationships = relationships or []
    counts = Counter(item.get('entity_type', 'UNKNOWN') for item in findings)
    contributors = []
    raw_score = 0.0
    for finding in findings:
        category = finding.get('sensitivity_category', 'personal')
        confidence = max(0.0, min(1.0, float(finding.get('confidence', 0.5))))
        points = _BASE_POINTS.get(category, 16) * confidence
        if finding.get('confidence_class') == 'UNCERTAIN':
            points = max(points, _BASE_POINTS.get(category, 16) * 0.35)
        raw_score += points
        contributors.append({
            'code': 'ENTITY_SENSITIVITY',
            'entity_type': finding.get('entity_type', 'UNKNOWN'),
            'sensitivity_category': category,
            'confidence': round(confidence, 3),
            'points': round(points, 1),
            'explanation': f'{finding.get("entity_type", "Finding")} contributes according to its configured sensitivity and confidence.',
        })

    repeated_bonus = min(12, sum(max(0, count - 1) * 3 for count in counts.values()))
    relationship_bonus = min(18, sum(4 if item.get('inferred') else 6 for item in relationships))
    reidentification = assess_reidentification_risk(findings, relationships)
    combination_bonus = min(20, reidentification['score'] * 0.25)
    score = max(0, min(100, int(math.ceil(raw_score + repeated_bonus + relationship_bonus + combination_bonus))))
    band = 'LOW' if score < 20 else 'MEDIUM' if score < 45 else 'HIGH' if score < 75 else 'CRITICAL'
    legacy_level = {'LOW': 'Low', 'MEDIUM': 'Moderate', 'HIGH': 'High', 'CRITICAL': 'Critical'}[band]

    if repeated_bonus:
        contributors.append({
            'code': 'REPEATED_FINDINGS',
            'points': repeated_bonus,
            'explanation': 'Repeated entity types increase exposure, with a bounded frequency contribution.',
        })
    if relationship_bonus:
        contributors.append({
            'code': 'ENTITY_LINKABILITY',
            'points': relationship_bonus,
            'explanation': 'Evidence-backed relationships increase the potential to link attributes to a person.',
        })
    if combination_bonus:
        contributors.append({
            'code': 'QUASI_IDENTIFIER_COMBINATION',
            'points': round(combination_bonus, 1),
            'explanation': 'Multiple quasi-identifiers increase heuristic re-identification exposure.',
        })
    actions = []
    if findings:
        actions.extend(['Apply policy-selected protection to each finding.', 'Verify the protected output independently.'])
    if score >= 75:
        actions.append('Require human review before release because the risk score is critical.')
    elif score >= 45:
        actions.append('Review risk contributors and protection outcomes before release.')
    if reidentification['score'] >= 20:
        actions.extend(reidentification['recommended_actions'])
    if not actions:
        actions.append('No configured sensitive findings were detected; this is not proof of anonymity.')
    return {
        'risk_score': score,
        'risk_band': band,
        'risk_level': legacy_level,
        'identified_risks': sorted(counts),
        'contextual_risk': 'Related sensitive context detected' if relationships else 'No evidence-backed relationships detected',
        'reidentification_risk': reidentification['level'],
        'reidentification': reidentification,
        'reasoning': 'Deterministic weighted assessment using sensitivity category, confidence, repeated findings, relationships, and quasi-identifier combinations.',
        'risk_contributors': contributors,
        'score_components': {
            'entity_sensitivity': round(raw_score, 1),
            'repeated_findings': repeated_bonus,
            'entity_linkability': relationship_bonus,
            'quasi_identifier_combinations': round(combination_bonus, 1),
        },
        'recommended_actions': list(dict.fromkeys(actions)),
    }
