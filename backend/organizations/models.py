import secrets

from django.conf import settings
from django.db import models

from config.ids import uuid_pk


def new_inbound_token() -> str:
    """Random local part of the organization's address for bank notices; never the ID."""
    alphabet = "abcdefghijkmnpqrstuvwxyz23456789"  # No 0/o, 1/l: easy to retype.
    return "".join(secrets.choice(alphabet) for _ in range(10))


class Organization(models.Model):
    id = uuid_pk()
    name = models.CharField("název", max_length=200)
    default_due_day = models.PositiveSmallIntegerField("výchozí den splatnosti", default=15)
    inbound_token = models.CharField(
        "adresa pro avíza", max_length=20, unique=True, default=new_inbound_token
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Pozastavení (#91): set by a superadmin. Nobody reaches it, jobs skip it, data stays.
    suspended_at = models.DateTimeField("pozastavena", null=True, blank=True)
    suspended_reason = models.CharField("důvod pozastavení", max_length=300, blank=True)
    # Notifications (#44). E-mails to tenants the owner allows; a tenant can still opt out.
    notify_tenant_payment_received = models.BooleanField("nájemníkům: platba přijata", default=True)
    reminders_enabled = models.BooleanField("upomínky dlužníkům", default=False)
    reminder_after_days = models.PositiveSmallIntegerField(
        "upomínka po splatnosti (dny)", default=7
    )
    reminder_repeat_days = models.PositiveSmallIntegerField(
        "opakovat upomínku po (dnech)", default=14
    )

    # Landlord profile (#100): who the tenants rent from. Shown in the portal and e-mails.
    class LandlordKind(models.TextChoices):
        PERSON = "person", "Fyzická osoba"
        COMPANY = "company", "Firma"

    landlord_kind = models.CharField(
        "pronajímatel je", max_length=10, choices=LandlordKind.choices, default=LandlordKind.PERSON
    )
    landlord_name = models.CharField("jméno nebo název pronajímatele", max_length=200, blank=True)
    ico = models.CharField("IČ", max_length=8, blank=True)
    dic = models.CharField("DIČ", max_length=14, blank=True)
    address = models.CharField("adresa", max_length=300, blank=True)
    contact_email = models.EmailField("e-mail", blank=True)
    contact_phone = models.CharField("telefon", max_length=30, blank=True)

    class Meta:
        verbose_name = "organizace"
        verbose_name_plural = "organizace"

    def __str__(self) -> str:
        return self.name

    @property
    def landlord_display_name(self) -> str:
        return self.landlord_name or self.name

    @property
    def inbound_address(self) -> str:
        return f"{self.inbound_token}@{settings.INBOUND_EMAIL_DOMAIN}"


class Membership(models.Model):
    id = uuid_pk()

    class Role(models.TextChoices):
        OWNER = "owner", "Vlastník organizace"
        MANAGER = "manager", "Správce"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField("role", max_length=20, choices=Role.choices, default=Role.MANAGER)
    created_at = models.DateTimeField(auto_now_add=True)
    invited_at = models.DateTimeField("pozvánka odeslána", null=True, blank=True)
    # The manager's own e-mails (#44).
    notify_bank_review = models.BooleanField("platba čeká ke kontrole", default=True)
    notify_bank_auto = models.BooleanField("platba připsána automaticky", default=False)
    notify_tenant_signed = models.BooleanField("nájemník podepsal nebo odmítl", default=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="pozval",
    )

    class Meta:
        verbose_name = "členství"
        verbose_name_plural = "členství"
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="unique_membership"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.get_role_display()})"


class Contact(models.Model):
    """A contact person of the landlord (#100); not necessarily someone with an account."""

    id = uuid_pk()
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="contacts"
    )
    name = models.CharField("jméno", max_length=150)
    role = models.CharField("role", max_length=100, blank=True)
    phone = models.CharField("telefon", max_length=30, blank=True)
    email = models.EmailField("e-mail", blank=True)
    public = models.BooleanField("ukázat nájemníkům", default=True)
    position = models.PositiveSmallIntegerField("pořadí", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "kontaktní osoba"
        verbose_name_plural = "kontaktní osoby"
        ordering = ["position", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(phone="", email=""), name="contact_phone_or_email"
            ),
        ]

    def __str__(self) -> str:
        return self.name
