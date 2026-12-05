"""Fresh database for an e2e run, copied from a migrated template in about a second.

Run with DATABASE_URL pointing at the e2e database (its name must end with `_e2e`), never the
development one. The template `<name>_tpl` is rebuilt only when a migration file changes.
"""

import hashlib

import psycopg
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from psycopg import sql


def migrations_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted(settings.BASE_DIR.glob("*/migrations/*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


class Command(BaseCommand):
    help = "Připraví čistou databázi pro e2e testy (jen pro vývoj a CI)."

    def handle(self, *args, **options):
        db = connections["default"]
        name = db.settings_dict["NAME"]
        if not name.endswith("_e2e"):
            raise CommandError(f"Databáze {name} nekončí na _e2e; vývojová data nemažu.")
        template = f"{name}_tpl"
        digest = migrations_digest()
        db.close()
        params = db.settings_dict
        with psycopg.connect(
            dbname="postgres",
            host=params["HOST"] or None,
            port=params["PORT"] or None,
            user=params["USER"] or None,
            password=params["PASSWORD"] or None,
            autocommit=True,
        ) as admin:
            row = admin.execute(
                "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
                [template],
            ).fetchone()
            if row is None or row[0] != digest:
                self.stdout.write("Migrace se změnily, připravuji šablonu e2e databáze…")
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                        sql.Identifier(template)
                    )
                )
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(template)))
                self._migrate(db, template)
                admin.execute(
                    sql.SQL("COMMENT ON DATABASE {} IS {}").format(
                        sql.Identifier(template), sql.Literal(digest)
                    )
                )
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                    sql.Identifier(name), sql.Identifier(template)
                )
            )
        self.stdout.write(self.style.SUCCESS(f"Databáze {name} je připravená."))

    def _migrate(self, db, template: str) -> None:
        name = db.settings_dict["NAME"]
        db.settings_dict["NAME"] = template
        try:
            call_command("migrate", verbosity=0)
        finally:
            db.close()
            db.settings_dict["NAME"] = name
