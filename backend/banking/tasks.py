from celery import shared_task

from . import imap


@shared_task
def fetch_notices() -> dict[str, int]:
    """Every few minutes: read new bank notices from the mailbox. Safe to overlap."""
    return imap.fetch()
