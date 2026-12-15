from typing import TypedDict, List, Dict, Optional, Any

from langgraph.graph import StateGraph, START, END

from .schemas import DetectionFinding, RiskAssessment, ProtectionPlan, VerificationResult
from .agents.detection_agent import DetectionAgentInput, run_detection_agent
from .agents.risk_assessment_agent import RiskAgentInput, run_risk_agent
from .agents.protection_agent import ProtectionAgentInput, run_protection_agent
from .agents.verification_agent import VerificationAgentInput, run_verification_agent
from .agents.report_agent import ReportAgentInput, run_report_agent
from .agents.policy_evaluation_agent import PolicyEvaluationInput, run_policy_evaluation_agent
from .agents.compliance_evidence_agent import ComplianceEvidenceInput, run_compliance_evidence_agent
from .agents.incident_analysis_agent import IncidentAnalysisInput, run_incident_analysis_agent
from .services.protection import apply_protection
from .services.verification import verify_protected_output
from .services.policy import evaluate_policy_rules


class PrivacyGraphState(TypedDict):
    document_text: str
    protected_text: str
    findings: List[Dict]
    risk_assessment: Optional[Dict]
    protection_plan: Optional[Dict]
    verification_result: Optional[Dict]
    retry_count: int
    max_retries: int
    processing_status: str
    error_code: str
    policy_evaluation: Optional[Dict]
    compliance_evidence: Optional[Dict]
    incident_analysis: Optional[Dict]
    relationships: List[Dict]
    protection_manifest: List[Dict]
    protection_mapping: Dict[str, str]
    policy_rules: Dict[str, Any]
    document_type: str
    user_role: str


def validate_document(state: PrivacyGraphState):
    valid = bool(state['document_text'].strip())
    return {
        'processing_status': 'processing' if valid else 'failed',
        'error_code': '' if valid else 'DOCUMENT_INVALID',
    }


def detect_sensitive_data(state: PrivacyGraphState):
    try:
        output = run_detection_agent(DetectionAgentInput(document_text=state['document_text']))
        relationships = {}
        for finding in output.findings:
            for relationship in finding.get('relationships', []):
                relationships[relationship.get('relationship_id')] = relationship
        return {
            'findings': output.findings,
            'relationships': list(relationships.values()),
        }
    except Exception:
        return {
            'findings': [],
            'processing_status': 'failed',
            'error_code': 'PII_DETECTION_FAILED',
        }


def assess_privacy_risk(state: PrivacyGraphState):
    output = run_risk_agent(RiskAgentInput(findings=state['findings']))
    return {'risk_assessment': output.assessment.model_dump()}


def decide_protection(state: PrivacyGraphState):
    output = run_protection_agent(ProtectionAgentInput(findings=state['findings']))
    return {'protection_plan': output.plan.model_dump()}


def protect_document(state: PrivacyGraphState):
    try:
        protected, mapping, manifest = apply_protection(
            state['document_text'],
            state['findings'],
            state.get('policy_rules', {}),
        )
        if protected == state['document_text'] and state['findings']:
            raise ValueError('PROTECTION_FAILED')
        return {
            'protected_text': protected,
            'protection_mapping': mapping,
            'protection_manifest': manifest,
        }
    except Exception:
        return {
            'protected_text': '',
            'processing_status': 'failed',
            'error_code': 'PROTECTION_FAILED',
        }


def verify_protection(state: PrivacyGraphState):
    return {
        'verification_result': verify_protected_output(
            state['document_text'],
            state['protected_text'],
            state['findings'],
            state['protection_manifest'],
            state['relationships'],
        )
    }


def retry_route(state: PrivacyGraphState):
    result = state.get('verification_result') or {}
    if result.get('verification_passed'):
        return 'report'
    if state['retry_count'] < state['max_retries']:
        return 'retry'
    return 'report'


def protection_route(state: PrivacyGraphState):
    return 'verify_protection' if state['error_code'] != 'PROTECTION_FAILED' else 'generate_report'


def retry_protection(state: PrivacyGraphState):
    protected, mapping, manifest = apply_protection(
        state['document_text'],
        state['findings'],
        state.get('policy_rules', {}),
    )
    return {
        'retry_count': state['retry_count'] + 1,
        'protected_text': protected,
        'protection_mapping': mapping,
        'protection_manifest': manifest,
    }


def generate_report(state: PrivacyGraphState):
    if state['verification_result'] and state['risk_assessment'] and state['protection_plan']:
        run_report_agent(ReportAgentInput(
            document_id='',
            job_id='',
            findings=state['findings'],
            risk_assessment=state['risk_assessment'],
            protection_plan=state['protection_plan'],
            verification=state['verification_result'],
        ))
    return {'processing_status': 'failed' if state['error_code'] else (
        'completed' if state['verification_result'] and state['verification_result']['verification_passed'] else 'review_required'
    )}


