import datetime as dt
import json
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from PIL import Image, ImageDraw

from leasing.models import ChargeRule, Lease, Property, PropertyPhoto, Tenant
from ledger.models import Payment
from ledger.services import generate_charges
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

    def add_arguments(self, parser):
        parser.add_argument(
            "--namespace",
            default="",
            help="Samostatná sada dat pro jeden běh e2e testů: organizace a e-maily s příponou "
            "(spravce+NS@pilot.test). Vypíše JSON s ID.",
        )

    @transaction.atomic
    def handle(self, *args, namespace="", **options):
        User = get_user_model()
        ns = namespace

        def mail(address: str) -> str:
            """spravce@pilot.test → spravce+NS@pilot.test: own accounts per namespace."""
            if not ns or not address:
                return address
            local, domain = address.split("@")
            return f"{local}+{ns}@{domain}"

        def org_name(name: str) -> str:
            return f"{name} {ns}" if ns else name

        def user(email: str, first: str, last: str):
            email = mail(email)
            obj, created = User.objects.get_or_create(
                username=email, defaults={"email": email, "first_name": first, "last_name": last}
            )
            if created:
                obj.set_password(DEMO_PASSWORD)
                obj.save()
            return obj

        # Platform administration (#96): a superadmin outside every organization.
        operator = user("platforma@example.test", "Správce", "Platformy")
        if not operator.is_superuser:
            operator.is_superuser = True
            operator.save(update_fields=["is_superuser"])

        pilot, _ = Organization.objects.get_or_create(name=org_name("Pilot"))
        other, _ = Organization.objects.get_or_create(name=org_name("Druhá správa"))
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

        flat, _ = Property.objects.get_or_create(
            organization=pilot,
            name="Byt 2B",
            defaults={"address": "Pod Dvorem 12, Praha", "layout": "3+1", "area": Decimal("78")},
        )
        Property.objects.get_or_create(
            organization=pilot,
            name="Stání G12",
            defaults={"address": "Pod Dvorem 12, Praha", "kind": Property.Kind.PARKING},
        )
        jana, _ = Tenant.objects.get_or_create(
            organization=pilot,
            name="Jana Nováková",
            defaults={"email": mail("jana.novakova@example.test"), "phone": "+420 600 000 001"},
        )
        lease, created = Lease.objects.get_or_create(
            organization=pilot,
            property=flat,
            start_date=dt.date(2026, 1, 1),
            defaults={
                "tenant": jana,
                "status": Lease.Status.ACTIVE,
                "due_day": 15,
                "variable_symbol": "2026002",
                # Synthetic account (the ČNB documentation example), never a real one.
                "bank_account": "19-2000145399/0800",
            },
        )
        if created:
            # Demo tenant portal account for the tenant of Byt 2B.
            jana.user = user("jana.novakova@example.test", "Jana", "Nováková")
            jana.save(update_fields=["user"])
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

        # A former tenant of the same flat, so the flat has a history.
        tomas, _ = Tenant.objects.get_or_create(
            organization=pilot,
            name="Tomáš Beneš",
            defaults={"email": mail("tomas.benes@example.test"), "phone": "+420 600 000 002"},
        )
        Lease.objects.get_or_create(
            organization=pilot,
            property=flat,
            start_date=dt.date(2024, 3, 1),
            defaults={
                "tenant": tomas,
                "end_date": dt.date(2025, 12, 31),
                "status": Lease.Status.ENDED,
                "due_day": 15,
                "variable_symbol": "2024001",
                "bank_account": "19-2000145399/0800",
            },
        )

        # A vacant flat with listing parameters and generated (synthetic) photos.
        vacant, _ = Property.objects.get_or_create(
            organization=pilot,
            name="Byt 3A",
            defaults={
                "address": "Pod Dvorem 12, Praha",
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
                photo = PropertyPhoto(
                    organization=pilot, property=vacant, width=1200, height=800, position=position
                )
                photo.image.save("demo.jpg", ContentFile(demo_room(wall, floor)), save=False)
                photo.save()

        # More synthetic rentals for the overview: a flat with a partly paid November
        # and a garage whose lease ends soon. Byt 2B keeps an empty ledger for the pilot test.
        self._rental(
            pilot,
            property_defaults={
                "address": "Korunní 18, Praha",
                "layout": "1+kk",
                "area": Decimal("34"),
            },
            name="Byt 1C",
            tenant=("Tereza Malá", mail("tereza.mala@example.test")),
            start=dt.date(2026, 9, 1),
            end=None,
            vs="2026009",
            rules=[
                ("rent", "rent", "Nájemné", 16_500_00),
                ("advance-services", "advance", "Zálohy na služby", 2_500_00),
            ],
            months=[dt.date(2026, 9, 1), dt.date(2026, 10, 1), dt.date(2026, 11, 1)],
            payments=[
                (dt.date(2026, 9, 12), 19_000_00),
                (dt.date(2026, 10, 14), 19_000_00),
                (dt.date(2026, 11, 18), 12_000_00),
            ],
        )
        self._rental(
            pilot,
            property_defaults={"address": "Na Výsluní 7, Praha", "kind": Property.Kind.GARAGE},
            name="Garáž G4",
            tenant=("Martin Kolář", ""),
            start=dt.date(2025, 2, 1),
            end=dt.date(2027, 1, 31),
            vs="2025004",
            rules=[("rent", "rent", "Nájemné", 1_800_00)],
            months=[],
            payments=[],
        )

        Property.objects.get_or_create(
            organization=other, name="Byt 1A", defaults={"address": "Na Kopci 3, Brno"}
        )

        # Administrace → Avíza (#94): one refused e-mail sent to the pilot's notice address.
        from banking.services import record_rejected

        record_rejected(
            (
                f"Subject: {org_name('Akce tydne')}\r\nFrom: obchod@example.test\r\n"
                f"To: {pilot.inbound_address}\r\nMessage-ID: <akce-{ns or 'demo'}@example.test>"
                "\r\n\r\nSyntetický e-mail, žádné bankovní údaje."
            ).encode(),
            "inbox",
            "Tento e-mail není avízo podporované banky (zatím umíme Air Bank).",
        )

        if ns:
            # For the e2e fixtures: where the namespace's data is.
            ids = {
                "pilot": pilot.pk,
                "other": other.pk,
                "lease_2b": lease.pk,
                "property_2b": flat.pk,
                "property_3a": vacant.pk,
                "tenant_jana": Tenant.objects.get(organization=pilot, name="Jana Nováková").pk,
            }
            self.stdout.write(json.dumps({key: str(value) for key, value in ids.items()}))
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data připravena. Přihlášení: spravce@pilot.test / {DEMO_PASSWORD} "
                f"(druhá organizace: spravce@druha.test, portál nájemníka: "
                f"jana.novakova@example.test, správa platformy: platforma@example.test)"
            )
        )

    def _rental(
        self, org, *, name, property_defaults, tenant, start, end, vs, rules, months, payments
    ):
        prop, _ = Property.objects.get_or_create(
            organization=org, name=name, defaults=property_defaults
        )
        person, _ = Tenant.objects.get_or_create(
            organization=org,
            name=tenant[0],
            defaults={"email": tenant[1], "phone": "+420 600 000 100"},
        )
        lease, created = Lease.objects.get_or_create(
            organization=org,
            property=prop,
            start_date=start,
            defaults={
                "tenant": person,
                "end_date": end,
                "status": Lease.Status.ACTIVE,
                "due_day": 15,
                "variable_symbol": vs,
                "bank_account": "19-2000145399/0800",
            },
        )
        if not created:
            return
        for key, kind, label, amount in rules:
            ChargeRule.objects.create(
                organization=org,
                lease=lease,
                item_key=key,
                kind=kind,
                label=label,
                amount=amount,
                valid_from=start,
                valid_to=end,
            )
        for month in months:
            generate_charges(lease, month)
        for day, amount in payments:
            Payment.objects.create(
                organization=org, lease=lease, received_on=day, amount=amount, variable_symbol=vs
            )
