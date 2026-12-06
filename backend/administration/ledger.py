"""Administrace → předpisy a platby smlouvy (#122).

Nested under the admin lease (#121): /api/admin/organizations/<org>/leases/<lease>/charges/ and
…/payments/. More liberal than the app: any charge can be edited or deleted, a payment edited,
restored after a storno and deleted. Nothing is sent to the tenant: these are data fixes. The
balance is always the server's `ledger.lease_balance`. Every change is audited.
"""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from banking.models import BankTransaction
from core.dates import parse_period
from leasing.api.common import Conflict
from leasing.models import Lease
from ledger import services as ledger
from ledger.models import Charge, Payment

from .api import IsSuperadmin
from .leases import OrganizationScope, _back_to_queue, _cz, _kc, _name
from .models import AuditEntry


def balance(lease: Lease) -> dict:
    data = ledger.lease_balance(lease)
    return {k: data[k] for k in ("charged", "paid", "balance", "overdue")}


class LeaseScope(OrganizationScope):
    permission_classes = [IsSuperadmin]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.lease = get_object_or_404(
            Lease.objects.select_related("property"),
            organization=self.organization,
            pk=kwargs["lease_id"],
        )

    def done(self, data, code=status.HTTP_200_OK) -> Response:
        """Every answer carries the recomputed balance of the lease."""
        return Response({**data, "balance": balance(self.lease)}, status=code)


class AdminChargeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Charge
        fields = ["id", "rule", "kind", "label", "period", "due_date", "amount", "note"]
        read_only_fields = ["rule"]

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Částka musí být kladná.")
        return value

    def validate_period(self, value):
        return value.replace(day=1) if value else value


def _charge_text(c: Charge) -> str:
    return f"{c.label} {_kc(c.amount)} splatný {_cz(c.due_date)}"


class ChargeViewSet(
    LeaseScope,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AdminChargeSerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return Charge.objects.filter(lease=self.lease).order_by("-due_date", "-pk")

    def list(self, request, *args, **kwargs):
        return self.done({"charges": self.get_serializer(self.get_queryset(), many=True).data})

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            charge = serializer.save(
                organization=self.organization, lease=self.lease, created_by=request.user
            )
            self.audit(
                AuditEntry.Action.CHANGE_CHARGE,
                f"{_name(self.lease)}: nový předpis {_charge_text(charge)}",
            )
        return self.done(self.get_serializer(charge).data, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        charge = self.get_object()
        old = _charge_text(charge)
        serializer = self.get_serializer(charge, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if charge.rule_id and serializer.validated_data.get("period", charge.period) != (
            charge.period
        ):
            raise ValidationError({"period": "Měsíc předpisu z položky smlouvy nejde změnit."})
        with transaction.atomic():
            charge = serializer.save()
            self.audit(
                AuditEntry.Action.CHANGE_CHARGE,
                f"{_name(self.lease)}: {old} → {_charge_text(charge)}",
            )
        return self.done(self.get_serializer(charge).data)

    def destroy(self, request, *args, **kwargs):
        charge = self.get_object()
        text = _charge_text(charge)
        with transaction.atomic():
            charge.delete()
            self.audit(
                AuditEntry.Action.CHANGE_CHARGE, f"{_name(self.lease)}: smazaný předpis {text}"
            )
        return self.done({})

    @action(detail=False, methods=["post"])
    def generate(self, request, *args, **kwargs):
        """Issue the month's charges from the lease items, as the app does; repeating is safe."""
        try:
            period = parse_period(request.data.get("period", ""))
        except ValueError as exc:
            raise ValidationError({"period": [str(exc)]}) from exc
        with transaction.atomic():
            try:
                _, created = ledger.generate_charges(self.lease, period)
            except ledger.LedgerError as exc:
                raise Conflict(str(exc)) from exc
            if created:
                self.audit(
                    AuditEntry.Action.CHANGE_CHARGE,
                    f"{_name(self.lease)}: vystaveno za {period.month}/{period.year}: {created}",
                )
        return self.done({"created": created})


class AdminPaymentSerializer(serializers.ModelSerializer):
    from_bank = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = [
            "id",
            "source",
            "from_bank",
            "received_on",
            "amount",
            "variable_symbol",
            "counter_account",
            "note",
            "recorded_at",
            "cancelled_at",
            "cancel_reason",
        ]
        read_only_fields = ["source", "recorded_at", "cancelled_at", "cancel_reason"]

    def get_from_bank(self, obj) -> bool:
        return BankTransaction.objects.filter(payment=obj).exists()

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Částka musí být kladná.")
        if self.instance is not None and value != self.instance.amount:
            if self.instance.source == Payment.Source.BANK:
                raise serializers.ValidationError(
                    "Platba přišla z banky, částka musí odpovídat avízu."
                )
        return value


def _payment_text(p: Payment) -> str:
    return f"{_kc(p.amount)} přijatá {_cz(p.received_on)}"


class PaymentViewSet(
    LeaseScope,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AdminPaymentSerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return Payment.objects.filter(lease=self.lease).order_by("-received_on", "-pk")

    def _audit(self, text: str):
        self.audit(AuditEntry.Action.CHANGE_PAYMENT, f"{_name(self.lease)}: {text}")

    def list(self, request, *args, **kwargs):
        return self.done({"payments": self.get_serializer(self.get_queryset(), many=True).data})

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            payment = serializer.save(
                organization=self.organization, lease=self.lease, recorded_by=request.user
            )
            self._audit(f"nová platba {_payment_text(payment)}")
        return self.done(self.get_serializer(payment).data, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        payment = self.get_object()
        old = _payment_text(payment)
        serializer = self.get_serializer(payment, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            payment = serializer.save()
            self._audit(f"platba {old} → {_payment_text(payment)}")
        return self.done(self.get_serializer(payment).data)

    def destroy(self, request, *args, **kwargs):
        payment = self.get_object()
        text = _payment_text(payment)
        with transaction.atomic():
            _back_to_queue(
                BankTransaction.objects.filter(payment=payment),
                f"Platba {text} ke smlouvě {_name(self.lease)} byla smazána v administraci.",
            )
            payment.delete()
            self._audit(f"smazaná platba {text}")
        return self.done({})

    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        reason = str(request.data.get("reason", ""))
        with transaction.atomic():
            try:
                payment = ledger.cancel_payment(self.get_object(), reason, user=request.user)
            except ledger.LedgerError as exc:
                raise ValidationError({"reason": [str(exc)]}) from exc
            self._audit(f"storno platby {_payment_text(payment)}: {payment.cancel_reason}")
        return self.done(self.get_serializer(payment).data)

    @action(detail=True, methods=["post"])
    def restore(self, request, *args, **kwargs):
        """Undo a storno. A bank payment's notice went back to the queue: credit it again there."""
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(pk=self.get_object().pk)
            if not payment.cancelled_at:
                raise Conflict("Platba není stornovaná.")
            if payment.source == Payment.Source.BANK:
                raise Conflict(
                    "Platba přišla z banky a její avízo je zpět ve frontě. "
                    "Přiřaďte ho znovu v Platby a banka."
                )
            payment.cancelled_at, payment.cancelled_by, payment.cancel_reason = None, None, ""
            payment.save(update_fields=["cancelled_at", "cancelled_by", "cancel_reason"])
            self._audit(f"zrušené storno platby {_payment_text(payment)}")
        return self.done(self.get_serializer(payment).data)
