from enum import Enum
from typing import Any, List
from pydantic import BaseModel, Field


class RiskLevel(str, Enum):
    LOW = 'Low'
    MODERATE = 'Moderate'
    HIGH = 'High'
    CRITICAL = 'Critical'


class DetectionFinding(BaseModel):
    entity_type: str
    detected_text_or_safe_reference: str
    start_position: int = Field(ge=0)
    end_position: int = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    detection_source: str
    sensitivity_level: str
    explanation: str
    risk_level: str = 'Medium'
    recommended_protection: str = 'mask'
    relationships: List[dict[str, Any]] = Field(default_factory=list)
    finding_id: str = ''
    detection_method: str = ''
    sensitivity_category: str = 'personal'
    confidence_class: str = 'PROBABLE'
    entity_normalization: str = ''


class RiskAssessment(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_level: RiskLevel
    risk_band: str = 'LOW'
    identified_risks: List[str]
    contextual_risk: str
    reidentification_risk: str
    reasoning: str
    recommended_actions: List[str]
    risk_contributors: List[dict[str, Any]] = Field(default_factory=list)
    score_components: dict[str, Any] = Field(default_factory=dict)
    reidentification: dict[str, Any] = Field(default_factory=dict)


class ProtectionPlan(BaseModel):
    protection_method: str
    target_entities: List[str]
    replacement_strategy: str
    preservation_requirements: List[str]
    justification: str


class VerificationResult(BaseModel):
    verification_passed: bool
    remaining_sensitive_entities: List[str]
    verification_score: int = Field(ge=0, le=100)
    warnings: List[str]
    verification_method: str
    verification_explanation: str = ''
    failed_checks: List[str] = Field(default_factory=list)
    recommended_actions: List[str] = Field(default_factory=list)
    residual_risk_score: int = Field(default=0, ge=0, le=100)
    residual_risk_level: str = 'LOW'
    residual_risk: dict[str, Any] = Field(default_factory=dict)
    reidentification_risk: dict[str, Any] = Field(default_factory=dict)
    evidence_references: List[str] = Field(default_factory=list)
