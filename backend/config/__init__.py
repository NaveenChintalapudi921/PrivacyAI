"""
Config __init__.
"""

try:
    from .celery import app as celery_app
except ModuleNotFoundError as exc:
    if exc.name not in {'celery', 'kombu'}:
        raise
    celery_app = None

__all__ = ('celery_app',)
