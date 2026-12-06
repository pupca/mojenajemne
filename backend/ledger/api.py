from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from config.ids import parse_id
from core.bank import BankAccountError, spayd
from core.dates import parse_period
from leasing.api import LeaseChildViewSet, OrgRelatedField
from leasing.api.common import Conflict
from leasing.models import Lease
from notifications import services as notify
from organizations.permissions import OrganizationScopedMixin

from . import overview, services
from .models import Charge, Deposit, Payment


def _conflict(exc) -> Response:
    return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)


class ChargeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Charge
        fields = [
            "id",
            "lease",
            "rule",
            "kind",
            "label",
            "period",
            "due_date",
            "amount",
            "note",
            "created_at",
        ]
        read_only_fields = ["lease", "rule", "created_at"]

    def validate_kind(self, value):
        if value not in (Charge.Kind.ONE_OFF, Charge.Kind.OPENING_BALANCE):
            raise serializers.ValidationError(
                "Ručně lze založit jen jednorázový předpis nebo počáteční dluh."
            )
        return value

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Částka musí být kladná.")
        return value


class PaymentSerializer(serializers.ModelSerializer):
    lease = OrgRelatedField(queryset=Lease.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "lease",
            "source",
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

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Částka musí být kladná.")
        return value


class DepositSerializer(serializers.ModelSerializer):
    """One deposit per lease (#42). Amount and due date change only until it is received; the
    return needs the receipt first, and a smaller return needs a reason."""

    status = serializers.CharField(read_only=True)
    from_bank = serializers.SerializerMethodField()

    class Meta:
        model = Deposit
        fields = [
            "id",
            "lease",
            "amount",
            "due_date",
            "received_on",
            "returned_on",
            "returned_amount",
            "return_note",
            "note",
            "status",
            "from_bank",
        ]
        read_only_fields = ["lease"]

    def get_from_bank(self, obj) -> bool:
        return obj.bank_transactions.exists()

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Částka musí být kladná.")
        return value

    def validate(self, attrs):
        current = self.instance
        merged = {
            key: attrs.get(key, getattr(current, key, None))
            for key in ("amount", "received_on", "returned_on", "returned_amount", "return_note")
        }
        if current is not None and current.received_on:
            changed = [
                key
                for key in ("amount", "due_date")
                if key in attrs and attrs[key] != getattr(current, key)
            ]
            if changed:
                raise serializers.ValidationError({changed[0]: "Přijatou jistotu už nejde měnit."})
            if "received_on" in attrs and attrs["received_on"] != current.received_on:
                if current.bank_transactions.exists():
                    raise serializers.ValidationError(
                        {
                            "received_on": "Jistota přišla z banky. Přijetí zrušíte v Platby "
                            "a banka (Zrušit přiřazení)."
                        }
                    )
        if merged["returned_on"] or merged["returned_amount"] is not None:
            if not merged["received_on"]:
                raise serializers.ValidationError(
                    {"returned_on": "Vrátit jde jen přijatou jistotu."}
                )
            if not merged["returned_on"]:
                raise serializers.ValidationError({"returned_on": "Zadejte datum vrácení."})
            if merged["returned_on"] < merged["received_on"]:
                raise serializers.ValidationError(
                    {"returned_on": "Jistotu nejde vrátit dřív, než byla přijata."}
                )
            returned = merged["returned_amount"]
            if returned is None or not 0 <= returned <= merged["amount"]:
                raise serializers.ValidationError(
                    {"returned_amount": "Vrácená částka musí být 0 až výše jistoty."}
                )
            if returned < merged["amount"] and not (merged["return_note"] or "").strip():
                raise serializers.ValidationError(
                    {"return_note": "Uveďte, proč se vrací méně (škoda, dluh)."}
                )
        elif merged["return_note"]:
            attrs["return_note"] = ""
        return attrs


class ChargeViewSet(
    LeaseChildViewSet, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin
):
    """Předpisy of a lease. Manual create is for one-off charges and the opening balance."""

    serializer_class = ChargeSerializer

    def get_queryset(self):
        return Charge.objects.filter(lease=self.lease)

    def perform_create(self, serializer):
        charge = serializer.save(
            organization=self.organization, lease=self.lease, created_by=self.request.user
        )
        notify.extra_charge(charge)

    @action(detail=False, methods=["post"])
    def generate(self, request, *args, **kwargs):
        try:
            period = parse_period(request.data.get("period", ""))
            charges, created = services.generate_charges(self.lease, period)
        except (ValueError, services.LedgerError) as exc:
            return _conflict(exc)
        return Response(
            {"created": created, "charges": ChargeSerializer(charges, many=True).data},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"])
    def balance(self, request, *args, **kwargs):
        as_of = request.query_params.get("as_of")
        as_of = serializers.DateField().to_internal_value(as_of) if as_of else None
        data = services.lease_balance(self.lease, as_of=as_of)
        data["payments"] = PaymentSerializer(
            Payment.objects.filter(lease=self.lease),
            many=True,
            context=self.get_serializer_context(),
        ).data
        data["deposits"] = DepositSerializer(self.lease.deposits.all(), many=True).data
        data["qr_payment"] = None
        if self.lease.bank_account and data["outstanding"]:
            try:
                data["qr_payment"] = spayd(
                    self.lease.bank_account,
                    data["outstanding"],
                    self.lease.variable_symbol,
                    f"Najem {self.lease.property.name}",
                )
            except BankAccountError:
                pass
        return Response(data)


class DepositViewSet(LeaseChildViewSet, viewsets.ModelViewSet):
    serializer_class = DepositSerializer

    def get_queryset(self):
        return Deposit.objects.filter(lease=self.lease)

    def perform_create(self, serializer):
        if Deposit.objects.filter(lease=self.lease).exists():
            raise Conflict("Smlouva už jistotu má, upravte ji.")
        try:
            with transaction.atomic():
                serializer.save(organization=self.organization, lease=self.lease)
        except IntegrityError as exc:  # Created concurrently.
            raise Conflict("Smlouva už jistotu má, upravte ji.") from exc

    def perform_destroy(self, instance):
        if instance.received_on:
            raise Conflict("Přijatou jistotu nejde smazat. Zaznamenejte její vrácení.")
        instance.delete()


class PaymentViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Received payments. Corrections are made by cancelling (storno) with a reason."""

    serializer_class = PaymentSerializer

    def get_queryset(self):
        qs = Payment.objects.filter(organization=self.organization)
        lease = self.request.query_params.get("lease")
        return qs.filter(lease_id=parse_id(lease)) if lease else qs

    def perform_create(self, serializer):
        payment = serializer.save(organization=self.organization, recorded_by=self.request.user)
        notify.payment_received(payment)

    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        try:
            payment = services.cancel_payment(
                self.get_object(), request.data.get("reason", ""), user=request.user
            )
        except services.LedgerError as exc:
            return _conflict(exc)
        return Response(self.get_serializer(payment).data)


class OverviewView(OrganizationScopedMixin, viewsets.ViewSet):
    """GET ?month=RRRR-MM (default: this month). Numbers for the month, worklist for today."""

    def list(self, request, *args, **kwargs):
        today = timezone.localdate()
        try:
            month = parse_period(request.query_params.get("month", f"{today:%Y-%m}"))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(overview.overview(self.organization.pk, month, today, request.user))
