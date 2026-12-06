from celery import shared_task
from django.utils import timezone

from . import services


@shared_task
def propose_reminders() -> int:
    """Daily: reminder proposals for leases in debt past the grace period. Idempotent."""
    return services.propose_all(timezone.localdate())
