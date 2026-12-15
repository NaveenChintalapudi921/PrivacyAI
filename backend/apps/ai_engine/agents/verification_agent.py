from pydantic import BaseModel
from ..schemas import VerificationResult
from ..tools import detect_sensitive_entities


class VerificationAgentInput(BaseModel):
    protected_text: str


class VerificationAgentOutput(BaseModel):
    result: VerificationResult


def run_verification_agent(payload: VerificationAgentInput) -> VerificationAgentOutput:
    remaining = detect_sensitive_entities(payload.protected_text)
    passed = not remaining
    result = VerificationResult(
        verification_passed=passed,
        remaining_sensitive_entities=sorted({item['entity_type'] for item in remaining}),
        verification_score=100 if passed else max(0, 100 - len(remaining) * 25),
        warnings=[] if passed else ['Remaining configured sensitive entities require review'],
        verification_method='Independent second-pass local scan',
    )
    return VerificationAgentOutput(result=result)