def evaluate_enterprise_policy(state: PrivacyGraphState):
    risk = state['risk_assessment'] or {}
    verification = state['verification_result'] or {}
    snapshot = {
        'risk_score': risk.get('risk_score', 0),
        'residual_risk_score': verification.get('residual_risk_score', 0),
        'entity_types': [item.get('entity_type', '') for item in state['findings']],
        'sensitivity_categories': [item.get('sensitivity_category', '') for item in state['findings']],
        'privacy_mode': 'LOCAL_ONLY',
        'verification_status': verification.get('verification_status', 'PENDING'),
        'document_type': state.get('document_type', ''),
        'user_role': state.get('user_role', ''),
    }
    result = evaluate_policy_rules(state.get('policy_rules', {}), snapshot)
    return {'policy_evaluation': result}


def generate_compliance_evidence(state: PrivacyGraphState):
    result = run_compliance_evidence_agent(ComplianceEvidenceInput(
        framework_code='TECHNICAL_EVIDENCE',
        verification_status='PASSED' if state['verification_result'] and state['verification_result']['verification_passed'] else 'REVIEW_REQUIRED',
        risk_score=state['risk_assessment']['risk_score'] if state['risk_assessment'] else 0,
    ))
    return {'compliance_evidence': result.model_dump()}


def analyze_incident(state: PrivacyGraphState):
    result = run_incident_analysis_agent(IncidentAnalysisInput(
        verification_status='PASSED' if state['verification_result'] and state['verification_result']['verification_passed'] else 'REVIEW_REQUIRED',
        risk_score=state['risk_assessment']['risk_score'] if state['risk_assessment'] else 0,
        policy_violations=[],
    ))
    return {'incident_analysis': result.model_dump()}


def validation_route(state: PrivacyGraphState):
    return 'detect_sensitive_data' if state['processing_status'] != 'failed' else 'generate_report'


def detection_route(state: PrivacyGraphState):
    return 'assess_privacy_risk' if state['error_code'] != 'PII_DETECTION_FAILED' else 'generate_report'


def run_privacy_graph(
    document_text: str,
    max_retries: int = 2,
    policy_rules: Optional[Dict[str, Any]] = None,
    document_type: str = '',
    user_role: str = '',
):
    graph = StateGraph(PrivacyGraphState)
    graph.add_node('validate_document', validate_document)
    graph.add_node('detect_sensitive_data', detect_sensitive_data)
    graph.add_node('assess_privacy_risk', assess_privacy_risk)
    graph.add_node('decide_protection', decide_protection)
    graph.add_node('protect_document', protect_document)
    graph.add_node('verify_protection', verify_protection)
    graph.add_node('retry_protection', retry_protection)
    graph.add_node('generate_report', generate_report)
    graph.add_node('evaluate_enterprise_policy', evaluate_enterprise_policy)
    graph.add_node('generate_compliance_evidence', generate_compliance_evidence)
    graph.add_node('analyze_incident', analyze_incident)

    graph.add_edge(START, 'validate_document')
    graph.add_conditional_edges(
        'validate_document',
        validation_route,
        {'detect_sensitive_data': 'detect_sensitive_data', 'generate_report': 'generate_report'},
    )
    graph.add_conditional_edges(
        'detect_sensitive_data',
        detection_route,
        {'assess_privacy_risk': 'assess_privacy_risk', 'generate_report': 'generate_report'},
    )
    graph.add_edge('assess_privacy_risk', 'decide_protection')
    graph.add_edge('decide_protection', 'protect_document')
    graph.add_conditional_edges(
        'protect_document',
        protection_route,
        {'verify_protection': 'verify_protection', 'generate_report': 'generate_report'},
    )
    graph.add_conditional_edges(
        'verify_protection',
        retry_route,
        {'retry': 'retry_protection', 'report': 'generate_report'},
    )
    graph.add_edge('retry_protection', 'verify_protection')
    graph.add_edge('generate_report', 'evaluate_enterprise_policy')
    graph.add_edge('evaluate_enterprise_policy', 'generate_compliance_evidence')
    graph.add_edge('generate_compliance_evidence', 'analyze_incident')
    graph.add_edge('analyze_incident', END)

    app = graph.compile()
    initial: PrivacyGraphState = {
        'document_text': document_text,
        'protected_text': '',
        'findings': [],
        'risk_assessment': None,
        'protection_plan': None,
        'verification_result': None,
        'retry_count': 0,
        'max_retries': max_retries,
        'processing_status': 'queued',
        'error_code': '',
        'policy_evaluation': None,
        'compliance_evidence': None,
        'incident_analysis': None,
        'relationships': [],
        'protection_manifest': [],
        'protection_mapping': {},
        'policy_rules': policy_rules or {},
        'document_type': document_type,
        'user_role': user_role,
    }
    result = app.invoke(initial)
    policy_result = result.get('policy_evaluation') or {}
    verification = result.get('verification_result') or {}
    if result.get('processing_status') != 'failed' and (
        not verification.get('verification_passed')
        or policy_result.get('result') == 'VIOLATION'
    ):
        result['processing_status'] = 'review_required'
    return result
