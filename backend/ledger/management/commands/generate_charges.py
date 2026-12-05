from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.dates import month_start, parse_period
from ledger import services


class Command(BaseCommand):
    help = "Vygeneruje měsíční předpisy pro aktivní smlouvy. Opakované spuštění je bezpečné."

    def add_arguments(self, parser):
        parser.add_argument("--period", help="RRRR-MM, výchozí je aktuální měsíc")
        parser.add_argument("--org", type=int, help="ID organizace")

    def handle(self, *args, period=None, org=None, **options):
        try:
            month = parse_period(period) if period else month_start(timezone.localdate())
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        created = services.generate_for_organization(org, month)
        self.stdout.write(f"{month:%Y-%m}: vytvořeno {created} předpisů")
