from django.urls import path

from . import views


urlpatterns = [
    path('agents/', views.AgentCollection.as_view()),
    path('agents/<uuid:agent_id>/', views.AgentDetail.as_view()),
    path('agents/<uuid:agent_id>/execute/', views.Execute.as_view()),
    path('agents/<uuid:agent_id>/<str:action>/', views.AgentAction.as_view()),
    path('default-agents/', views.DefaultAgentCollection.as_view()),
    path('default-agents/<uuid:agent_id>/execute/', views.DefaultAgentExecute.as_view()),
    path('default-executions/<uuid:execution_id>/<str:action>/', views.DefaultExecutionAction.as_view()),
    path('agent-policies/', views.PolicyCollection.as_view()),
    path('agent-policies/<uuid:policy_id>/', views.PolicyDetail.as_view()),
    path('agent-executions/', views.ExecutionCollection.as_view()),
    path('agent-executions/<uuid:execution_id>/', views.ExecutionDetail.as_view()),
    path('agent-executions/<uuid:execution_id>/<str:action>/', views.ExecutionAction.as_view()),
    path('privacy-gateway/overview/', views.CommandCenter.as_view()),
    path('privacy-gateway/tasks/', views.SupportedTasks.as_view()),
    path('privacy-gateway/provider-status/', views.LocalProviderStatus.as_view()),
    path('privacy-gateway/<str:operation>/', views.Execute.as_view()),
    path('agent-approvals/', views.ApprovalCollection.as_view()),
    path('agent-approvals/<uuid:approval_id>/', views.ApprovalDetail.as_view()),
    path('agent-approvals/<uuid:approval_id>/decision/', views.ApprovalAction.as_view()),
    path('agent-audit/', views.AgentAudit.as_view()),
]
