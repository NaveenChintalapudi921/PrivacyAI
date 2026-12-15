from typing import Any


def answer_privacy_question(question: str, report: dict[str, Any] | None = None, analytics: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise ValueError('COPILOT_QUESTION_INVALID')
    normalized = question.casefold()
    if report:
        risk = int(report.get('risk_score', 0))
        band = str(report.get('risk_band') or report.get('risk_level', 'Unknown'))
        verification = str(report.get('verification_status', 'UNKNOWN'))
        contributors = report.get('risk_contributors', [])
        top = next((item for item in contributors if item.get('entity_type')), None)
        remaining = report.get('remaining_sensitive_entities', [])
        if 'remain' in normalized or 'residual' in normalized or 'verification' in normalized:
            response = (
                f'Verification status is {verification}. Remaining configured entity types: '
                f'{", ".join(sorted(set(map(str, remaining))) ) or "none detected"}. '
                f'Residual risk is {report.get("residual_risk_score", 0)}/100. '
                'This check is not proof of absolute anonymity.'
            )
        elif 'protect' in normalized or 'pseudonym' in normalized or 'why' in normalized:
            reason = top.get('explanation', 'No entity-specific risk contributor was recorded.') if top else 'No entity-specific risk contributor was recorded.'
            response = (
                f'The deterministic assessment scored this report {risk}/100 ({band}). '
                f'{reason} Protection methods: {", ".join(report.get("protection_methods", [])) or "none required"}.'
            )
        else:
            response = (
                f'This report has risk {risk}/100 ({band}) and verification status {verification}. '
                f'{len(report.get("findings", []))} findings were recorded. '
                'Review the risk contributors and verification checks before releasing the output.'
            )
    elif analytics:
        response = (
            f'The selected organization data contains {analytics.get("total_documents", 0)} documents and '
            f'{analytics.get("sensitive_entities", 0)} detected entities. '
            f'{analytics.get("policy_violations", 0)} policy violations and '
            f'{analytics.get("verification_failures", 0)} verification failures are recorded in this filtered view.'
        )
    else:
        response = 'Ask about a processed document report or select an organization analytics view for a deterministic explanation.'
    return {
        'response': response,
        'mode': 'DETERMINISTIC',
        'provider': 'none',
        'raw_document_transmitted': False,
        'sensitive_values_in_prompt': False,
    }
