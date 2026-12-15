from pydantic import BaseModel, Field
from ..tools import detect_sensitive_entities


class DetectionAgentInput(BaseModel):
    document_text: str = Field(min_length=1)


class DetectionAgentOutput(BaseModel):
    findings: list


def run_detection_agent(payload: DetectionAgentInput) -> DetectionAgentOutput:
    findings = detect_sensitive_entities(payload.document_text)
    return DetectionAgentOutput(findings=findings)
