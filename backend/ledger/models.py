from django.conf import settings
from django.db import models
from django.db.models import Q

from config.ids import uuid_pk
from leasing.models import ChargeRule, Lease
from organizations.models import Organization


class Charge(models.Model):
    """Předpis: a concrete amount the tenant owes for an item and period."""

    id = uuid_pk()

    class Kind(models.TextChoices):
        RENT = "rent", "Nájemné"
        ADVANCE = "advance", "Záloha na služby"
        EXTRA_RENT = "extra_rent", "Nájemné za další nemovitost"
        ONE_OFF = "one_off", "Jednorázový předpis"
        OPENING_BALANCE = "opening_balance", "Počáteční dluh"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="charges")
    rule = models.ForeignKey(
        ChargeRule, on_delete=models.PROTECT, null=True, blank=True, related_name="charges"
    )
    kind = models.CharField("typ", max_length=20, choices=Kind.choices)
    label = models.CharField("popis", max_length=200)
    period = models.DateField("období", null=True, blank=True, help_text="První den měsíce.")
    due_date = models.DateField("splatnost")
    amount = models.BigIntegerField("částka v haléřích")
    note = models.TextField("podklad / poznámka", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta:
        verbose_name = "předpis"
        verbose_name_plural = "předpisy"
        ordering = ["due_date", "pk"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="charge_amount_positive"),
            # Re-running generation for a month can never create a second charge.
            models.UniqueConstraint(
                fields=["rule", "period"],
                condition=Q(rule__isnull=False),
                name="charge_unique_rule_period",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} {self.period or self.due_date}"


class Payment(models.Model):
    """Přijatá platba. Counts towards the lease total; mistakes are cancelled, not deleted."""

    id = uuid_pk()

    class Source(models.TextChoices):
        MANUAL = "manual", "Ruční zadání"
        BANK = "bank", "Z banky"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(
        Lease, on_delete=models.PROTECT, null=True, blank=True, related_name="payments"
    )
    source = models.CharField("zdroj", max_length=20, choices=Source.choices, default="manual")
    received_on = models.DateField("datum přijetí")
    amount = models.BigIntegerField("částka v haléřích")
    variable_symbol = models.CharField("variabilní symbol", max_length=10, blank=True)
    counter_account = models.CharField("protiúčet", max_length=50, blank=True)
    note = models.TextField("poznámka", blank=True)
    recorded_at = models.DateTimeField("zaznamenáno", auto_now_add=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    cancelled_at = models.DateTimeField("stornováno", null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    cancel_reason = models.CharField("důvod storna", max_length=300, blank=True)

    class Meta:
        verbose_name = "platba"
        verbose_name_plural = "platby"
        ordering = ["-received_on", "-pk"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(
                condition=Q(cancelled_at__isnull=True) | ~Q(cancel_reason=""),
                name="payment_cancel_has_reason",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.received_on} {self.amount / 100:.2f} Kč"


class Deposit(models.Model):
    """Jistota. Tracked on its own and never part of the lease balance (#42).

    One per lease. `received_on` is the day the money arrived (the bank's booking date when it
    came with a notice): the start for interest later (#84)."""

    id = uuid_pk()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="deposits")
    amount = models.BigIntegerField("částka v haléřích")
    due_date = models.DateField("splatnost", null=True, blank=True)
    received_on = models.DateField("přijato dne", null=True, blank=True)
    returned_on = models.DateField("vráceno dne", null=True, blank=True)
    returned_amount = models.BigIntegerField("vrácená částka v haléřích", null=True, blank=True)
    return_note = models.CharField("důvod nižšího vrácení", max_length=300, blank=True)
    note = models.TextField("poznámka", blank=True)

    class Meta:
        verbose_name = "jistota"
        verbose_name_plural = "jistoty"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="deposit_amount_positive"),
            models.UniqueConstraint(fields=["lease"], name="deposit_one_per_lease"),
            models.CheckConstraint(
                condition=Q(returned_on__isnull=True)
                | Q(
                    received_on__isnull=False,
                    returned_amount__isnull=False,
                    returned_amount__gte=0,
                    returned_amount__lte=models.F("amount"),
                ),
                name="deposit_returned_after_received",
            ),
        ]

    def __str__(self) -> str:
        return f"Jistota {self.amount / 100:.2f} Kč ({self.lease})"

    @property
    def status(self) -> str:
        if self.returned_on:
            return "returned"
        return "received" if self.received_on else "pending"


class Settlement(models.Model):
    """Vyúčtování (#130): the landlord's settlement of services as a file and its result.

    The app does not compute it. A nedoplatek becomes a one-off charge the tenant pays on its
    own; the regular charges stay untouched. A přeplatek is sent back to the tenant separately
    and never lowers the balance; the manager records when it was sent."""

    id = uuid_pk()

    class Result(models.TextChoices):
        DEBT = "debt", "Nedoplatek"
        REFUND = "refund", "Přeplatek"
        EVEN = "even", "Vyrovnáno"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="settlements")
    period = models.CharField("období", max_length=50)
    result = models.CharField("výsledek", max_length=10, choices=Result.choices)
    amount = models.BigIntegerField("částka v haléřích", default=0)
    document = models.OneToOneField(
        "leasing.LeaseDocument", on_delete=models.PROTECT, related_name="settlement"
    )
    # Unlinked when the charge is removed elsewhere (Administrace).
    charge = models.OneToOneField(
        Charge, on_delete=models.SET_NULL, null=True, blank=True, related_name="settlement"
    )
    refunded_on = models.DateField("přeplatek vrácen dne", null=True, blank=True)
    note = models.TextField("poznámka", blank=True)
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "vyúčtování"
        verbose_name_plural = "vyúčtování"
        ordering = ["-created_at", "-id"]
        constraints = [
            # One per period: a second submit (double click) cannot create a second charge.
            models.UniqueConstraint(fields=["lease", "period"], name="settlement_one_per_period"),
            models.CheckConstraint(
                condition=Q(result="even", amount=0) | (~Q(result="even") & Q(amount__gt=0)),
                name="settlement_amount_matches_result",
            ),
            models.CheckConstraint(
                condition=Q(refunded_on__isnull=True) | Q(result="refund"),
                name="settlement_refund_only_for_overpayment",
            ),
        ]

    def __str__(self) -> str:
        return f"Vyúčtování {self.period} ({self.lease})"
