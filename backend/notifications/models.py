"""What the app e-mailed for an organization, and reminders to debtors (#44)."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from config.ids import uuid_pk
from leasing.models import Lease
from organizations.models import Organization


class Kind(models.TextChoices):
    MEMBER_INVITE = "member_invite", "Pozvánka do organizace"
    PORTAL_INVITE = "portal_invite", "Pozvánka do portálu"
    PASSWORD_RESET = "password_reset", "Obnova hesla"
    SIGNATURE_REQUEST = "signature_request", "Žádost o podpis"
    SIGNED_DOCUMENT = "signed_document", "Podepsaný dokument"
    PAYMENT_RECEIVED = "payment_received", "Platba přijata"
    EXTRA_CHARGE = "extra_charge", "Mimořádný předpis"
    SETTLEMENT = "settlement", "Vyúčtování"
    REMINDER = "reminder", "Upomínka"
    BANK_REVIEW = "bank_review", "Platba ke kontrole"
    BANK_AUTO = "bank_auto", "Platba připsána automaticky"
    TENANT_SIGNED = "tenant_signed", "Nájemník podepsal nebo odmítl"


class SentEmail(models.Model):
    """One e-mail the app sent (or failed to send). Shown to the organization's managers."""

    id = uuid_pk()

    class Status(models.TextChoices):
        SENT = "sent", "Odesláno"
        FAILED = "failed", "Chyba odeslání"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    lease = models.ForeignKey(Lease, on_delete=models.SET_NULL, null=True, blank=True)
    kind = models.CharField("druh", max_length=30, choices=Kind.choices, blank=True)
    recipients = models.CharField("příjemci", max_length=1000)
    subject = models.CharField("předmět", max_length=300)
    status = models.CharField("stav", max_length=10, choices=Status.choices)
    error = models.CharField("chyba", max_length=500, blank=True)
    created_at = models.DateTimeField("odesláno", auto_now_add=True)

    class Meta:
        verbose_name = "odeslaný e-mail"
        verbose_name_plural = "odeslané e-maily"
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["organization", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.subject}"


class Reminder(models.Model):
    """A reminder to a tenant in debt: proposed by the daily job, sent after a manager approves."""

    id = uuid_pk()

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Čeká na odeslání"
        SENDING = "sending", "Odesílá se"  # Left so only when the outcome is unclear.
        SENT = "sent", "Odesláno"
        FAILED = "failed", "Chyba odeslání"
        DISMISSED = "dismissed", "Zamítnuto"
        PAID = "paid", "Zaplaceno před odesláním"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="reminders")
    status = models.CharField("stav", max_length=20, choices=Status.choices)
    overdue = models.BigIntegerField("dluh po splatnosti v haléřích")
    oldest_due = models.DateField("nejstarší splatnost")
    proposed_on = models.DateField("navrženo dne")
    decided_at = models.DateTimeField("vyřízeno", null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    sent_at = models.DateTimeField("odesláno", null=True, blank=True)
    note = models.CharField("poznámka", max_length=300, blank=True)

    class Meta:
        verbose_name = "upomínka"
        verbose_name_plural = "upomínky"
        ordering = ["-proposed_on", "-pk"]
        constraints = [
            # The daily job can run any number of times: one open reminder per lease.
            models.UniqueConstraint(
                fields=["lease"],
                condition=Q(status__in=["proposed", "sending", "failed"]),
                name="reminder_one_open_per_lease",
            ),
            models.CheckConstraint(condition=Q(overdue__gt=0), name="reminder_overdue_positive"),
        ]

    def __str__(self) -> str:
        return f"Upomínka {self.lease} {self.proposed_on}"
