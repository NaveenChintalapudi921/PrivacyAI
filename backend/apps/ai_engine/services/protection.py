import re
from collections import Counter
from typing import Any


_ALLOWED_ACTIONS = {
    'full_redaction',
    'partial_mask',
    'pseudonymize',
    'generalize',
    'tokenize',
}
_MANDATORY_REDACTION = {
    'CREDENTIAL', 'GOVERNMENT_ID', 'CREDIT_CARD', 'BANK_ACCOUNT', 'TAX_IDENTIFIER',
    'PATIENT_ID', 'MEDICAL_RECORD_ID', 'SALARY', 'IFSC',
}


def _resolve_spans(text: str, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates = []
    for finding in findings:
        start = finding.get('start_position')
        end = finding.get('end_position')
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start or end > len(text):
            raise ValueError('FINDING_SPAN_INVALID')
        candidates.append(finding)
    candidates.sort(key=lambda item: (
        0 if item.get('entity_type') in _MANDATORY_REDACTION else 1,
        -(item['end_position'] - item['start_position']),
        -float(item.get('confidence', 0)),
        item['start_position'],
        str(item.get('entity_type', '')),
    ))
    selected = []
    for candidate in candidates:
        if any(
            candidate['start_position'] < current['end_position']
            and candidate['end_position'] > current['start_position']
            for current in selected
        ):
            continue
        selected.append(candidate)
    return sorted(selected, key=lambda item: (item['start_position'], item['end_position']))


def _action_for(finding: dict[str, Any], policy_rules: dict[str, Any]) -> str:
    entity_type = str(finding.get('entity_type', 'UNKNOWN')).upper()
    if entity_type in _MANDATORY_REDACTION:
        return 'full_redaction'
    entity_actions = policy_rules.get('entity_actions', {})
    sensitivity_actions = policy_rules.get('sensitivity_actions', {})
    action = entity_actions.get(entity_type) or sensitivity_actions.get(
        finding.get('sensitivity_category')
    ) or policy_rules.get('default_action') or finding.get('recommended_protection', 'pseudonymize')
    normalized = str(action).lower()
    return normalized if normalized in _ALLOWED_ACTIONS else 'pseudonymize'


def _mask_value(entity_type: str, value: str) -> str:
    if entity_type == 'EMAIL' and '@' in value:
        local, domain = value.rsplit('@', 1)
        return f'{local[:1]}***@{domain}'
    if entity_type == 'PHONE':
        digits = ''.join(char for char in value if char.isdigit())
        return f'***-***-{digits[-2:]}' if len(digits) >= 2 else '[MASKED]'
    if len(value) < 3:
        return '[MASKED]'
    return f'{value[0]}{"*" * min(8, len(value) - 2)}{value[-1]}'


def _generalized_value(entity_type: str) -> str:
    labels = {
        'DEPARTMENT': '[DEPARTMENT]',
        'PROJECT': '[PROJECT]',
        'ROLE': '[ROLE]',
        'DATE_OF_BIRTH': '[DATE_GENERALIZED]',
        'PHYSICAL_ADDRESS': '[LOCATION_GENERALIZED]',
    }
    return labels.get(entity_type, f'[{entity_type}_GENERALIZED]')


def apply_protection(
    text: str,
    findings: list[dict[str, Any]],
    policy_rules: dict[str, Any] | None = None,
) -> tuple[str, dict[str, str], list[dict[str, Any]]]:
    policy_rules = policy_rules or {}
    resolved = _resolve_spans(text, findings)
    counters: Counter[str] = Counter()
    replacements: dict[tuple[str, str], str] = {}
    mapping: dict[str, str] = {}
    manifest = []
    protected = text

    for finding in resolved:
        entity_type = str(finding.get('entity_type', 'UNKNOWN')).upper()
        start, end = finding['start_position'], finding['end_position']
        original = text[start:end]
        action = _action_for(finding, policy_rules)
        key = (entity_type, original.casefold())
        if key in replacements:
            replacement = replacements[key]
        elif action == 'full_redaction':
            replacement = '[REDACTED]'
        elif action == 'partial_mask':
            replacement = _mask_value(entity_type, original)
        elif action == 'generalize':
            replacement = _generalized_value(entity_type)
        else:
            counters[entity_type] += 1
            suffix = 'TOKEN' if action == 'tokenize' else ''
            replacement = f'[{entity_type}{("_" + suffix) if suffix else ""}_{counters[entity_type]:03d}]'
            replacements[key] = replacement
        mapping[f'{entity_type}:{original}'] = replacement
        manifest.append({
            'finding_id': finding.get('finding_id', ''),
            'entity_type': entity_type,
            'action': action,
            'replacement': replacement,
        })

    for finding, item in zip(reversed(resolved), reversed(manifest)):
        start, end = finding['start_position'], finding['end_position']
        protected = protected[:start] + item['replacement'] + protected[end:]
    return protected, mapping, manifest


def build_pseudonymization_mapping(
    text: str,
    findings: list[dict[str, Any]],
    policy_rules: dict[str, Any] | None = None,
) -> dict[str, str]:
    return apply_protection(text, findings, policy_rules)[1]


def protect_text(
    text: str,
    findings: list[dict[str, Any]],
    policy_rules: dict[str, Any] | None = None,
) -> str:
    return apply_protection(text, findings, policy_rules)[0]
