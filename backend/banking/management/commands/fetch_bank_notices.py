from django.core.management.base import BaseCommand

from banking.tasks import fetch_notices


class Command(BaseCommand):
    help = (
        "Načte avíza z adresáře doručených (BANK_INBOX_DIR) a ze schránky (BANK_IMAP_*) jednou, "
        "bez čekání na plánovanou úlohu."
    )

    def handle(self, *args, **options):
        counts = fetch_notices()
        new, known, failed = counts["new"], counts["known"], counts["failed"]
        self.stdout.write(f"Nová: {new}, už načtená: {known}, nerozpoznaná: {failed}")
