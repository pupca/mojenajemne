"""Payments seen by the bank (notices now, statements later) before they become Payments."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from config.ids import uuid_pk
from leasing.models import Lease
from organizations.models import Organization


class BankTransaction(models.Model):
    id = uuid_pk()

    class Direction(models.TextChoices):
        IN = "in", "Příchozí"
        OUT = "out", "Odchozí"

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Návrh přiřazení"  # Before #77; new notices are not proposed.
        REVIEW = "review", "Ke kontrole"
        MATCHED = "matched", "Spárováno"
        IGNORED = "ignored", "Nesouvisí s nájmem"

    class Source(models.TextChoices):
        EMAIL = "email", "E-mailové avízo"
        UPLOAD = "upload", "Nahrané avízo"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    source = models.CharField("zdroj", max_length=20, choices=Source.choices)
    # Message-ID (or a hash of the e-mail without one): loading the same e-mail twice is a no-op.
    source_key = models.CharField("identifikátor zdroje", max_length=300)
    bank = models.CharField("banka", max_length=30)
    verified = models.BooleanField("ověřený podpis banky", default=False)
    direction = models.CharField("směr", max_length=3, choices=Direction.choices)
    amount = models.BigIntegerField("částka v haléřích")
    currency = models.CharField("měna", max_length=3, default="CZK")
    booked_on = models.DateField("datum zaúčtování")
    own_account = models.CharField("účet organizace", max_length=50)
    counter_account = models.CharField("protiúčet", max_length=50, blank=True)
    counter_name = models.CharField("protistrana", max_length=200, blank=True)
    variable_symbol = models.CharField("variabilní symbol", max_length=10, blank=True)
    bank_reference = models.CharField("kód transakce", max_length=50, blank=True)
    subject = models.CharField("předmět", max_length=300, blank=True)
    raw = models.TextField("původní zpráva")  # Untrusted input, shown only as text to managers.
    received_at = models.DateTimeField("přijato", auto_now_add=True)

    status = models.CharField("stav", max_length=20, choices=Status.choices)
    suggested_lease = models.ForeignKey(
        Lease, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reason = models.CharField("důvod", max_length=300, blank=True)
    # Credited by the rules without a manager (#77); `reason` says which rule.
    auto = models.BooleanField("připsáno automaticky", default=False)
    payment = models.OneToOneField(
        "ledger.Payment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_transaction",
    )
    # Matched as the lease's deposit received (#42) instead of a Payment.
    deposit = models.ForeignKey(
        "ledger.Deposit",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bank_transactions",
    )
    decided_at = models.DateTimeField("vyřízeno", null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = "bankovní transakce"
        verbose_name_plural = "bankovní transakce"
        ordering = ["-booked_on", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "source_key"], name="bank_tx_unique_source"
            ),
            # The bank's own transaction code: the same payment from another source.
            models.UniqueConstraint(
                fields=["organization", "bank", "bank_reference"],
                condition=~Q(bank_reference=""),
                name="bank_tx_unique_reference",
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="bank_tx_amount_positive"),
            models.CheckConstraint(
                condition=Q(status="matched", payment__isnull=False, deposit__isnull=True)
                | Q(status="matched", payment__isnull=True, deposit__isnull=False)
                | (~Q(status="matched") & Q(payment__isnull=True, deposit__isnull=True)),
                name="bank_tx_matched_has_payment",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.booked_on} {self.amount / 100:.2f} {self.currency} {self.counter_name}"


class RejectedNotice(models.Model):
    """An incoming notice the app refused (#94): kept for the platform administration.

    `raw` is untrusted input with personal and bank data; shown only as text to superadmins,
    and every view is audited. The same message is stored once (`digest` of its bytes)."""

    class Source(models.TextChoices):
        INBOX = "inbox", "Doručená pošta (SES)"
        IMAP = "imap", "Schránka IMAP"

    id = uuid_pk()
    created_at = models.DateTimeField("přijato", auto_now_add=True)
    last_seen_at = models.DateTimeField("naposledy načteno", auto_now=True)
    source = models.CharField("zdroj", max_length=10, choices=Source.choices)
    digest = models.CharField("otisk", max_length=64, unique=True)
    reason = models.CharField("důvod", max_length=300)
    subject = models.CharField("předmět", max_length=300, blank=True)
    sender = models.CharField("odesílatel", max_length=300, blank=True)
    # Found by the recipient address when possible; none for an unknown address.
    organization = models.ForeignKey(
        Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    raw = models.TextField("původní zpráva")
    resolved_at = models.DateTimeField("vyřízeno", null=True, blank=True)
    transaction = models.ForeignKey(
        BankTransaction, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        verbose_name = "odmítnuté avízo"
        verbose_name_plural = "odmítnutá avíza"
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.reason}"
