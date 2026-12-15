from pydantic import BaseModel, Field


class PolicyEvaluationInput(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    privacy_mode: str
    verification_status: str
    rules: dict


class PolicyEvaluationOutput(BaseModel):
    compliant: bool
    violations: list[str]
    policy_version: int = 1


def run_policy_evaluation_agent(payload: PolicyEvaluationInput) -> PolicyEvaluationOutput:
    violations = []
    if payload.risk_score >= payload.rules.get('high_risk_threshold', 75):
        violations.append('HIGH_RISK_REQUIRES_REVIEW')
    if payload.rules.get('require_local_only') and payload.privacy_mode != 'LOCAL_ONLY':
        violations.append('LOCAL_ONLY_REQUIRED')
    if payload.rules.get('block_failed_verification') and payload.verification_status != 'PASSED':
        violations.append('VERIFICATION_REQUIRED')
    return PolicyEvaluationOutput(
        compliant=not violations,
        violations=violations,
    )
