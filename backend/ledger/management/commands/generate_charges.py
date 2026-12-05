import uuid

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.dates import parse_period
from ledger import services


class Command(BaseCommand):
    help = "Vygeneruje měsíční předpisy pro aktivní smlouvy. Opakované spuštění je bezpečné."

    def add_arguments(self, parser):
        parser.add_argument(
            "--period",
            help="RRRR-MM. Bez něj vystaví, co má k dnešku existovat "
            "(tento měsíc a u plateb předem i příští).",
        )
        parser.add_argument("--org", type=uuid.UUID, help="ID organizace")

    def handle(self, *args, period=None, org=None, **options):
        if not period:
            created = services.generate_due(org, timezone.localdate())
            self.stdout.write(f"Vytvořeno {created} předpisů")
            return
        try:
            month = parse_period(period)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        created = services.generate_for_organization(org, month)
        self.stdout.write(f"{month:%Y-%m}: vytvořeno {created} předpisů")
