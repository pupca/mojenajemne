"""Add a person to an organization from the command line: the first owner of a new
organization. Everyone else is invited by an owner in the app (Lidé v organizaci).

The user gets no usable password: they sign in with Google using the same e-mail, or set one
from "Zapomenuté heslo". Running it again only updates the membership.

After an empty database (a new server, the production reset in #49):

    manage.py add_member owner@example.test --role owner --superadmin \
        --create-organization "První" --create-organization "Druhá"

creates the organizations that do not exist yet (by name) and makes the person their owner.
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
            "--create-organization",
            action="append",
            default=[],
            metavar="NÁZEV",
            help="Organizace podle názvu; když neexistuje, založí ji. Lze opakovat.",
        )
        parser.add_argument(
            "--role", choices=Membership.Role.values, default=Membership.Role.MANAGER
        )
        parser.add_argument("--name", default="", help="Celé jméno")
        parser.add_argument(
            "--superadmin",
            action="store_true",
            help="Administrace platformy (/admin). Bez --organization a --create-organization "
            "uživatele do žádné organizace nepřidá.",
        )

    @transaction.atomic
    def handle(self, email, organization, create_organization, role, name, superadmin, **options):
        email = email.strip().lower()
        if "@" not in email:
            raise CommandError("Zadejte platný e-mail.")
        if organization and create_organization:
            raise CommandError("Použijte buď --organization, nebo --create-organization.")
        if create_organization:
            orgs = [self._organization(title) for title in create_organization]
        elif superadmin and not organization:
            orgs = []
        else:
            found = Organization.objects.all()
            if organization:
                found = found.filter(pk=organization)
            if found.count() != 1:
                listing = ", ".join(f"{o.pk}: {o.name}" for o in Organization.objects.all())
                raise CommandError(
                    f"Vyberte organizaci přes --organization ({listing or 'žádná'})."
                )
            orgs = [found.get()]

        User = get_user_model()
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            first, _, last = name.partition(" ")
            user = User(username=email, email=email, first_name=first, last_name=last)
            user.set_unusable_password()
            user.save()
        if superadmin and not user.is_superuser:
            from administration.models import AuditEntry, record

            user.is_superuser = True
            user.save(update_fields=["is_superuser"])
            record(
                AuditEntry.Action.GRANT_SUPERADMIN,
                target_user=user,
                detail="Příkaz add_member na serveru.",
            )
            self.stdout.write(self.style.SUCCESS(f"{email} je superadmin (administrace)."))
        for org in orgs:
            _, created = Membership.objects.update_or_create(
                user=user, organization=org, defaults={"role": role}
            )
            verb = "přidán do" if created else "už je členem"
            self.stdout.write(self.style.SUCCESS(f"{email} {verb} organizace {org.name} ({role})."))

    def _organization(self, title: str) -> Organization:
        title = title.strip()
        if not title:
            raise CommandError("Název organizace nesmí být prázdný.")
        matches = list(Organization.objects.filter(name=title)[:2])
        if len(matches) > 1:
            raise CommandError(f"Organizací „{title}“ je víc, vyberte ji přes --organization.")
        if matches:
            return matches[0]
        org = Organization.objects.create(name=title)
        self.stdout.write(f"Založena organizace {org.name}, avíza na {org.inbound_address}.")
        return org
