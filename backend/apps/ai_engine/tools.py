from typing import Any

from .services.detection import detect_sensitive_entities as _detect_sensitive_entities
from .services.protection import (
    build_pseudonymization_mapping as _build_pseudonymization_mapping,
    protect_text as _protect_text,
)
from .services.relationships import build_entity_relationships
from .services.risk import assess_privacy_risk


def detect_relationships(text: str, entity_type: str, start: int, end: int) -> list[str]:
    findings = [{
        'entity_type': entity_type,
        'start_position': start,
        'end_position': end,
        'finding_id': 'FINDING_001',
    }]
    return [
        item['relationship_type']
        for item in build_entity_relationships(text, findings)
    ]


def detect_sensitive_entities(text: str) -> list[dict[str, Any]]:
    findings = _detect_sensitive_entities(text)
    build_entity_relationships(text, findings)
    return findings


def calculate_risk(findings: list[dict[str, Any]]) -> dict[str, Any]:
    unique_relationships = {}
    for finding in findings:
        for relationship in finding.get('relationships', []):
            unique_relationships[relationship.get('relationship_id')] = relationship
    return assess_privacy_risk(findings, list(unique_relationships.values()))


def protect_text(
    text: str,
    findings: list[dict[str, Any]],
    policy_rules: dict[str, Any] | None = None,
) -> str:
    return _protect_text(text, findings, policy_rules)


def build_pseudonymization_mapping(
    text: str,
    findings: list[dict[str, Any]],
    policy_rules: dict[str, Any] | None = None,
) -> dict[str, str]:
    return _build_pseudonymization_mapping(text, findings, policy_rules)
