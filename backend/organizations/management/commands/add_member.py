"""Add a person to an organization from the command line: the first owner of a new
organization. Everyone else is invited by an owner in the app (Lidé v organizaci).

The user gets no usable password: they sign in with Google using the same e-mail, or an
administrator sets a password in /admin. Running it again only updates the membership.
"""

import uuid

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from organizations.models import Membership, Organization


class Command(BaseCommand):
    help = "Přidá uživatele s e-mailem do organizace (přihlášení přes Google se stejným e-mailem)."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument(
            "--organization", type=uuid.UUID, help="ID organizace (výchozí: jediná)"
        )
        parser.add_argument(
            "--role", choices=Membership.Role.values, default=Membership.Role.MANAGER
        )
        parser.add_argument("--name", default="", help="Celé jméno")

    @transaction.atomic
    def handle(self, email, organization, role, name, **options):
        email = email.strip().lower()
        if "@" not in email:
            raise CommandError("Zadejte platný e-mail.")
        orgs = Organization.objects.all()
        if organization:
            orgs = orgs.filter(pk=organization)
        if orgs.count() != 1:
            listing = ", ".join(f"{o.pk}: {o.name}" for o in Organization.objects.all())
            raise CommandError(f"Vyberte organizaci přes --organization ({listing or 'žádná'}).")
        org = orgs.get()

        User = get_user_model()
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            first, _, last = name.partition(" ")
            user = User(username=email, email=email, first_name=first, last_name=last)
            user.set_unusable_password()
            user.save()
        _, created = Membership.objects.update_or_create(
            user=user, organization=org, defaults={"role": role}
        )
        verb = "přidán do" if created else "už je členem"
        self.stdout.write(self.style.SUCCESS(f"{email} {verb} organizace {org.name} ({role})."))
