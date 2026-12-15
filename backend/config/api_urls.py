"""
API URL Configuration for PrivacyShield AI.
"""

from django.urls import path, include

urlpatterns = [
    path('auth/', include('apps.accounts.urls')),
    path('health/', include('apps.core.urls')),
    path('system/', include('apps.core.system_urls')),
    path('ai/', include('apps.ai_engine.urls')),
    path('enterprise/', include('apps.enterprise.urls')),
    path('', include('apps.privacy_gateway.urls')),
]
