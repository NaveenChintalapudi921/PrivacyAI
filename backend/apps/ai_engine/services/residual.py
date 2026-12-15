import re


_SAFE_MARKER = re.compile(r'\[(?:[A-Z][A-Z0-9_]*_\d{3}|[A-Z][A-Z0-9_]*_GENERALIZED|REDACTED|MASKED|DEPARTMENT|ROLE|PROJECT)\]')
_IDENTIFIERS = (
    ('EMPLOYEE_ID', re.compile(r'(?<!\w)EMP[-_]?(?:[A-Z]+[-_])?\d{3,}(?!\w)', re.I)),
    ('TAX_IDENTIFIER', re.compile(r'(?<!\w)[A-Z]{5}\d{4}[A-Z](?!\w)', re.I)),
    ('IFSC', re.compile(r'(?<!\w)[A-Z]{4}0[A-Z0-9]{6}(?!\w)', re.I)),
    ('PHONE', re.compile(r'(?<!\d)\+91[ -]?[6-9]\d{4}[ -]?\d{5}(?!\d)')),
)
_LABELED = (
    ('BANK_ACCOUNT', re.compile(r'\b(?:bank[ \t]+)?account\b[^:\r\n]{0,40}:[ \t]*[0-9]{6,18}\b', re.I)),
    ('SALARY', re.compile(r'\b(?:salary|compensation|payroll|annual[ \t]+pay|monthly[ \t]+pay)\b[ \t]*:[ \t]*(?:(?:INR|Rs\.?)[ \t]*)?\d', re.I)),
    ('PHONE', re.compile(r'\b(?:phone|mobile|telephone|contact)\b[^:\r\n]{0,30}:[^\r\n]*\b[6-9]\d{9}\b', re.I)),
    ('DATE_OF_BIRTH', re.compile(r'\b(?:date[ \t]+of[ \t]+birth|dob)\b[ \t]*:[ \t]*\d{1,4}[-/.]\d{1,2}[-/.]\d{2,4}\b', re.I)),
    ('PHYSICAL_ADDRESS', re.compile(r'\b(?:residential[ \t]+|home[ \t]+)?address\b[ \t]*:[ \t,;]*[A-Za-z0-9]', re.I)),
    ('PERSON', re.compile(r'\b(?:employee|contact|name)\b[ \t]*:[ \t]*[A-Z][a-z]+[ \t]+[A-Z][a-z]+\b')),
)


def inspect_residual_types(text: str) -> set[str]:
    """Scan independently for high-risk structured values without returning them."""
    without_markers = _SAFE_MARKER.sub(lambda match: ' ' * len(match.group()), text)
    remaining = {
        entity for entity, pattern in _IDENTIFIERS
        if pattern.search(without_markers)
    }
    for line in without_markers.splitlines():
        remaining.update(entity for entity, pattern in _LABELED if pattern.search(line))
    return remaining
