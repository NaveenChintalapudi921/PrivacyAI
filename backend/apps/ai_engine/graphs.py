from typing import TypedDict, List, Dict, Optional


class PrivacyGraphState(TypedDict):
    job_id: str
    user_id: str
    document_id: str
    document_text_reference: str
    detected_entities: List[Dict]
    risk_assessment: Optional[Dict]
    protection_plan: Optional[Dict]
    protected_output_reference: str
    verification_result: Optional[Dict]
    privacy_report: Optional[Dict]
    processing_status: str
    error_code: str
    retry_count: int
    consent_status: str
    privacy_mode: str
    provider_name: str
