"""Tenants and their portal invitations."""

import datetime as dt
import re

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from banking import accounts
from core import bank
from portal import invites

from ..models import (
    Lease,
    LeaseCoTenant,
    Tenant,
)
from .common import (
    LEASES_FOR_SUMMARY,
    Conflict,
    OrgModelViewSet,
    is_current,
    lease_summary,
    missing_contact_fields,
)

DETAIL_FIELDS = [
    "birth_date",
    "id_kind",
    "id_number",
    "permanent_address",
    "delivery_address",
    "vat_payer",
]
# Shown only in the tenant's detail, not in lists.
SENSITIVE_FIELDS = ["birth_date", "id_kind", "id_number"]


def birth_date_from_rc(digits: str) -> dt.date | None:
    """The birth date in a rodné číslo (RRMMDD + 3 or 4 digits); None when it is no date.

    Women have 50 added to the month; since 2004 the month may also carry +20 (+70 for women).
    Nine digits: 1900–1953. Ten digits: 54–99 → 1954–1999, 00–53 → 2000–2053.
    """
    yy, mm, dd = int(digits[:2]), int(digits[2:4]), int(digits[4:6])
    if len(digits) == 9:
        year = 1900 + yy
    else:
        year = 1900 + yy if yy >= 54 else 2000 + yy
    if mm > 50:
        mm -= 50
    if mm > 20 and len(digits) == 10 and year >= 2004:
        mm -= 20
    try:
        return dt.date(year, mm, dd)
    except ValueError:
        return None


def clean_identity(attrs: dict, instance=None) -> dict:
    """Rodné číslo in the form 123456/7890; a document number needs its kind."""
    kind = attrs.get("id_kind", getattr(instance, "id_kind", ""))
    number = attrs.get("id_number", getattr(instance, "id_number", "")).strip()
    if not number:
        if "id_number" in attrs or "id_kind" in attrs:
            attrs["id_kind"], attrs["id_number"] = "", ""
        return attrs
    if not kind:
        raise serializers.ValidationError(
            {"id_kind": "Vyberte, jestli jde o rodné číslo, nebo pas."}
        )
    if kind == Tenant.IdKind.BIRTH_NUMBER:
        digits = re.sub(r"[\s/]", "", number)
        if not re.fullmatch(r"\d{9,10}", digits):
            raise serializers.ValidationError(
                {"id_number": "Rodné číslo má tvar 123456/7890 (9 nebo 10 číslic)."}
            )
        born = birth_date_from_rc(digits)
        if born is None:
            raise serializers.ValidationError(
                {"id_number": "Rodné číslo neobsahuje platné datum narození."}
            )
        number = f"{digits[:6]}/{digits[6:]}"
        current = attrs["birth_date"] if "birth_date" in attrs else instance and instance.birth_date
        if not current:
            attrs["birth_date"] = born  # Filled in from the rodné číslo (#62).
    attrs["id_kind"], attrs["id_number"] = kind, number
    return attrs


class TenantSerializer(serializers.ModelSerializer):
    leases = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = [
            "id",
            "name",
            "email",
            "phone",
            *DETAIL_FIELDS,
            "payment_account",
            "notify_payment_received",
            "notify_extra_charge",
            "note",
            "leases",
            "outstanding",
            "overdue",
            "portal_status",
            "portal_invited_at",
        ]
        # The tenant's own choice in the portal (#44): managers see it, never change it.
        read_only_fields = ["portal_invited_at", "notify_payment_received", "notify_extra_charge"]

    portal_status = serializers.SerializerMethodField()

    def get_portal_status(self, obj) -> str:
        return invites.portal_status(obj)

    def validate_payment_account(self, value):
        value = value.strip()
        if not value:
            return ""
        try:
            bank.czech_account_to_iban(value)
        except bank.BankAccountError as exc:
            raise serializers.ValidationError(
                f"{exc} Zadejte účet jako 19-2000145399/0800 nebo český IBAN."
            ) from exc
        return accounts.normalize(value)

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte jméno a příjmení.")
        return value.strip()

    def to_representation(self, instance):
        data = super().to_representation(instance)
        view = self.context.get("view")
        if view is not None and getattr(view, "action", None) == "list":
            for key in SENSITIVE_FIELDS:
                data.pop(key, None)
        return data

    def validate(self, attrs):
        attrs = clean_identity(attrs, self.instance)
        if self.instance is not None and self.instance.leases.exists():
            keys = ("email", "phone")
            merged = {key: attrs.get(key, getattr(self.instance, key)) for key in keys}
            if errors := missing_contact_fields(merged):
                raise serializers.ValidationError(errors)
        return attrs

    def _balances(self):
        # Filled by the viewset for lists; a single object computes its own.
        return self.context.get("balances") or {}

    def _totals(self, obj, key):
        balances = self._balances()
        if not balances:
            from ledger.services import balances_by_lease

            balances = balances_by_lease([lease.id for lease in obj.leases.all()])
        return sum(balances.get(lease.id, {}).get(key, 0) for lease in obj.leases.all())

    def get_leases(self, obj):
        today = timezone.localdate()
        return [
            {**lease_summary(lease), "current": is_current(lease, today)}
            for lease in obj.leases.all()
        ]

    def get_outstanding(self, obj):
        return self._totals(obj, "outstanding")

    def get_overdue(self, obj):
        return self._totals(obj, "overdue")


class NewTenantSerializer(serializers.Serializer):
    """A tenant created together with a lease."""

    name = serializers.CharField(max_length=200)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    birth_date = serializers.DateField(required=False, allow_null=True)
    id_kind = serializers.ChoiceField(
        choices=Tenant.IdKind.choices, required=False, allow_blank=True
    )
    id_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    permanent_address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    delivery_address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    vat_payer = serializers.BooleanField(required=False)

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte jméno a příjmení.")
        return value.strip()

    def validate(self, attrs):
        return clean_identity(attrs)


class CoTenantSerializer(serializers.ModelSerializer):
    """Another person renting together with the tenant: contract details only (#78)."""

    id = serializers.UUIDField(read_only=True)

    class Meta:
        model = LeaseCoTenant
        fields = ["id", "name", "email", "phone", *DETAIL_FIELDS]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte jméno a příjmení.")
        return value.strip()

    def validate(self, attrs):
        return clean_identity(attrs)


class TenantViewSet(OrgModelViewSet):
    model = Tenant
    serializer_class = TenantSerializer

    def get_queryset(self):
        return super().get_queryset().prefetch_related(LEASES_FOR_SUMMARY)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if getattr(self, "action", None) == "list":
            from ledger.services import balances_by_lease

            ids = Lease.objects.filter(organization=self.organization).values_list("id", flat=True)
            context["balances"] = balances_by_lease(ids)
        return context

    @action(detail=True, methods=["post"], url_path="portal-invite")
    def portal_invite(self, request, *args, **kwargs):
        """Gives the tenant access to the tenant portal and e-mails how to log in."""
        tenant = self.get_object()
        if not tenant.leases.exists():
            return Response(
                {"detail": "Do portálu se zve nájemník se smlouvou."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            invites.invite(tenant)
        except invites.InviteError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        tenant.refresh_from_db()
        return Response(self.get_serializer(tenant).data)

    def perform_destroy(self, instance):
        if instance.leases.exists():
            raise Conflict("Nájemníka se smlouvou nelze smazat, patří do historie nájmů.")
        instance.delete()
