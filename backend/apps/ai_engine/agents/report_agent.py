from pydantic import BaseModel
from datetime import datetime, timezone


class ReportAgentInput(BaseModel):
    document_id: str
    job_id: str
    findings: list
    risk_assessment: dict
    protection_plan: dict
    verification: dict


class ReportAgentOutput(BaseModel):
    report: dict


def run_report_agent(payload: ReportAgentInput) -> ReportAgentOutput:
    report = {
        'document_id': payload.document_id,
        'job_id': payload.job_id,
        'total_detected_entities': len(payload.findings),
        'entity_summary': {
            kind: sum(1 for item in payload.findings if item.get('entity_type') == kind)
            for kind in {item.get('entity_type') for item in payload.findings}
        },
        'risk_score': payload.risk_assessment['risk_score'],
        'risk_level': payload.risk_assessment['risk_level'],
        'protection_methods': [payload.protection_plan['protection_method']],
        'verification_status': 'PASSED' if payload.verification['verification_passed'] else 'REVIEW_REQUIRED',
        'remaining_sensitive_entities': payload.verification['remaining_sensitive_entities'],
        'recommendations': payload.risk_assessment['recommended_actions'],
        'processing_summary': 'Deterministic privacy processing completed.',
        'created_at': datetime.now(timezone.utc).isoformat(),
    }
    return ReportAgentOutput(report=report)
