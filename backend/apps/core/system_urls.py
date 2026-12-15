"""
URLs for system endpoints.
"""

from django.urls import path
from apps.core import views

urlpatterns = [
    path('info/', views.system_info_view, name='system_info'),
    path('operational/', views.operational_health_view, name='operational_health'),
]
