from celery import shared_task
from django.utils import timezone

from administration.jobs import tracked

from . import services


@shared_task
@tracked
def send_reminders() -> int:
    """Hourly: reminders to debtors past the grace period, sent at once. Idempotent."""
    return services.run_all(timezone.localdate())
