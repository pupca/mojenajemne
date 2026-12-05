from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from config.ids import parse_id
from core.bank import BankAccountError, spayd
from core.dates import month_end, parse_period
from leasing.api import LeaseChildViewSet, OrgRelatedField
from leasing.models import Lease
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
    status = serializers.CharField(read_only=True)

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
            "note",
            "status",
        ]
        read_only_fields = ["lease"]


class ChargeViewSet(
    LeaseChildViewSet, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin
):
    """Předpisy of a lease. Manual create is for one-off charges and the opening balance."""

    serializer_class = ChargeSerializer

    def get_queryset(self):
        return Charge.objects.filter(lease=self.lease)

    def perform_create(self, serializer):
        serializer.save(
            organization=self.organization, lease=self.lease, created_by=self.request.user
        )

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
        serializer.save(organization=self.organization, lease=self.lease)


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
        serializer.save(organization=self.organization, recorded_by=self.request.user)

    @action(detail=True, methods=["post"])
    def cancel(self, request, *args, **kwargs):
        try:
            payment = services.cancel_payment(
                self.get_object(), request.data.get("reason", ""), user=request.user
            )
        except services.LedgerError as exc:
            return _conflict(exc)
        return Response(self.get_serializer(payment).data)


class IncomeView(OrganizationScopedMixin, viewsets.ViewSet):
    def list(self, request, *args, **kwargs):
        today = timezone.localdate()
        try:
            start = parse_period(request.query_params.get("from", f"{today.year}-01"))
            end = month_end(parse_period(request.query_params.get("to", f"{today:%Y-%m}")))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(services.income_by_month(self.organization.pk, start, end))


class OverviewView(OrganizationScopedMixin, viewsets.ViewSet):
    """GET ?month=RRRR-MM (default: this month). Numbers for the month, worklist for today."""

    def list(self, request, *args, **kwargs):
        today = timezone.localdate()
        try:
            month = parse_period(request.query_params.get("month", f"{today:%Y-%m}"))
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(overview.overview(self.organization.pk, month, today, request.user))
