"""Administrace → smlouvy organizace (#121).

A separate admin API under /api/admin/organizations/<org_id>/leases/, more liberal than the
organization's own: a superadmin may move the start, change the property or status and delete a
lease that already has history (charges, payments, a deposit, documents). Checks that keep the
data consistent stay: the VS format and uniqueness, the due day, the end after the start, one lease
per property at a time. Works for suspended organizations too. Every change is audited.
"""

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from banking.models import BankTransaction
from leasing import services as leasing_services
from leasing.api.common import Conflict, OrgRelatedField
from leasing.api.leases import ChargeRuleSerializer, LeaseSerializer, unique_item_key, vs_conflict
from leasing.models import ChargeRule, Lease, LeaseDocument, Property
from ledger import services as ledger
from ledger.models import Charge, Deposit, Payment, Settlement
from notifications.models import Reminder
from organizations.models import Organization
from signing.models import SignatureRequest

from .api import IsSuperadmin
from .models import AuditEntry, record


def _cz(value) -> str:
    return f"{value.day}. {value.month}. {value.year}" if value else "bez konce"


def _kc(halere: int) -> str:
    return f"{halere / 100:,.2f} Kč".replace(",", " ").replace(".", ",")


def _name(lease: Lease) -> str:
    return f"{lease.property.name} · {lease.tenant_names}"


class OrganizationScope:
    """Resolves `self.organization` from the URL for a superadmin; suspended ones included."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # Permission first: 404 for non-superadmins.
        self.organization = get_object_or_404(Organization, pk=kwargs["org_id"])

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "organization": self.organization}

    def audit(self, action_, detail: str):
        record(
            action_,
            actor=self.request.user,
            organization=self.organization,
            detail=detail,
            request=self.request,
        )


class AdminLeaseSerializer(LeaseSerializer):
    """The app's lease serializer without the history locks: the status is editable too."""

    status = serializers.ChoiceField(choices=Lease.Status.choices, required=False)

    def validate(self, attrs):
        wanted = attrs.pop("status", None)  # The app refuses a status change here; we allow it.
        attrs = super().validate(attrs)
        if wanted is not None:
            attrs["status"] = wanted
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        Lease.objects.select_for_update().filter(pk=instance.pk).first()
        try:
            leasing_services.change_term(
                instance,
                validated_data.get("start_date", instance.start_date),
                validated_data.get("end_date", instance.end_date),
                property_changed=False,
                enforce=False,
            )
        except leasing_services.LeaseChangeError as exc:
            raise ValidationError({exc.field: [str(exc)]}) from exc
        co_tenants = validated_data.pop("co_tenants", None)
        with vs_conflict():
            lease = serializers.ModelSerializer.update(self, instance, validated_data)
        if co_tenants is not None:
            from leasing.api.leases import _set_co_tenants

            _set_co_tenants(lease, co_tenants)
        return lease


# Fields whose change goes into the audit detail, with how a value is shown.
AUDITED = {
    "property": ("nemovitost", lambda v: v.name if v else "—"),
    "start_date": ("začátek", _cz),
    "end_date": ("konec", _cz),
    "status": ("stav", lambda v: Lease.Status(v).label),
    "due_day": ("den splatnosti", str),
    "variable_symbol": ("VS", lambda v: v or "—"),
    "bank_account": ("účet", lambda v: v or "—"),
    "payment_reference": ("zpráva pro příjemce", lambda v: v or "—"),
}


def history(lease: Lease) -> dict:
    """What hangs on the lease: what deleting it removes."""
    payments = Payment.objects.filter(lease=lease)
    return {
        "charges": Charge.objects.filter(lease=lease).count(),
        "charged": Charge.objects.filter(lease=lease).aggregate(s=Sum("amount"))["s"] or 0,
        "payments": payments.count(),
        "paid": payments.filter(cancelled_at__isnull=True).aggregate(s=Sum("amount"))["s"] or 0,
        "bank_payments": payments.filter(bank_transaction__isnull=False).count(),
        "deposits": Deposit.objects.filter(lease=lease).count(),
        "documents": lease.documents.count(),
        "amendments": lease.amendments.count(),
        "reminders": Reminder.objects.filter(lease=lease).count(),
    }


