import logging
import re
import unicodedata
from functools import lru_cache
from typing import Any

from django.conf import settings


logger = logging.getLogger(__name__)

SENSITIVITY_CATEGORIES = {
    'PERSON': 'personal',
    'EMAIL': 'personal',
    'PHONE': 'personal',
    'PHYSICAL_ADDRESS': 'personal',
    'DATE_OF_BIRTH': 'personal',
    'GOVERNMENT_ID': 'personal',
    'ACCOUNT_IDENTIFIER': 'personal',
    'USERNAME': 'personal',
    'CREDIT_CARD': 'financial',
    'BANK_ACCOUNT': 'financial',
    'TAX_IDENTIFIER': 'financial',
    'IFSC': 'financial',
    'SALARY': 'financial',
    'PATIENT_ID': 'health',
    'MEDICAL_RECORD_ID': 'health',
    'CREDENTIAL': 'credential',
    'EMPLOYEE_ID': 'enterprise',
    'DEPARTMENT': 'quasi_identifier',
    'PROJECT': 'enterprise',
    'ROLE': 'quasi_identifier',
}

_PATTERNS: tuple[tuple[str, re.Pattern[str], int, float, str, str], ...] = (
    ('EMAIL', re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'), 0, 0.99, 'personal', 'pseudonymize'),
    ('PHONE', re.compile(r'(?<!\w)\+91[ -]?[6-9]\d{4}[ -]?\d{5}(?!\d)'), 0, 0.97, 'personal', 'pseudonymize'),
    ('PHONE', re.compile(r'(?<!\d)(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\d)'), 0, 0.96, 'personal', 'pseudonymize'),
    ('CREDIT_CARD', re.compile(r'(?<!\d)(?:\d[ -]*?){13,19}(?!\d)'), 0, 0.99, 'financial', 'full_redaction'),
    ('PHYSICAL_ADDRESS', re.compile(r'\b\d{1,5}\s+[A-Za-z0-9][A-Za-z0-9 .-]*(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd)\b', re.I), 0, 0.91, 'personal', 'pseudonymize'),
    ('PHYSICAL_ADDRESS', re.compile(r'\b(?:residential[ \t]+|home[ \t]+)?address[ \t]*:[ \t]*(?:\[[A-Z][A-Z0-9_]*\][ \t]*[,;][ \t]*)?([^\r\n]+)', re.I), 1, 0.93, 'personal', 'pseudonymize'),
    ('DATE_OF_BIRTH', re.compile(r'\b(?:\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b'), 0, 0.86, 'personal', 'pseudonymize'),
    ('GOVERNMENT_ID', re.compile(r'\b\d{3}-\d{2}-\d{4}\b'), 0, 0.99, 'personal', 'full_redaction'),
    ('EMPLOYEE_ID', re.compile(r'\bEMP[-_]?(?:[A-Z]+[-_])?\d{3,}\b', re.I), 0, 0.96, 'enterprise', 'pseudonymize'),
    ('MEDICAL_RECORD_ID', re.compile(r'\bMRN\s*[:#-]?\s*([A-Z0-9-]{4,})\b', re.I), 1, 0.96, 'health', 'full_redaction'),
    ('PATIENT_ID', re.compile(r'\b(?:patient|member)\s+id\s*[:#=]?\s*([A-Z0-9-]{4,})\b', re.I), 1, 0.92, 'health', 'full_redaction'),
    ('BANK_ACCOUNT', re.compile(r'\b(?:bank\s+)?account(?:\s+number)?\s*[:#=]?\s*(\d{6,17})\b', re.I), 1, 0.94, 'financial', 'full_redaction'),
    ('BANK_ACCOUNT', re.compile(r'\b(?:bank[ \t]+)?account(?:[ \t]+(?:number|no|test|value|identifier))*[ \t]*[:#=][ \t]*(\d{6,18})\b', re.I), 1, 0.97, 'financial', 'full_redaction'),
    ('TAX_IDENTIFIER', re.compile(r'\b[A-Z]{5}\d{4}[A-Z]\b', re.I), 0, 0.96, 'financial', 'full_redaction'),
    ('IFSC', re.compile(r'\b[A-Z]{4}0[A-Z0-9]{6}\b', re.I), 0, 0.95, 'financial', 'full_redaction'),
    ('SALARY', re.compile(r'\b(?:salary|compensation|payroll|annual[ \t]+pay|monthly[ \t]+pay)[ \t]*[:=][ \t]*(?:(?:INR|Rs\.?)[ \t]*)?([0-9][0-9,]*(?:\.\d{1,2})?)\b', re.I), 1, 0.94, 'financial', 'full_redaction'),
    ('TAX_IDENTIFIER', re.compile(r'\b(?:tax\s+id|ein)\s*[:#=]?\s*([0-9-]{8,12})\b', re.I), 1, 0.94, 'financial', 'full_redaction'),
    ('CREDENTIAL', re.compile(r'\b(?:api[_ -]?key|secret|access[_ -]?token|password)\b\s*[:=]\s*[\'"]?([A-Za-z0-9._~+/-]{8,})', re.I), 1, 0.99, 'credential', 'full_redaction'),
    ('CREDENTIAL', re.compile(r'\bAKIA[0-9A-Z]{16}\b'), 0, 0.99, 'credential', 'full_redaction'),
    ('PERSON', re.compile(r'\b(?i:full[ \t]+name|patient|employee|contact|name)[ \t]*[:=][ \t]*([A-Z][\w’\'-]*(?:[ \t]+[A-Z][\w’\'-]*){0,2})'), 1, 0.91, 'personal', 'pseudonymize'),
    ('PERSON', re.compile(r'\b([A-Z][a-z][\w’\'-]*\s+[A-Z][a-z][\w’\'-]*)\s+(?:works|is|lives|was|has)\b'), 1, 0.82, 'personal', 'pseudonymize'),
    ('DEPARTMENT', re.compile(r'\b([A-Z][A-Za-z&-]*(?:\s+[A-Z][A-Za-z&-]*){0,2}\s+Department)\b'), 1, 0.83, 'quasi_identifier', 'generalize'),
    ('PROJECT', re.compile(r'\bProject\s+[A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*)?\b'), 0, 0.88, 'enterprise', 'pseudonymize'),
    ('ROLE', re.compile(r'\b(?:job\s+title|role)\s*[:=]\s*([A-Z][A-Za-z/& -]{1,48})'), 1, 0.76, 'quasi_identifier', 'generalize'),
    ('USERNAME', re.compile(r'\b(?:username|user\s+id)\s*[:=]\s*([A-Za-z0-9_.-]{3,64})\b', re.I), 1, 0.88, 'personal', 'pseudonymize'),
)

_PRESIDIO_IGNORED = {
    'URL', 'UK_NHS', 'US_BANK_NUMBER', 'US_DRIVER_LICENSE', 'IN_PAN', 'IP_ADDRESS',
}
_PRIORITY = {
    'CREDENTIAL': 0, 'GOVERNMENT_ID': 0, 'CREDIT_CARD': 0, 'BANK_ACCOUNT': 0,
    'TAX_IDENTIFIER': 0, 'IFSC': 0, 'SALARY': 0, 'PATIENT_ID': 0, 'MEDICAL_RECORD_ID': 0,
    'PERSON': 1, 'EMAIL': 1, 'PHONE': 1, 'PHYSICAL_ADDRESS': 1,
    'DATE_OF_BIRTH': 1, 'ACCOUNT_IDENTIFIER': 1, 'USERNAME': 1,
    'EMPLOYEE_ID': 2, 'DEPARTMENT': 1, 'PROJECT': 1, 'ROLE': 3,
}
_PLACEHOLDER = re.compile(r'\[(?:[A-Z][A-Z0-9_]*_\d{3}|[A-Z][A-Z0-9_]*_GENERALIZED|REDACTED|MASKED|DEPARTMENT|ROLE|PROJECT)\]')


def _luhn_valid(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


@lru_cache(maxsize=1)
def _presidio_analyzer():
    try:
        from presidio_analyzer import AnalyzerEngine
    except ImportError as exc:
        logger.warning('Presidio unavailable; deterministic recognizers remain active (%s)', type(exc).__name__)
        return None
    try:
        return AnalyzerEngine()
    except (OSError, RuntimeError, ValueError) as exc:
        logger.warning('Presidio initialization failed; deterministic recognizers remain active (%s)', type(exc).__name__)
        return None


def _category(entity_type: str, supplied: str | None = None) -> str:
    return supplied or SENSITIVITY_CATEGORIES.get(entity_type, 'personal')


def _candidate(
    text: str,
    entity_type: str,
    start: int,
    end: int,
    confidence: float,
    source: str,
    category: str | None = None,
    action: str | None = None,
    explanation: str | None = None,
) -> dict[str, Any] | None:
    if start < 0 or end <= start or end > len(text):
        return None
    value = text[start:end]
    if not value.strip() or _PLACEHOLDER.fullmatch(value):
        return None
    if entity_type == 'CREDIT_CARD' and not _luhn_valid(value):
        return None
    normalized_type = {
        'EMAIL_ADDRESS': 'EMAIL',
        'PHONE_NUMBER': 'PHONE',
    }.get(entity_type.upper(), entity_type.upper())
    if normalized_type == 'PHONE' and value.isdigit() and len(value) == 10:
        line_start = text.rfind('\n', 0, start) + 1
        line_end = text.find('\n', end)
        line = text[line_start:line_end if line_end >= 0 else len(text)]
        if not re.search(r'\b(?:phone|mobile|telephone|contact|tel)\b', line, re.I):
            return None
    return {
        'entity_type': normalized_type,
        'start_position': start,
        'end_position': end,
        'confidence': round(max(0.0, min(1.0, confidence)), 3),
        'confidence_class': 'CONFIRMED' if confidence >= 0.85 else 'PROBABLE' if confidence >= 0.7 else 'UNCERTAIN',
        'detection_source': source,
        'detection_method': source,
        'sensitivity_category': _category(normalized_type, category),
        'entity_normalization': unicodedata.normalize('NFKC', normalized_type).casefold(),
        'sensitivity_level': 'High' if confidence >= 0.85 else 'Medium' if confidence >= 0.7 else 'Low',
        'risk_level': 'High' if confidence >= 0.85 else 'Medium' if confidence >= 0.7 else 'Low',
        'explanation': explanation or f'{normalized_type.replace("_", " ").title()} matched a configured local recognizer.',
        'recommended_protection': action or ('full_redaction' if normalized_type in {'CREDENTIAL', 'GOVERNMENT_ID', 'CREDIT_CARD', 'BANK_ACCOUNT', 'TAX_IDENTIFIER'} else 'pseudonymize'),
        'relationships': [],
        'detected_text_or_safe_reference': '',
        '_priority': _PRIORITY.get(normalized_type, 2),
    }


def _custom_candidates(text: str) -> list[dict[str, Any]]:
    configured = getattr(settings, 'AI_CUSTOM_RECOGNIZERS', [])
    if not isinstance(configured, (list, tuple)):
        raise ValueError('AI_CUSTOM_RECOGNIZERS_INVALID')
    candidates = []
    for item in configured:
        if not isinstance(item, dict):
            raise ValueError('AI_CUSTOM_RECOGNIZER_INVALID')
        entity_type = str(item.get('entity_type', '')).upper()
        pattern_text = str(item.get('pattern', ''))
        if not re.fullmatch(r'[A-Z][A-Z0-9_]{1,63}', entity_type) or not pattern_text or len(pattern_text) > 256:
            raise ValueError('AI_CUSTOM_RECOGNIZER_INVALID')
        category = str(item.get('sensitivity_category', 'personal'))
        if category not in {'personal', 'financial', 'health', 'credential', 'enterprise', 'quasi_identifier'}:
            raise ValueError('AI_CUSTOM_RECOGNIZER_INVALID')
        confidence = float(item.get('confidence', 0.8))
        if not 0 <= confidence <= 1:
            raise ValueError('AI_CUSTOM_RECOGNIZER_INVALID')
        pattern = re.compile(pattern_text)
        for match in pattern.finditer(text):
            start, end = match.span(1) if match.lastindex else match.span()
            candidate = _candidate(
                text, entity_type, start, end, confidence, 'custom_regex',
                category, str(item.get('recommended_protection', 'pseudonymize')),
                'Matched an administrator-configured local recognizer.',
            )
            if candidate:
                candidates.append(candidate)
    return candidates


def detect_sensitive_entities(text: str) -> list[dict[str, Any]]:
    if not isinstance(text, str):
        raise TypeError('DOCUMENT_TEXT_INVALID')
    candidates: list[dict[str, Any]] = []
    analyzer = _presidio_analyzer()
    if analyzer is not None:
        # Preserve offsets without letting generated redaction labels influence NER.
        analyzer_text = _PLACEHOLDER.sub(lambda match: ' ' * len(match.group()), text)
        analyzer_text = analyzer_text.replace('[REDACTED]', ' ' * len('[REDACTED]'))
        for item in analyzer.analyze(text=analyzer_text, language='en'):
            if item.score < 0.5 or item.entity_type in _PRESIDIO_IGNORED:
                continue
            candidate = _candidate(
                text,
                item.entity_type,
                item.start,
                item.end,
                float(item.score),
                'presidio',
                explanation='Detected by local Presidio analysis.',
            )
            if candidate:
                candidates.append(candidate)

    for entity_type, pattern, group, confidence, category, action in _PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span(group) if group else match.span()
            candidate = _candidate(text, entity_type, start, end, confidence, 'deterministic_regex', category, action)
            if candidate:
                candidates.append(candidate)
    candidates.extend(_custom_candidates(text))

    placeholder_spans = [match.span() for match in _PLACEHOLDER.finditer(text)]
    candidates = [
        item for item in candidates
        if not any(item['start_position'] < end and item['end_position'] > start for start, end in placeholder_spans)
    ]

    candidates.sort(key=lambda item: (
        item['_priority'],
        -(item['end_position'] - item['start_position']),
        -item['confidence'],
        item['start_position'],
        item['entity_type'],
    ))
    selected: list[dict[str, Any]] = []
    for candidate in candidates:
        if any(
            candidate['start_position'] < current['end_position']
            and candidate['end_position'] > current['start_position']
            for current in selected
        ):
            continue
        selected.append(candidate)

    for item in list(selected):
        value = text[item['start_position']:item['end_position']]
        if len(value.strip()) < 4:
            continue
        pattern = re.compile(
            (r'(?<!\w)' if value[0].isalnum() else '')
            + re.escape(value)
            + (r'(?!\w)' if value[-1].isalnum() else ''),
            re.I,
        )
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(start < current['end_position'] and end > current['start_position'] for current in selected):
                continue
            duplicate = dict(item)
            duplicate['start_position'], duplicate['end_position'] = start, end
            selected.append(duplicate)

    selected.sort(key=lambda item: (item['start_position'], item['end_position'], item['entity_type']))
    counters: dict[str, int] = {}
    for index, item in enumerate(selected, start=1):
        counters[item['entity_type']] = counters.get(item['entity_type'], 0) + 1
        item['finding_id'] = f'FINDING_{index:03d}'
        item['detected_text_or_safe_reference'] = f'[{item["entity_type"]}_{counters[item["entity_type"]]:03d}]'
        item.pop('_priority', None)
    return selected
