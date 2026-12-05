from celery import shared_task
from django.utils import timezone

from . import services


@shared_task
def generate_current_month() -> int:
    """Issue this month's charges, and next month's for leases paid in advance. Idempotent."""
    return services.generate_due(None, timezone.localdate())
