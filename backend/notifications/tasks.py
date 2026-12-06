from celery import shared_task
from django.utils import timezone

from . import services


@shared_task
def send_reminders() -> int:
    """Hourly: reminders to debtors past the grace period, sent at once. Idempotent."""
    return services.run_all(timezone.localdate())
