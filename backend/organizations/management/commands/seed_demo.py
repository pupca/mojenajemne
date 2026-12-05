import datetime as dt
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image, ImageDraw

from leasing.models import ChargeRule, Lease, Property, Tenant, Unit, UnitPhoto
from organizations.models import Membership, Organization

DEMO_PASSWORD = "demo-heslo-2026"


DEMO_ROOMS = [((236, 228, 214), (176, 132, 92)), ((222, 232, 226), (150, 120, 90))]


def demo_room(wall, floor) -> bytes:
    """A plain drawn room as a stand-in photo: no real flat appears in demo data."""
    image = Image.new("RGB", (1200, 800), wall)
    draw = ImageDraw.Draw(image)
    draw.polygon([(0, 560), (1200, 560), (1200, 800), (0, 800)], fill=floor)
    draw.rectangle([760, 150, 1040, 470], fill=(206, 226, 240), outline=(255, 255, 255), width=18)
    draw.rectangle([160, 420, 560, 560], fill=(110, 120, 116))
    draw.text((40, 40), "Ukázková fotka", fill=(90, 90, 90))
    out = BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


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

        # A vacant flat with listing parameters and generated (synthetic) photos.
        vacant, _ = Unit.objects.get_or_create(
            organization=pilot,
            property=house,
            label="Byt 3A",
            defaults={
                "layout": "2+kk",
                "area": Decimal("54"),
                "floor": 3,
                "asking_rent": 18_500_00,
                "asking_services": 3_500_00,
                "description": (
                    "Světlý byt po rekonstrukci, kuchyňská linka se spotřebiči, sklep. "
                    "Tramvaj 3 minuty pěšky. Nekuřáci, bez domácích zvířat."
                ),
            },
        )
        if not vacant.photos.exists():
            for position, (wall, floor) in enumerate(DEMO_ROOMS):
                photo = UnitPhoto(
                    organization=pilot, unit=vacant, width=1200, height=800, position=position
                )
                photo.image.save("demo.jpg", ContentFile(demo_room(wall, floor)), save=False)
                photo.save()

        other_house, _ = Property.objects.get_or_create(organization=other, name="Na Kopci 3")
        Unit.objects.get_or_create(organization=other, property=other_house, label="Byt 1A")

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data připravena. Přihlášení: spravce@pilot.test / {DEMO_PASSWORD} "
                f"(druhá organizace: spravce@druha.test)"
            )
        )
