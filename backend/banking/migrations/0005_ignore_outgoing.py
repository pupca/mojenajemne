"""Outgoing payments never wait in the queue (#135): those waiting now are set aside."""

from django.db import migrations
from django.utils import timezone

REASON = "Odchozí platba, s nájmem nesouvisí."


def ignore_outgoing(apps, schema_editor):
    BankTransaction = apps.get_model("banking", "BankTransaction")
    BankTransaction.objects.filter(direction="out", status__in=["proposed", "review"]).update(
        status="ignored", decided_at=timezone.now(), reason=REASON
    )


class Migration(migrations.Migration):
    dependencies = [("banking", "0004_rejectednotice")]

    operations = [migrations.RunPython(ignore_outgoing, migrations.RunPython.noop)]
