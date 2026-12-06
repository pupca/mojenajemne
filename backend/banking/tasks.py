from celery import shared_task

from administration.jobs import tracked

from . import imap, inbox


@shared_task
@tracked
def fetch_notices() -> dict[str, int]:
    """Every minute: new bank notices from the inbox directory (SES) and the mailbox (IMAP).

    Both are no-ops until configured and safe to overlap."""
    counts = inbox.fetch()
    for key, value in imap.fetch().items():
        counts[key] += value
    return counts
