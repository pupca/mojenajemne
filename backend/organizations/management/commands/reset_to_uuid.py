"""One-off switch of an existing database to UUID primary keys (December 2026).

The app's migrations were rewritten with UUID keys, so a database created before that still has
integer tables while `django_migrations` says `0001_initial` is applied. This command keeps the
organizations (name and bank-notice address) and memberships, drops the app's tables and their
migration records, deletes the uploaded files, migrates afresh and recreates what it kept.
Everything else (properties, leases, payments, documents, signatures, bank notices) is deleted.
Users and Google logins are in other tables and stay.

    python manage.py reset_to_uuid            # shows what would happen
    python manage.py reset_to_uuid --execute  # does it, in one transaction

On a database already on UUID keys it does nothing.
"""

from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection, transaction

APPS = ["organizations", "leasing", "ledger", "banking", "signing"]
FILE_COLUMNS = [  # uploaded files referenced by the old tables
    ("leasing_propertyphoto", "image"),
    ("leasing_leasedocument", "file"),
    ("signing_signaturerequest", "signed_file"),
]


def _rows(cursor, sql: str) -> list[tuple]:
    cursor.execute(sql)
    return cursor.fetchall()


def _old_schema(cursor) -> bool:
    cursor.execute(
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'organizations_organization' AND column_name = 'id'"
    )
    row = cursor.fetchone()
    return row is not None and row[0] != "uuid"


class Command(BaseCommand):
    help = "Jednorázový přechod databáze na UUID klíče (zachová organizace a členství)."

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true", help="opravdu provést")

    def handle(self, *args, execute, **options):
        with connection.cursor() as cursor:
            if not _old_schema(cursor):
                self.stdout.write("Databáze už má UUID klíče, není co dělat.")
                return
            organizations = _rows(
                cursor, "SELECT id, name, inbound_token FROM organizations_organization ORDER BY id"
            )
            memberships = _rows(
                cursor,
                "SELECT organization_id, user_id, role, created_at, invited_at, invited_by_id "
                "FROM organizations_membership ORDER BY id",
            )
            files = [
                path
                for table, column in FILE_COLUMNS
                for (path,) in _rows(cursor, f"SELECT {column} FROM {table} WHERE {column} <> ''")
            ]
            tables = [
                name
                for (name,) in _rows(
                    cursor,
                    "SELECT tablename FROM pg_tables WHERE schemaname = current_schema() AND ("
                    + " OR ".join(f"tablename LIKE '{app}\\_%%'" for app in APPS)
                    + ")",
                )
            ]
        self.stdout.write(
            f"Zachová {len(organizations)} organizací a {len(memberships)} členství, "
            f"smaže {len(tables)} tabulek a {len(files)} nahraných souborů."
        )
        for org_id, name, token in organizations:
            self.stdout.write(f"  {org_id}: {name} ({token})")
        if not execute:
            self.stdout.write("Nic se nezměnilo. Spusť znovu s --execute.")
            return

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DROP TABLE " + ", ".join(f'"{t}"' for t in tables) + " CASCADE")
                cursor.execute("DELETE FROM django_migrations WHERE app = ANY(%s)", [APPS])
            call_command("migrate", verbosity=0)

            from organizations.models import Membership, Organization

            new_ids = {}
            for org_id, name, token in organizations:
                new_ids[org_id] = Organization.objects.create(name=name, inbound_token=token).pk
            for org_id, user_id, role, created_at, invited_at, invited_by_id in memberships:
                membership = Membership.objects.create(
                    organization_id=new_ids[org_id],
                    user_id=user_id,
                    role=role,
                    invited_at=invited_at,
                    invited_by_id=invited_by_id,
                )
                Membership.objects.filter(pk=membership.pk).update(created_at=created_at)
        # Files last: if anything above failed, the rows that point to them are still there.
        for path in files:
            default_storage.delete(path)
        for org_id, name, _ in organizations:
            self.stdout.write(f"  {name}: {org_id} → {new_ids[org_id]}")
        self.stdout.write(self.style.SUCCESS("Hotovo: databáze má UUID klíče."))
