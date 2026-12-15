import re
from typing import Any


_PERSON_TYPES = {'PERSON'}


def _sentences(text: str) -> list[tuple[int, int]]:
    spans = []
    start = 0
    for match in re.finditer(r'[.!?;\n]+', text):
        end = match.end()
        if text[start:end].strip():
            spans.append((start, end))
        start = end
    if text[start:].strip():
        spans.append((start, len(text)))
    return spans


def _sentence_for(span: tuple[int, int], sentences: list[tuple[int, int]]) -> tuple[int, int]:
    for sentence in sentences:
        if sentence[0] <= span[0] < sentence[1]:
            return sentence
    return span


def _paragraph_for(position: int, text: str) -> tuple[int, int]:
    start = text.rfind('\n\n', 0, position)
    end = text.find('\n\n', position)
    return (start + 2 if start >= 0 else 0, end if end >= 0 else len(text))


def build_entity_relationships(text: str, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sentences = _sentences(text)
    people = [item for item in findings if item.get('entity_type') in _PERSON_TYPES]
    relationships = []
    for person in people:
        person_value = text[person['start_position']:person['end_position']]
        first_name = re.split(r'\s+', person_value.strip())[0].casefold()
        person_sentence = _sentence_for((person['start_position'], person['end_position']), sentences)
        person_paragraph = _paragraph_for(person['start_position'], text)
        paragraph_people = [
            item for item in people
            if _paragraph_for(item['start_position'], text) == person_paragraph
        ]
        for target in findings:
            if target is person or target.get('entity_type') in _PERSON_TYPES:
                continue
            target_sentence = _sentence_for((target['start_position'], target['end_position']), sentences)
            target_paragraph = _paragraph_for(target['start_position'], text)
            sentence_text = text[target_sentence[0]:target_sentence[1]].casefold()
            has_name_reference = (
                person_value.casefold() in sentence_text
                or re.search(rf'\b{re.escape(first_name)}(?:[’\']s)?\b', sentence_text) is not None
            )
            same_sentence = person_sentence == target_sentence
            same_paragraph = person_paragraph == target_paragraph
            if not (same_sentence or has_name_reference or (same_paragraph and len(paragraph_people) == 1)):
                continue

            if same_sentence:
                confidence = 0.92
                evidence = ['same sentence', 'co-occurring detected entities']
                inferred = False
            elif has_name_reference:
                confidence = 0.86
                evidence = ['explicit name reference in entity sentence']
                inferred = False
            else:
                confidence = 0.58
                evidence = ['same paragraph', 'single detected person in paragraph']
                inferred = True
            relation_type = {
                'EMAIL': 'PERSON_HAS_EMAIL',
                'PHONE': 'PERSON_HAS_PHONE',
                'EMPLOYEE_ID': 'PERSON_HAS_EMPLOYEE_ID',
                'SALARY': 'PERSON_HAS_SALARY',
                'BANK_ACCOUNT': 'PERSON_HAS_BANK_ACCOUNT',
                'TAX_IDENTIFIER': 'PERSON_HAS_TAX_IDENTIFIER',
                'PHYSICAL_ADDRESS': 'PERSON_HAS_ADDRESS',
                'DEPARTMENT': 'PERSON_ASSOCIATED_WITH_DEPARTMENT',
                'PROJECT': 'PERSON_ASSOCIATED_WITH_PROJECT',
                'ROLE': 'PERSON_HAS_ROLE',
                'PATIENT_ID': 'PERSON_HAS_PATIENT_ID',
                'MEDICAL_RECORD_ID': 'PERSON_HAS_MEDICAL_RECORD',
            }.get(target.get('entity_type'), 'PERSON_ASSOCIATED_WITH_SENSITIVE_ENTITY')
            relationships.append({
                'relationship_id': f'RELATIONSHIP_{len(relationships) + 1:03d}',
                'source_finding_id': person.get('finding_id', ''),
                'target_finding_id': target.get('finding_id', ''),
                'relationship_type': relation_type,
                'confidence': confidence,
                'evidence': evidence,
                'inferred': inferred,
                'explanation': (
                    'Association inferred from co-location with a single detected person; '
                    'treat as uncertain.' if inferred
                    else 'Association supported by an explicit name reference or same-sentence evidence.'
                ),
            })

    by_id: dict[str, list[dict[str, Any]]] = {}
    for relationship in relationships:
        by_id.setdefault(relationship['source_finding_id'], []).append(relationship)
        by_id.setdefault(relationship['target_finding_id'], []).append(relationship)
    for finding in findings:
        finding['relationships'] = by_id.get(finding.get('finding_id', ''), [])
    return relationships
