from pydantic import BaseModel
from ..schemas import ProtectionPlan


class ProtectionAgentInput(BaseModel):
    findings: list


class ProtectionAgentOutput(BaseModel):
    plan: ProtectionPlan


def run_protection_agent(payload: ProtectionAgentInput) -> ProtectionAgentOutput:
    plan = ProtectionPlan(
        protection_method='Deterministic masking',
        target_entities=sorted({finding.get('entity_type', '') for finding in payload.findings}),
        replacement_strategy='Consistent placeholders scoped to one document',
        preservation_requirements=['Preserve document structure', 'Keep non-sensitive text'],
        justification='Deterministic tool selected instead of unrestricted LLM output.',
    )
    return ProtectionAgentOutput(plan=plan)