def _back_to_queue(transactions, reason: str) -> int:
    return transactions.update(
        status=BankTransaction.Status.REVIEW,
        payment=None,
        deposit=None,
        auto=False,
        suggested_lease=None,
        decided_at=None,
        decided_by=None,
        reason=reason[:300],
    )


def purge(lease: Lease) -> dict:
    """Delete the lease with all its history, in one transaction. Bank notices credited to its
    payments or deposit go back to the review queue. Returns `history()` as it was."""
    lease = Lease.objects.select_for_update().select_related("property").get(pk=lease.pk)
    before = history(lease)
    reason = f"Smlouva {_name(lease)} byla smazána v administraci, avízo čeká na nové přiřazení."
    _back_to_queue(
        BankTransaction.objects.filter(Q(payment__lease=lease) | Q(deposit__lease=lease)), reason
    )
    Reminder.objects.filter(lease=lease).delete()
    Settlement.objects.filter(lease=lease).delete()
    Charge.objects.filter(lease=lease).delete()
    Payment.objects.filter(lease=lease).delete()
    Deposit.objects.filter(lease=lease).delete()
    documents = list(LeaseDocument.objects.filter(lease=lease))
    SignatureRequest.objects.filter(document__in=documents).delete()
    for document in documents:
        if document.file:
            storage, name = document.file.storage, document.file.name
            transaction.on_commit(lambda s=storage, n=name: s.delete(n))
        document.delete()
    lease.charge_rules.all().delete()
    lease.amendments.all().delete()
    lease.delete()
    return before


