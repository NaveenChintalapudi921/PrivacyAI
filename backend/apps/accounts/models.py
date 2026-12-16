
"""
Accounts app - User authentication and management.
"""

from django.db import models
from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    """Custom user model for PrivacyShield AI."""

    email = models.EmailField(unique=True)
    supabase_user_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    class Meta:
        db_table = 'users'
        verbose_name = 'User'
        verbose_name_plural = 'Users'
        ordering = ['-created_at']

    def __str__(self):
        return self.email


CustomUser.groups.through._meta.db_table = 'accounts_customuser_groups'
CustomUser.user_permissions.through._meta.db_table = 'accounts_customuser_user_permissions'
