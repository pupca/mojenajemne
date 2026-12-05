"""Process saved notice e-mails (.eml), e.g. for development or to replay a missed notice."""

import uuid

from django.core.management.base import BaseCommand, CommandError

from banking import services
from organizations.models import Organization


class Command(BaseCommand):
    help = "Zpracuje uložená avíza (.eml). Bez --organization podle adresy příjemce."

    def add_arguments(self, parser):
        parser.add_argument("files", nargs="+")
        parser.add_argument("--organization", type=uuid.UUID)

    def handle(self, files, organization, **options):
        org = None
        if organization:
            org = Organization.objects.filter(pk=organization).first()
            if org is None:
                raise CommandError(f"Organizace {organization} neexistuje.")
        for path in files:
            with open(path, "rb") as handle:
                raw = handle.read()
            try:
                tx, created = services.ingest(raw, org)
            except services.BankError as exc:
                self.stderr.write(f"{path}: {exc}")
                continue
            state = "nové" if created else "už načtené"
            self.stdout.write(f"{path}: {state}, {tx.get_status_display().lower()} – {tx.reason}")
