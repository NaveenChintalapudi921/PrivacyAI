import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = 'Create or verify non-privileged accounts in an isolated local SQLite demo database.'

    demo_accounts = (
        ('privacy_demo', 'demo@privacyshield.local', 'PRIVACYSHIELD_DEMO_PASSWORD'),
        ('privacy_officer', 'officer@privacyshield.local', 'PRIVACYSHIELD_OFFICER_PASSWORD'),
    )

    def handle(self, *args, **options):
        database = settings.DATABASES['default']
        if database['ENGINE'] != 'django.db.backends.sqlite3':
            raise CommandError('Demo accounts may only be set up in SQLite.')

        database_name = database['NAME']
        if database_name == ':memory:':
            raise CommandError('Use a file-backed SQLite database for the local demo.')
        database_path = Path(database_name).resolve()
        try:
            database_path.relative_to(Path(tempfile.gettempdir()).resolve())
        except ValueError as exc:
            raise CommandError('The demo database must be inside the system temporary directory.') from exc

        user_model = get_user_model()
        with transaction.atomic():
            outcomes = [
                self._create_or_verify_user(user_model, username, email, password_variable)
                for username, email, password_variable in self.demo_accounts
            ]

        for outcome in outcomes:
            self.stdout.write(self.style.SUCCESS(outcome))

    def _create_or_verify_user(self, user_model, username, email, password_variable):
        password = os.environ.get(password_variable)
        if not password:
            raise CommandError(f'Set {password_variable} for this process before running setup_local_demo.')

        existing = user_model.objects.filter(email__iexact=email).first()
        if existing:
            if (
                existing.username != username
                or not existing.is_active
                or existing.is_staff
                or existing.is_superuser
                or not existing.check_password(password)
            ):
                raise CommandError(
                    f'The existing {email} account does not match the requested non-privileged demo account. '
                    'No existing account was changed.'
                )
            return f'Verified existing non-privileged demo account: {email}'

        if user_model.objects.filter(username__iexact=username).exists():
            raise CommandError(f'The demo username {username} is already in use. No account was changed.')

        candidate = user_model(username=username, email=email)
        try:
            password_validation.validate_password(password, user=candidate)
        except ValidationError as exc:
            raise CommandError('; '.join(exc.messages)) from exc

        user_model.objects.create_user(username=username, email=email, password=password)
        return f'Created non-privileged demo account: {email}'
