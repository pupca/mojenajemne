import secrets

from django.db import migrations, models

import organizations.models

ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"


def fill_tokens(apps, schema_editor):
    Organization = apps.get_model("organizations", "Organization")
    taken = set()
    for org in Organization.objects.all():
        token = "".join(secrets.choice(ALPHABET) for _ in range(10))
        while token in taken:
            token = "".join(secrets.choice(ALPHABET) for _ in range(10))
        taken.add(token)
        org.inbound_token = token
        org.save(update_fields=["inbound_token"])


class Migration(migrations.Migration):
    dependencies = [("organizations", "0002_membership_invitation")]

    operations = [
        migrations.AddField(
            model_name="organization",
            name="inbound_token",
            field=models.CharField(max_length=20, null=True, verbose_name="adresa pro avíza"),
        ),
        migrations.RunPython(fill_tokens, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="organization",
            name="inbound_token",
            field=models.CharField(
                default=organizations.models.new_inbound_token,
                max_length=20,
                unique=True,
                verbose_name="adresa pro avíza",
            ),
        ),
    ]
