"""
URLs for core app.
"""

from django.urls import path
from apps.core import views

urlpatterns = [
    path('', views.health_check_view, name='health_check'),
    path('database/', views.database_health_view, name='database_health'),
]
