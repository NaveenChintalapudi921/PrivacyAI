"""
URLs for accounts app.
"""

from django.urls import path
from apps.accounts import views

urlpatterns = [
    path('me/', views.current_user_view, name='current_user'),
]
