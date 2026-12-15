from django.urls import path
from . import views

urlpatterns = [
    path('health/', views.ai_health, name='ai_health'),
    path('providers/', views.providers, name='ai_providers'),
    path('providers/availability/', views.provider_availability, name='ai_provider_availability'),
    path('config/', views.ai_config, name='ai_config'),
    path('documents/upload/', views.upload_document, name='ai_document_upload'),
    path('documents/', views.document_list, name='ai_document_list'),
    path('demo-documents/', views.demo_documents, name='ai_demo_documents'),
    path('documents/search/', views.document_search, name='ai_document_search'),
    path('documents/<uuid:document_id>/versions/', views.document_versions, name='ai_document_versions'),
    path('documents/<uuid:document_id>/', views.document_detail, name='ai_document_detail'),
    path('documents/<uuid:document_id>/download/', views.download_document, name='ai_document_download'),
    path('documents/<uuid:document_id>/restore/', views.restore_pseudonym, name='ai_document_restore'),
    path('jobs/', views.job_collection, name='ai_job_list'),
    path('jobs/start/', views.start_job, name='ai_job_start'),
    path('jobs/<uuid:job_id>/', views.job_detail, name='ai_job_detail'),
    path('jobs/<uuid:job_id>/cancel/', views.cancel_job, name='ai_job_cancel'),
    path('jobs/<uuid:job_id>/report/', views.job_report, name='ai_job_report'),
    path('jobs/<uuid:job_id>/copilot/', views.job_copilot, name='ai_job_copilot'),
]
