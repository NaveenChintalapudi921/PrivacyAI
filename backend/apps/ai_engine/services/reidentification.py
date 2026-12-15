from typing import Any


_QUASI_IDENTIFIERS = {
    'DATE_OF_BIRTH', 'PHYSICAL_ADDRESS', 'DEPARTMENT', 'ROLE', 'PROJECT',
    'EMPLOYEE_ID', 'DATE', 'LOCATION', 'AGE',
}


def assess_reidentification_risk(findings: list[dict[str, Any]], relationships: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    quasi = [item for item in findings if item.get('entity_type') in _QUASI_IDENTIFIERS]
    person_links = [
        item for item in (relationships or [])
        if str(item.get('relationship_type', '')).startswith('PERSON_')
    ]
    combinations = []
    types = sorted({item.get('entity_type', 'UNKNOWN') for item in quasi})
    if len(types) >= 2:
        combinations.append({
            'entity_types': types,
            'risk': 'COMBINED_QUASI_IDENTIFIERS',
            'explanation': 'Multiple quasi-identifiers can narrow an individual even without a direct identifier.',
        })
    if len(person_links) > 0 and quasi:
        combinations.append({
            'entity_types': sorted(set(types + ['PERSON_ASSOCIATION'])),
            'risk': 'LINKED_QUASI_IDENTIFIERS',
            'explanation': 'Entity relationships increase linkability of the remaining quasi-identifiers.',
        })

    score = min(100, len(quasi) * 12 + max(0, len(types) - 1) * 14 + len(person_links) * 8)
    level = 'LOW' if score < 20 else 'MEDIUM' if score < 45 else 'HIGH' if score < 75 else 'CRITICAL'
    actions = []
    if quasi:
        actions.append('Generalize or redact remaining quasi-identifiers before release.')
    if person_links:
        actions.append('Review person-to-attribute links and remove unnecessary relationship context.')
    if not actions:
        actions.append('No configured residual quasi-identifiers were detected; this is not proof of anonymity.')
    return {
        'score': score,
        'level': level,
        'quasi_identifier_count': len(quasi),
        'risk_contributors': [
            {'entity_type': entity_type, 'count': sum(1 for item in quasi if item.get('entity_type') == entity_type)}
            for entity_type in types
        ],
        'combinations': combinations,
        'explanation': 'Heuristic exposure estimate based on remaining configured quasi-identifiers and detected links; not a formal anonymity guarantee.',
        'recommended_actions': actions,
    }
