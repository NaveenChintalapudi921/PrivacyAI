"""
URLs for accounts app.
"""

from django.urls import path
from apps.accounts import views

urlpatterns = [
    path('csrf/', views.csrf_token_view, name='auth_csrf'),
    path('register/', views.register_view, name='auth_register'),
    path('login/', views.login_view, name='auth_login'),
    path('logout/', views.logout_view, name='auth_logout'),
    path('me/', views.current_user_view, name='current_user'),
]
