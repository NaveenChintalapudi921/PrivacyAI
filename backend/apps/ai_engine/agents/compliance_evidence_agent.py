from pydantic import BaseModel


class ComplianceEvidenceInput(BaseModel):
    framework_code: str
    verification_status: str
    risk_score: int
    retention_status: str = 'ACTIVE'


class ComplianceEvidenceOutput(BaseModel):
    technical_evidence: dict
    legal_status: str = 'NOT_A_LEGAL_CERTIFICATION'


def run_compliance_evidence_agent(payload: ComplianceEvidenceInput) -> ComplianceEvidenceOutput:
    return ComplianceEvidenceOutput(
        technical_evidence={
            'framework_code': payload.framework_code,
            'verification_status': payload.verification_status,
            'risk_score': payload.risk_score,
            'retention_status': payload.retention_status,
        },
    )
