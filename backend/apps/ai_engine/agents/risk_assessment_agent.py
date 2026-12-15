from pydantic import BaseModel
from ..schemas import RiskAssessment
from ..tools import calculate_risk


class RiskAgentInput(BaseModel):
    findings: list


class RiskAgentOutput(BaseModel):
    assessment: RiskAssessment


def run_risk_agent(payload: RiskAgentInput) -> RiskAgentOutput:
    assessment = RiskAssessment.model_validate(calculate_risk(payload.findings))
    return RiskAgentOutput(assessment=assessment)
