from typing import Any


_ALLOWED_KEYS = {
    'require_local_only',
    'high_risk_threshold',
    'block_failed_verification',
    'blocked_entity_types',
    'blocked_sensitivity_categories',
    'min_entity_confidence',
    'max_residual_risk_score',
    'allowed_privacy_modes',
    'allowed_document_types',
    'allowed_user_roles',
    'entity_actions',
    'sensitivity_actions',
    'default_action',
    'require_human_review',
    'require_separation_of_duties',
}
_ACTIONS = {'full_redaction', 'partial_mask', 'pseudonymize', 'generalize', 'tokenize'}
_ACTION_RESTRICTIVENESS = {
    'partial_mask': 0,
    'pseudonymize': 1,
    'tokenize': 1,
    'generalize': 2,
    'full_redaction': 3,
}
_PRIVACY_MODES = {'LOCAL_ONLY', 'SANITIZED_CLOUD'}
_DOCUMENT_TYPES = {'TXT', 'PDF', 'DOCX', 'CSV'}


def validate_policy_rules(rules: Any) -> dict[str, Any]:
    if not isinstance(rules, dict) or set(rules) - _ALLOWED_KEYS:
        raise ValueError('POLICY_RULES_INVALID')
    normalized = dict(rules)
    for key in (
        'require_local_only',
        'block_failed_verification',
        'require_human_review',
        'require_separation_of_duties',
    ):
        if key in normalized and not isinstance(normalized[key], bool):
            raise ValueError('POLICY_RULES_INVALID')
    for key in ('high_risk_threshold', 'max_residual_risk_score'):
        if key in normalized:
            value = normalized[key]
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100:
                raise ValueError('POLICY_RULES_INVALID')
    if 'min_entity_confidence' in normalized:
        value = normalized['min_entity_confidence']
        if not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError('POLICY_RULES_INVALID')
    for key in ('blocked_entity_types', 'blocked_sensitivity_categories', 'allowed_privacy_modes', 'allowed_document_types', 'allowed_user_roles'):
        if key in normalized and (
            not isinstance(normalized[key], list)
            or any(not isinstance(item, str) or not item or len(item) > 64 for item in normalized[key])
        ):
            raise ValueError('POLICY_RULES_INVALID')
        if key in normalized:
            if key == 'blocked_sensitivity_categories':
                normalized[key] = sorted({item.lower() for item in normalized[key]})
            else:
                normalized[key] = sorted({item.upper() for item in normalized[key]})
    if 'allowed_privacy_modes' in normalized and not set(normalized['allowed_privacy_modes']) <= _PRIVACY_MODES:
        raise ValueError('POLICY_RULES_INVALID')
    if 'allowed_document_types' in normalized and not set(normalized['allowed_document_types']) <= _DOCUMENT_TYPES:
        raise ValueError('POLICY_RULES_INVALID')
    for key in ('entity_actions', 'sensitivity_actions'):
        value = normalized.get(key, {})
        if not isinstance(value, dict) or any(
            not isinstance(name, str) or not isinstance(action, str) or action.lower() not in _ACTIONS
            for name, action in value.items()
        ):
            raise ValueError('POLICY_RULES_INVALID')
        normalized[key] = {
            (name.lower() if key == 'sensitivity_actions' else name.upper()): action.lower()
            for name, action in value.items()
        }
    if 'default_action' in normalized:
        action = str(normalized['default_action']).lower()
        if action not in _ACTIONS:
            raise ValueError('POLICY_RULES_INVALID')
        normalized['default_action'] = action
    return normalized


def find_policy_conflicts(rules: dict[str, Any]) -> list[dict[str, str]]:
    conflicts = []
    allowed_modes = set(rules.get('allowed_privacy_modes', []))
    if (
        rules.get('require_local_only')
        and 'allowed_privacy_modes' in rules
        and 'LOCAL_ONLY' not in allowed_modes
    ):
        conflicts.append({
            'code': 'LOCAL_ONLY_MODE_CONFLICT',
            'explanation': 'The policy requires local-only processing but excludes LOCAL_ONLY from allowed modes.',
        })
    if rules.get('block_failed_verification') is False and rules.get('require_human_review') is False:
        conflicts.append({
            'code': 'UNVERIFIED_RELEASE_POLICY_CONFLICT',
            'explanation': 'The policy permits failed verification without requiring human review.',
        })
    return conflicts


