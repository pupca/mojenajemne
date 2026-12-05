import datetime as dt
import threading

import pytest
from django.db import IntegrityError, connection, transaction

from core.bank import BankAccountError, czech_account_to_iban
from core.dates import due_date_in
from leasing.models import ChargeRule
from ledger import services
from ledger.models import Charge


def test_due_date_is_clamped_to_month_end():
    assert due_date_in(dt.date(2027, 2, 1), 31) == dt.date(2027, 2, 28)


def test_overlapping_rule_versions_are_rejected_by_the_database(pilot):
    with pytest.raises(IntegrityError), transaction.atomic():
        ChargeRule.objects.create(
            organization=pilot["org"],
            lease=pilot["lease"],
            item_key="rent",
            kind="rent",
            label="Nájemné",
            amount=1,
            valid_from=dt.date(2027, 1, 1),
        )


@pytest.mark.django_db(transaction=True)
def test_concurrent_generation_creates_one_set(pilot):
    lease = pilot["lease"]
    errors = []

    def run():
        try:
            services.generate_charges(lease, dt.date(2026, 12, 1))
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert Charge.objects.filter(lease=lease).count() == 2


def test_account_validation():
    assert czech_account_to_iban("19-2000145399/0800") == "CZ6508000000192000145399"
    with pytest.raises(BankAccountError):
        czech_account_to_iban("19-2000145398/0800")
