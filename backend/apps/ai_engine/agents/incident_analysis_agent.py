from pydantic import BaseModel


class IncidentAnalysisInput(BaseModel):
    verification_status: str
    risk_score: int
    policy_violations: list[str] = []


class IncidentAnalysisOutput(BaseModel):
    severity: str
    recommended_status: str
    summary: str


def run_incident_analysis_agent(payload: IncidentAnalysisInput) -> IncidentAnalysisOutput:
    if payload.risk_score >= 75 or payload.verification_status != 'PASSED':
        severity = 'CRITICAL' if payload.risk_score >= 90 else 'HIGH'
    elif payload.policy_violations:
        severity = 'MEDIUM'
    else:
        severity = 'LOW'
    return IncidentAnalysisOutput(
        severity=severity,
        recommended_status='OPEN',
        summary='Deterministic incident classification based on verified technical signals.',
    )