class LeaseViewSet(OrganizationScope, viewsets.ModelViewSet):
    permission_classes = [IsSuperadmin]
    serializer_class = AdminLeaseSerializer
    http_method_names = ["get", "patch", "post", "delete"]

    def get_queryset(self):
        return (
            Lease.objects.filter(organization=self.organization)
            .select_related("property", "tenant__user")
            .prefetch_related("charge_rules", "co_tenants")
            .order_by("property__name", "-start_date")
        )

    def list(self, request, *args, **kwargs):
        leases = list(self.get_queryset())
        balances = ledger.balances_by_lease([lease.pk for lease in leases])
        counts = dict(
            Charge.objects.filter(lease__in=leases)
            .values_list("lease")
            .annotate(n=Count("pk"))
            .values_list("lease", "n")
        )
        return Response(
            [
                {
                    "id": lease.id,
                    "property_name": lease.property.name,
                    "tenant_names": lease.tenant_names,
                    "start_date": lease.start_date,
                    "end_date": lease.end_date,
                    "status": lease.status,
                    "variable_symbol": lease.variable_symbol,
                    "charges": counts.get(lease.pk, 0),
                    **balances[lease.pk],
                }
                for lease in leases
            ]
        )

    def retrieve(self, request, *args, **kwargs):
        lease = self.get_object()
        balance = ledger.lease_balance(lease)
        properties = Property.objects.filter(organization=self.organization).order_by("name")
        return Response(
            {
                **self.get_serializer(lease).data,
                "organization": {"id": self.organization.id, "name": self.organization.name},
                "history": history(lease),
                "balance": {k: balance[k] for k in ("charged", "paid", "balance", "overdue")},
                "properties": [{"id": p.id, "name": p.name} for p in properties],
            }
        )

    def create(self, request, *args, **kwargs):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def partial_update(self, request, *args, **kwargs):
        lease = self.get_object()
        before = {key: getattr(lease, key) for key in AUDITED}
        serializer = self.get_serializer(lease, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            lease = serializer.save()
            changes = [
                f"{label} {show(before[key])} → {show(getattr(lease, key))}"
                for key, (label, show) in AUDITED.items()
                if getattr(lease, key) != before[key]
            ]
            if changes:
                self.audit(AuditEntry.Action.UPDATE_LEASE, f"{_name(lease)}: {', '.join(changes)}")
        return self.retrieve(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        lease = self.get_object()
        name = _name(lease)
        with transaction.atomic():
            removed = purge(lease)
            self.audit(
                AuditEntry.Action.DELETE_LEASE,
                f"{name} ({_cz(lease.start_date)} – {_cz(lease.end_date)}): "
                f"předpisy {removed['charges']} za {_kc(removed['charged'])}, "
                f"platby {removed['payments']} za {_kc(removed['paid'])}, "
                f"jistina {removed['deposits']}, dokumenty {removed['documents']}, "
                f"dodatky {removed['amendments']}, upomínky {removed['reminders']}",
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def start(self, request, *args, **kwargs):
        """A draft becomes active and gets its charges, as the app's start does."""
        lease = self.get_object()
        with transaction.atomic():
            try:
                created = ledger.start_lease(
                    lease, past=request.data.get("past", True) is not False
                )
            except ledger.LedgerError as exc:
                raise Conflict(str(exc)) from exc
            self.audit(
                AuditEntry.Action.START_LEASE, f"{_name(lease)}: vystaveno předpisů {created}"
            )
        return self.retrieve(request, *args, **kwargs)


class AdminChargeRuleSerializer(ChargeRuleSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)
    item_key = serializers.SlugField(max_length=50, required=False)

    def validate(self, attrs):
        lease = self.context["lease"]
        start = attrs.get("valid_from", getattr(self.instance, "valid_from", None))
        end = attrs.get("valid_to", getattr(self.instance, "valid_to", None))
        if start and end and end < start:
            raise ValidationError({"valid_to": "Platnost nesmí skončit před začátkem."})
        if attrs.get("amount") is not None and attrs["amount"] <= 0:
            raise ValidationError({"amount": "Částka musí být kladná."})
        key = attrs.get("item_key", getattr(self.instance, "item_key", None))
        if key and start:
            clash = ChargeRule.objects.filter(lease=lease, item_key=key)
            if self.instance is not None:
                clash = clash.exclude(pk=self.instance.pk)
            clash = clash.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=start))
            if end is not None:
                clash = clash.filter(valid_from__lte=end)
            if clash.exists():
                raise ValidationError(
                    {"valid_from": "Položka se stejným klíčem v tu dobu už platí."}
                )
        return attrs


def _rule_text(rule: ChargeRule) -> str:
    until = f" do {_cz(rule.valid_to)}" if rule.valid_to else ""
    return f"{rule.label} {_kc(rule.amount)} od {_cz(rule.valid_from)}{until}"


class ChargeRuleViewSet(
    OrganizationScope,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Items of a lease (rent, advances): edited directly, without an amendment."""

    permission_classes = [IsSuperadmin]
    serializer_class = AdminChargeRuleSerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.lease = get_object_or_404(
            Lease.objects.select_related("property"),
            organization=self.organization,
            pk=kwargs["lease_id"],
        )

    def get_queryset(self):
        return ChargeRule.objects.filter(lease=self.lease).order_by("item_key", "valid_from")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "lease": getattr(self, "lease", None)}

    @transaction.atomic
    def perform_create(self, serializer):
        taken = set(ChargeRule.objects.filter(lease=self.lease).values_list("item_key", flat=True))
        key = serializer.validated_data.get("item_key") or unique_item_key(
            serializer.validated_data["label"], taken
        )
        rule = serializer.save(organization=self.organization, lease=self.lease, item_key=key)
        self.audit(
            AuditEntry.Action.CHANGE_LEASE_ITEM,
            f"{_name(self.lease)}: nová položka {_rule_text(rule)}",
        )

    @transaction.atomic
    def perform_update(self, serializer):
        old = _rule_text(serializer.instance)
        rule = serializer.save()
        self.audit(
            AuditEntry.Action.CHANGE_LEASE_ITEM, f"{_name(self.lease)}: {old} → {_rule_text(rule)}"
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        if Charge.objects.filter(rule=instance).exists():
            raise Conflict(
                "Podle položky jsou vystavené předpisy, nejde ji smazat. Ukončete její platnost."
            )
        text = _rule_text(instance)
        instance.delete()
        self.audit(
            AuditEntry.Action.CHANGE_LEASE_ITEM, f"{_name(self.lease)}: smazaná položka {text}"
        )