def evaluate_policy_rules(rules: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    normalized_rules = validate_policy_rules(rules)
    conflicts = find_policy_conflicts(normalized_rules)
    violations = []
    explanations = []
    risk_score = int(snapshot.get('risk_score', 0))
    residual_score = int(snapshot.get('residual_risk_score', 0))
    entities = {str(item).upper() for item in snapshot.get('entity_types', [])}
    categories = {str(item).lower() for item in snapshot.get('sensitivity_categories', [])}
    privacy_mode = str(snapshot.get('privacy_mode', 'LOCAL_ONLY')).upper()
    verification_status = str(snapshot.get('verification_status', 'PENDING')).upper()
    if normalized_rules.get('high_risk_threshold') is not None and risk_score >= normalized_rules['high_risk_threshold']:
        violations.append('HIGH_RISK_REQUIRES_REVIEW')
        explanations.append('The risk score meets or exceeds the policy threshold.')
    if normalized_rules.get('require_local_only') and privacy_mode != 'LOCAL_ONLY':
        violations.append('LOCAL_ONLY_REQUIRED')
        explanations.append('The policy requires local-only processing.')
    if (
        'allowed_privacy_modes' in normalized_rules
        and privacy_mode not in normalized_rules['allowed_privacy_modes']
    ):
        violations.append('PRIVACY_MODE_NOT_ALLOWED')
    if normalized_rules.get('block_failed_verification') and verification_status != 'PASSED':
        violations.append('VERIFICATION_REQUIRED')
        explanations.append('The policy blocks output that has not passed verification.')
    if normalized_rules.get('require_human_review'):
        violations.append('HUMAN_REVIEW_REQUIRED')
        explanations.append('The policy requires human approval before output can be released.')
    if normalized_rules.get('max_residual_risk_score') is not None and residual_score > normalized_rules['max_residual_risk_score']:
        violations.append('RESIDUAL_RISK_TOO_HIGH')
        explanations.append('Residual risk exceeds the configured maximum.')
    minimum_confidence = normalized_rules.get('min_entity_confidence')
    if minimum_confidence is not None and any(
        float(confidence) < minimum_confidence
        for confidence in snapshot.get('entity_confidences', [])
    ):
        violations.append('LOW_CONFIDENCE_FINDING_REQUIRES_REVIEW')
        explanations.append('One or more findings fall below the configured confidence threshold.')
    blocked_entities = entities & set(normalized_rules.get('blocked_entity_types', []))
    if blocked_entities:
        violations.append('BLOCKED_ENTITY_TYPE_PRESENT')
        explanations.append('One or more policy-blocked entity types were detected.')
    blocked_categories = categories & set(normalized_rules.get('blocked_sensitivity_categories', []))
    if blocked_categories:
        violations.append('BLOCKED_SENSITIVITY_CATEGORY_PRESENT')
        explanations.append('One or more policy-blocked sensitivity categories were detected.')
    if (
        'allowed_document_types' in normalized_rules
        and snapshot.get('document_type') not in normalized_rules['allowed_document_types']
    ):
        violations.append('DOCUMENT_TYPE_NOT_ALLOWED')
    if (
        'allowed_user_roles' in normalized_rules
        and snapshot.get('user_role') not in normalized_rules['allowed_user_roles']
    ):
        violations.append('USER_ROLE_NOT_ALLOWED')
    if conflicts:
        violations.extend(item['code'] for item in conflicts)
        explanations.extend(item['explanation'] for item in conflicts)
    violations = list(dict.fromkeys(violations))
    return {
        'result': 'VIOLATION' if violations else 'COMPLIANT',
        'violations': violations,
        'explanations': explanations or ['The supplied snapshot satisfies the configured policy rules.'],
        'conflicts': conflicts,
        'recommended_actions': (
            ['Review the policy conflict or violation before releasing output.']
            if violations else ['Continue processing; verify the protected output before release.']
        ),
    }


def merge_policy_rules(rulesets: list[dict[str, Any]]) -> dict[str, Any]:
    if not rulesets:
        return {}
    merged: dict[str, Any] = {}
    for rules in rulesets:
        normalized = validate_policy_rules(rules or {})
        for key in (
            'require_local_only',
            'block_failed_verification',
            'require_human_review',
            'require_separation_of_duties',
        ):
            if normalized.get(key):
                merged[key] = True
        for key in ('high_risk_threshold', 'max_residual_risk_score'):
            if key in normalized:
                merged[key] = min(merged.get(key, normalized[key]), normalized[key])
        for key in ('blocked_entity_types', 'blocked_sensitivity_categories'):
            if key in normalized:
                merged[key] = sorted(set(merged.get(key, [])) | set(normalized[key]))
        for key in ('allowed_privacy_modes', 'allowed_document_types', 'allowed_user_roles'):
            if key in normalized:
                merged[key] = sorted(set(merged[key]) & set(normalized[key])) if key in merged else normalized[key]
        for key in ('entity_actions', 'sensitivity_actions'):
            if key in normalized:
                current = merged.setdefault(key, {})
                for name, action in normalized[key].items():
                    if (
                        name not in current
                        or _ACTION_RESTRICTIVENESS[action] > _ACTION_RESTRICTIVENESS[current[name]]
                    ):
                        current[name] = action
        if 'min_entity_confidence' in normalized:
            merged['min_entity_confidence'] = max(
                merged.get('min_entity_confidence', normalized['min_entity_confidence']),
                normalized['min_entity_confidence'],
            )
        if 'default_action' in normalized:
            action = normalized['default_action']
            current_action = merged.get('default_action')
            if (
                current_action is None
                or _ACTION_RESTRICTIVENESS[action] > _ACTION_RESTRICTIVENESS[current_action]
            ):
                merged['default_action'] = action
    return merged
