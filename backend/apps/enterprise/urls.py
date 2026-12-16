from django.urls import path
from . import views

urlpatterns = [
    path('permissions/me/', views.effective_permissions, name='enterprise_effective_permissions'),
    path('organizations/', views.organizations, name='enterprise_organizations'),
    path('organizations/<uuid:organization_id>/memberships/', views.memberships, name='enterprise_memberships'),
    path('organizations/<uuid:organization_id>/memberships/<uuid:membership_id>/', views.membership_detail, name='enterprise_membership_detail'),
    path('invitations/', views.invitations, name='enterprise_invitations'),
    path('invitations/accept/', views.accept_invitation, name='enterprise_invitation_accept'),
    path('invitations/<uuid:invitation_id>/revoke/', views.revoke_invitation, name='enterprise_invitation_revoke'),
    path('policies/', views.policies, name='enterprise_policies'),
    path('policies/<uuid:policy_id>/', views.policy_detail, name='enterprise_policy_detail'),
    path('policies/<uuid:policy_id>/evaluate/', views.evaluate_policy, name='enterprise_policy_evaluate'),
    path('policies/<uuid:policy_id>/simulate/', views.simulate_policy, name='enterprise_policy_simulate'),
    path('incidents/', views.incidents, name='enterprise_incidents'),
    path('incidents/<uuid:incident_id>/', views.incident_detail, name='enterprise_incident_detail'),
    path('incidents/<uuid:incident_id>/notes/', views.incident_notes, name='enterprise_incident_notes'),
    path('audit/', views.audit_records, name='enterprise_audit'),
    path('audit/verify/', views.verify_audit, name='enterprise_audit_verify'),
    path('reviews/', views.document_review_queue, name='enterprise_document_review_queue'),
    path('reviews/<uuid:review_id>/decision/', views.decide_document_review_view, name='enterprise_document_review_decision'),
    path('compliance/', views.compliance, name='enterprise_compliance'),
    path('dashboard/', views.dashboard, name='enterprise_dashboard'),
    path('analytics/', views.enterprise_analytics, name='enterprise_analytics'),
    path('copilot/', views.enterprise_copilot, name='enterprise_copilot'),
    path('documents/collections/', views.collections, name='enterprise_collections'),
    path('documents/folders/', views.folders, name='enterprise_folders'),
]
