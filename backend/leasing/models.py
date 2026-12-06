import builtins
import datetime as dt
import uuid

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.db import models
from django.db.models import F, Func, Q

from config.ids import uuid_pk
from core.dates import add_months, due_date_in, month_start
from organizations.models import Organization


class DateRange(Func):
    """daterange(lower, upper, '[]') with an open upper bound when `upper` is NULL."""

    function = "DATERANGE"
    output_field = DateRangeField()


class Property(models.Model):
    """The rented thing itself: a flat, garage or parking space at an address."""

    id = uuid_pk()

    class Kind(models.TextChoices):
        FLAT = "flat", "Byt"
        HOUSE = "house", "Dům"
        GARAGE = "garage", "Garáž"
        PARKING = "parking", "Parkovací stání"
        COMMERCIAL = "commercial", "Nebytový prostor"
        OTHER = "other", "Jiné"

    class Status(models.TextChoices):
        ACTIVE = "active", "V nabídce"
        INACTIVE = "inactive", "Mimo provoz"

    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="properties"
    )
    name = models.CharField("název", max_length=200)
    address = models.CharField("adresa", max_length=300, blank=True)
    kind = models.CharField("typ", max_length=20, choices=Kind.choices, default=Kind.FLAT)
    status = models.CharField("stav", max_length=20, choices=Status.choices, default=Status.ACTIVE)
    # Parameters for listings. Asking amounts are in haléře like everything else.
    area = models.DecimalField("plocha (m²)", max_digits=7, decimal_places=1, null=True, blank=True)
    layout = models.CharField("dispozice", max_length=20, blank=True)
    floor = models.SmallIntegerField("podlaží", null=True, blank=True)
    asking_rent = models.BigIntegerField("nabízené nájemné", null=True, blank=True)
    asking_services = models.BigIntegerField("nabízené zálohy", null=True, blank=True)
    available_from = models.DateField("volné od", null=True, blank=True)
    description = models.TextField("popis", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "nemovitost"
        verbose_name_plural = "nemovitosti"
        ordering = ["name", "id"]

    def __str__(self) -> str:
        return self.name


def property_photo_path(photo: "PropertyPhoto", filename: str) -> str:
    # Random names: a path alone never reveals or guesses another photo.
    return f"properties/{photo.organization_id}/{photo.property_id}/{uuid.uuid4().hex}.jpg"


class PropertyPhoto(models.Model):
    """A photo of a property, stored privately and served only through the API."""

    id = uuid_pk()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField("fotka", upload_to=property_photo_path)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    position = models.PositiveIntegerField("pořadí", default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "fotka nemovitosti"
        verbose_name_plural = "fotky nemovitostí"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return f"{self.property} #{self.position}"


class Tenant(models.Model):
    """A person renting from the organization. Linked to leases, not directly to properties."""

    class IdKind(models.TextChoices):
        BIRTH_NUMBER = "birth_number", "Rodné číslo"
        PASSPORT = "passport", "Pas"

    id = uuid_pk()

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="tenants")
    name = models.CharField("jméno a příjmení", max_length=200)
    email = models.EmailField("e-mail", blank=True)
    phone = models.CharField("telefon", max_length=30, blank=True)
    # Details for the lease contract (#59), all optional. The identity document is sensitive:
    # only managers see it, in the tenant's detail.
    birth_date = models.DateField("datum narození", null=True, blank=True)
    id_kind = models.CharField("druh dokladu", max_length=20, choices=IdKind.choices, blank=True)
    id_number = models.CharField("číslo dokladu", max_length=30, blank=True)
    permanent_address = models.CharField("trvalé bydliště", max_length=300, blank=True)
    delivery_address = models.CharField(
        "adresa pro doručování",
        max_length=300,
        blank=True,
        help_text="Prázdná znamená trvalé bydliště.",
    )
    vat_payer = models.BooleanField("plátce DPH", default=False)
    # Payments without a VS from this account are credited to this tenant's lease (#77).
    # Stored normalized (19-2000145399/0800); a Czech IBAN is converted on input.
    payment_account = models.CharField("účet, ze kterého platí", max_length=50, blank=True)
    # E-mails the tenant opted out of in the portal (#44); only kinds the organization sends.
    notify_payment_received = models.BooleanField("e-mail: platba přijata", default=True)
    notify_extra_charge = models.BooleanField("e-mail: mimořádný předpis", default=True)
    note = models.TextField("interní poznámka", blank=True)
    # Tenant portal: the account this person logs in with (the same user may rent from
    # several organizations) and when the last invitation went out.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tenant_profiles",
        verbose_name="účet v portálu",
    )
    portal_invited_at = models.DateTimeField("pozvánka do portálu", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "nájemník"
        verbose_name_plural = "nájemníci"
        ordering = ["name", "id"]

    def __str__(self) -> str:
        return self.name


class Lease(models.Model):
    id = uuid_pk()

    class Status(models.TextChoices):
        DRAFT = "draft", "Koncept"
        ACTIVE = "active", "Aktivní"
        ENDED = "ended", "Ukončená"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="leases")
    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="leases")
    # The one tenant the app talks to: e-mails, the portal, signatures, payments. Other people
    # renting together are the lease's co-tenants, data of this lease only (#78).
    tenant = models.ForeignKey(
        Tenant, on_delete=models.PROTECT, related_name="leases", verbose_name="nájemník"
    )
    start_date = models.DateField("začátek")
    end_date = models.DateField("konec", null=True, blank=True)
    status = models.CharField("stav", max_length=20, choices=Status.choices, default=Status.DRAFT)
    due_day = models.PositiveSmallIntegerField("den splatnosti", default=15)
    variable_symbol = models.CharField("variabilní symbol", max_length=10, blank=True)
    bank_account = models.CharField("cílový účet", max_length=50, blank=True)
    payment_reference = models.CharField("platební reference", max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "nájemní smlouva"
        verbose_name_plural = "nájemní smlouvy"
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(due_day__gte=1) & Q(due_day__lte=31), name="lease_due_day_valid"
            ),
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(end_date__gte=F("start_date")),
                name="lease_end_after_start",
            ),
            # One VS per organization, compared without leading zeros like the bank matching
            # (banking.services._vs); empty is allowed (#63).
            models.UniqueConstraint(
                F("organization"),
                Func(F("variable_symbol"), models.Value("0"), function="LTRIM"),
                condition=~Q(variable_symbol=""),
                name="lease_variable_symbol_unique",
                violation_error_message="Tento variabilní symbol už má jiná smlouva.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.property.name} · {self.tenant_names}"

    def charge_due_date(self, period: dt.date) -> dt.date:
        """When the charges for the month `period` are due. Rent is paid a month ahead: January
        is due on the due day in December. The first month is due on the day the lease starts."""
        if period <= month_start(self.start_date):
            return self.start_date
        return max(due_date_in(add_months(period, -1), self.due_day), self.start_date)

    def periods_to_issue(self, today: dt.date) -> list[dt.date]:
        """Months whose charges should exist by `today`: this month and the next one, which is
        issued on the 1st so it exists before its due day in this month."""
        months = [month_start(today), add_months(today, 1)]
        last = month_start(self.end_date) if self.end_date else None
        return [m for m in months if m >= month_start(self.start_date) and (not last or m <= last)]

    # `property` is a field on this model, so the decorator comes from builtins.
    @builtins.property
    def tenant_names(self) -> str:
        """The tenant, then the co-tenants, as the contract lists them."""
        return ", ".join([self.tenant.name, *(c.name for c in self.co_tenants.all())])


class LeaseCoTenant(models.Model):
    """Another person renting together with the tenant (#78): only details for the contract,
    e.g. for a residence permit. Not a tenant of the organization; no portal, no e-mails."""

    id = uuid_pk()
    lease = models.ForeignKey(Lease, on_delete=models.CASCADE, related_name="co_tenants")
    position = models.PositiveSmallIntegerField("pořadí", default=0)
    name = models.CharField("jméno a příjmení", max_length=200)
    email = models.EmailField("e-mail", blank=True)
    phone = models.CharField("telefon", max_length=30, blank=True)
    birth_date = models.DateField("datum narození", null=True, blank=True)
    id_kind = models.CharField(
        "druh dokladu", max_length=20, choices=Tenant.IdKind.choices, blank=True
    )
    id_number = models.CharField("číslo dokladu", max_length=30, blank=True)
    permanent_address = models.CharField("trvalé bydliště", max_length=300, blank=True)
    delivery_address = models.CharField("adresa pro doručování", max_length=300, blank=True)
    vat_payer = models.BooleanField("plátce DPH", default=False)

    class Meta:
        verbose_name = "další nájemník"
        verbose_name_plural = "další nájemníci"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.name


class Amendment(models.Model):
    id = uuid_pk()

    class Status(models.TextChoices):
        DRAFT = "draft", "Koncept"
        CONFIRMED = "confirmed", "Potvrzený"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="amendments")
    label = models.CharField("označení", max_length=100)
    signed_on = models.DateField("datum podpisu", null=True, blank=True)
    effective_from = models.DateField("účinnost od")
    status = models.CharField("stav", max_length=20, choices=Status.choices, default=Status.DRAFT)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "dodatek"
        verbose_name_plural = "dodatky"
        ordering = ["effective_from", "pk"]

    def __str__(self) -> str:
        return f"{self.label} ({self.lease})"


