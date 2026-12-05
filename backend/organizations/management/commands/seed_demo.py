import datetime as dt

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from leasing.models import ChargeRule, Lease, Property, Tenant, Unit
from organizations.models import Membership, Organization

DEMO_PASSWORD = "demo-heslo-2026"


class Command(BaseCommand):
    help = "Založí demo data pro dvě organizace (pouze pro vývoj). Opakované spuštění je bezpečné."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()

        def user(email: str, first: str, last: str):
            obj, created = User.objects.get_or_create(
                username=email, defaults={"email": email, "first_name": first, "last_name": last}
            )
            if created:
                obj.set_password(DEMO_PASSWORD)
                obj.save()
            return obj

        pilot, _ = Organization.objects.get_or_create(name="Pilot")
        other, _ = Organization.objects.get_or_create(name="Druhá správa")
        Membership.objects.get_or_create(
            user=user("spravce@pilot.test", "Petra", "Správcová"),
            organization=pilot,
            defaults={"role": Membership.Role.OWNER},
        )
        Membership.objects.get_or_create(
            user=user("spravce@druha.test", "Karel", "Druhý"),
            organization=other,
            defaults={"role": Membership.Role.OWNER},
        )

        house, _ = Property.objects.get_or_create(
            organization=pilot, name="Pod Dvorem 12", defaults={"address": "Pod Dvorem 12, Praha"}
        )
        flat, _ = Unit.objects.get_or_create(
            organization=pilot, property=house, label="Byt 2B", defaults={"status": "rented"}
        )
        Unit.objects.get_or_create(
            organization=pilot, property=house, label="Stání G12", defaults={"kind": "parking"}
        )
        lease, created = Lease.objects.get_or_create(
            organization=pilot,
            unit=flat,
            start_date=dt.date(2026, 1, 1),
            defaults={
                "status": Lease.Status.ACTIVE,
                "due_day": 15,
                "variable_symbol": "2026002",
                # Synthetic account (the ČNB documentation example), never a real one.
                "bank_account": "19-2000145399/0800",
            },
        )
        if created:
            jana, _ = Tenant.objects.get_or_create(
                organization=pilot,
                name="Jana Nováková",
                defaults={"email": "jana.novakova@example.test", "phone": "+420 600 000 001"},
            )
            lease.tenants.add(jana)
            for key, kind, label, amount in [
                ("rent", "rent", "Nájemné", 25_000_00),
                ("advance-services", "advance", "Zálohy na služby", 3_000_00),
            ]:
                ChargeRule.objects.create(
                    organization=pilot,
                    lease=lease,
                    item_key=key,
                    kind=kind,
                    label=label,
                    amount=amount,
                    valid_from=lease.start_date,
                )

        # A former tenant of the same flat, so the unit has a history.
        former, created = Lease.objects.get_or_create(
            organization=pilot,
            unit=flat,
            start_date=dt.date(2024, 3, 1),
            defaults={
                "end_date": dt.date(2025, 12, 31),
                "status": Lease.Status.ENDED,
                "due_day": 15,
                "variable_symbol": "2024001",
                "bank_account": "19-2000145399/0800",
            },
        )
        if created:
            tomas, _ = Tenant.objects.get_or_create(
                organization=pilot, name="Tomáš Beneš", defaults={"phone": "+420 600 000 002"}
            )
            former.tenants.add(tomas)

        other_house, _ = Property.objects.get_or_create(organization=other, name="Na Kopci 3")
        Unit.objects.get_or_create(organization=other, property=other_house, label="Byt 1A")

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data připravena. Přihlášení: spravce@pilot.test / {DEMO_PASSWORD} "
                f"(druhá organizace: spravce@druha.test)"
            )
        )
