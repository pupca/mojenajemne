from django.core.management.base import BaseCommand

from banking import imap


class Command(BaseCommand):
    help = "Načte avíza ze schránky (BANK_IMAP_*) jednou, bez čekání na plánovanou úlohu."

    def handle(self, *args, **options):
        counts = imap.fetch()
        new, known, failed = counts["new"], counts["known"], counts["failed"]
        self.stdout.write(f"Nová: {new}, už načtená: {known}, nerozpoznaná: {failed}")