class ChargeRule(models.Model):
    """A recurring monthly item. A rate change is a new version with the same `item_key`."""

    id = uuid_pk()

    class Kind(models.TextChoices):
        RENT = "rent", "Nájemné"
        ADVANCE = "advance", "Záloha na služby"
        EXTRA_RENT = "extra_rent", "Nájemné za další nemovitost"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="charge_rules")
    item_key = models.SlugField(
        "klíč položky",
        max_length=50,
        help_text="Stejný klíč spojuje verze téže položky, např. rent nebo advance-water.",
    )
    kind = models.CharField("typ", max_length=20, choices=Kind.choices)
    label = models.CharField("popis", max_length=200)
    # An extra rented property on the same lease, e.g. a garage next to the flat.
    property = models.ForeignKey(
        Property, on_delete=models.PROTECT, null=True, blank=True, related_name="charge_rules"
    )
    amount = models.BigIntegerField("částka v haléřích")
    valid_from = models.DateField("platnost od")
    valid_to = models.DateField("platnost do", null=True, blank=True)
    amendment = models.ForeignKey(
        Amendment, on_delete=models.PROTECT, null=True, blank=True, related_name="charge_rules"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "pravidlo předpisu"
        verbose_name_plural = "pravidla předpisu"
        ordering = ["item_key", "valid_from"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="charge_rule_amount_positive"),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="charge_rule_valid_range",
            ),
            ExclusionConstraint(
                name="charge_rule_no_overlap",
                expressions=[
                    ("lease", RangeOperators.EQUAL),
                    ("item_key", RangeOperators.EQUAL),
                    (
                        DateRange("valid_from", "valid_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} {self.valid_from}–{self.valid_to or '…'}"


class AmendmentChange(models.Model):
    """One structured change inside an amendment."""

    id = uuid_pk()

    class Kind(models.TextChoices):
        SET_AMOUNT = "set_amount", "Změna sazby"
        ADD_ITEM = "add_item", "Nová položka (např. stání)"

    amendment = models.ForeignKey(Amendment, on_delete=models.CASCADE, related_name="changes")
    kind = models.CharField("typ změny", max_length=20, choices=Kind.choices)
    item_key = models.SlugField("klíč položky", max_length=50)
    charge_kind = models.CharField(
        "typ položky", max_length=20, choices=ChargeRule.Kind.choices, blank=True
    )
    label = models.CharField("popis", max_length=200, blank=True)
    property = models.ForeignKey(Property, on_delete=models.PROTECT, null=True, blank=True)
    amount = models.BigIntegerField("nová částka v haléřích")
    valid_to = models.DateField("platnost do", null=True, blank=True)

    class Meta:
        verbose_name = "změna v dodatku"
        verbose_name_plural = "změny v dodatku"
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="amendment_change_amount_pos"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.item_key}"


def lease_document_path(document: "LeaseDocument", filename: str) -> str:
    # Random name with the verified extension: the path never reveals the original file name.
    folder = f"documents/{document.organization_id}/{document.lease_id}"
    return f"{folder}/{uuid.uuid4().hex}.{document.extension}"


class LeaseDocument(models.Model):
    """A file belonging to a lease (contract, amendment, handover report, settlement…).

    Stored privately and downloaded only through the API after a permission check. The
    original file name is kept for the download. `published` marks what the tenant will see
    in the portal; nothing is shown to tenants until the portal exists.
    """

    id = uuid_pk()

    class Kind(models.TextChoices):
        CONTRACT = "contract", "Nájemní smlouva"
        AMENDMENT = "amendment", "Dodatek"
        HANDOVER = "handover", "Předávací protokol"
        SETTLEMENT = "settlement", "Vyúčtování"
        OTHER = "other", "Jiný dokument"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="documents")
    amendment = models.ForeignKey(
        "Amendment", on_delete=models.SET_NULL, null=True, blank=True, related_name="documents"
    )
    kind = models.CharField("typ", max_length=20, choices=Kind.choices, default=Kind.OTHER)
    title = models.CharField("název", max_length=200)
    file = models.FileField("soubor", upload_to=lease_document_path, max_length=255)
    original_name = models.CharField("původní název souboru", max_length=255)
    extension = models.CharField(max_length=10)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField("velikost v bajtech")
    published = models.BooleanField("zveřejněno nájemníkovi", default=False)
    uploaded_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "dokument ke smlouvě"
        verbose_name_plural = "dokumenty ke smlouvám"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title
