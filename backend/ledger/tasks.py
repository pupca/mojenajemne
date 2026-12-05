from celery import shared_task
from django.utils import timezone

from core.dates import month_start

from . import services


@shared_task
def generate_current_month() -> int:
    """Create this month's charges for all active leases. Safe to run any number of times."""
    return services.generate_for_organization(None, month_start(timezone.localdate()))
