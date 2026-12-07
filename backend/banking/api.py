"""/api/orgs/<id>/bank/...: the organization's notice address and the matching queue."""

from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from config.ids import parse_id
from leasing.models import Lease
from organizations.models import Membership, new_inbound_token
from organizations.permissions import OrganizationScopedMixin

from . import services
from .models import BankTransaction

MAX_NOTICE = 1024 * 1024


def _lease_ref(lease):
    return {"id": lease.pk, "label": services.lease_label(lease)} if lease else None


class BankTransactionSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    bank_label = serializers.SerializerMethodField()
    suggested_lease = serializers.SerializerMethodField()
    lease = serializers.SerializerMethodField()
    as_deposit = serializers.SerializerMethodField()

    class Meta:
        model = BankTransaction
        fields = [
            "id",
            "source",
            "bank",
            "bank_label",
            "verified",
            "direction",
            "amount",
            "currency",
            "booked_on",
            "own_account",
            "counter_account",
            "counter_name",
            "variable_symbol",
            "bank_reference",
            "status",
            "status_label",
            "suggested_lease",
            "reason",
            "auto",
            "as_deposit",
            "lease",
            "received_at",
            "decided_at",
        ]

    def get_bank_label(self, obj) -> str:
        return services.BANK_NAMES.get(obj.bank, obj.bank)

    def get_suggested_lease(self, obj):
        return _lease_ref(obj.suggested_lease)

    def get_lease(self, obj):
        if obj.deposit_id:
            return _lease_ref(obj.deposit.lease)
        return _lease_ref(obj.payment.lease if obj.payment_id else None)

    def get_as_deposit(self, obj) -> bool:
        return obj.deposit_id is not None


class BankTransactionViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """?open=1: the queue (proposed and to review); otherwise the latest 50 handled."""

    serializer_class = BankTransactionSerializer

    def get_queryset(self):
        qs = (
            BankTransaction.objects.filter(organization=self.organization)
            .select_related("suggested_lease__property", "payment__lease__property")
            .select_related("suggested_lease__tenant", "payment__lease__tenant")
            .select_related("deposit__lease__property", "deposit__lease__tenant")
        )
        if self.action != "list":
            return qs
        if self.request.query_params.get("open"):
            return qs.filter(status__in=services.OPEN)
        return qs.exclude(status__in=services.OPEN).order_by("-decided_at", "-pk")[:50]

    def _done(self, tx, code=status.HTTP_200_OK):
        tx = self.get_queryset().get(pk=tx.pk)
        return Response(self.get_serializer(tx).data, status=code)

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser])
    def upload(self, request, *args, **kwargs):
        """An .eml saved from the mailbox: processed exactly like a received notice."""
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": ["Vyberte soubor .eml."]}, status=400)
        if upload.size > MAX_NOTICE:
            return Response({"file": ["Avízo je větší než 1 MB, to není avízo banky."]}, 400)
        try:
            tx, created = services.ingest(
                upload.read(), self.organization, source=BankTransaction.Source.UPLOAD
            )
        except services.BankError as exc:
            return Response({"file": [str(exc)]}, status=400)
        response = self._done(tx, status.HTTP_201_CREATED if created else status.HTTP_200_OK)
        response.data = {**response.data, "created": created}
        return response

    @action(detail=True, methods=["post"])
    def confirm(self, request, *args, **kwargs):
        tx = self.get_object()
        lease_id = parse_id(request.data.get("lease") or tx.suggested_lease_id)
        lease = Lease.objects.filter(organization=self.organization, pk=lease_id).first()
        if lease is None:
            return Response({"lease": ["Vyberte smlouvu."]}, status=400)
        try:
            tx = services.confirm(tx, lease, request.user)
        except services.BankError as exc:
            return Response({"detail": str(exc)}, status=409)
        return self._done(tx)

    @action(detail=True, methods=["post"])
    def deposit(self, request, *args, **kwargs):
        """Records the payment as the lease's deposit received (#42)."""
        tx = self.get_object()
        lease_id = parse_id(request.data.get("lease") or tx.suggested_lease_id)
        lease = Lease.objects.filter(organization=self.organization, pk=lease_id).first()
        if lease is None:
            return Response({"lease": ["Vyberte smlouvu."]}, status=400)
        try:
            tx = services.confirm_deposit(tx, lease, request.user)
        except services.BankError as exc:
            return Response({"detail": str(exc)}, status=409)
        return self._done(tx)

    @action(detail=True, methods=["post"])
    def ignore(self, request, *args, **kwargs):
        try:
            tx = services.ignore(self.get_object(), request.user)
        except services.BankError as exc:
            return Response({"detail": str(exc)}, status=409)
        return self._done(tx)

    @action(detail=False, methods=["post"])
    def ignore_all(self, request, *args, **kwargs):
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not ids:
            return Response({"ids": ["Vyberte platby."]}, status=400)
        parsed = [parse_id(x) for x in ids]
        if None in parsed:
            return Response({"ids": ["Neplatné ID platby."]}, status=400)
        count = services.ignore_all(self.organization, parsed, request.user)
        return Response({"ignored": count})

    @action(detail=True, methods=["post"])
    def unmatch(self, request, *args, **kwargs):
        """Cancels the payment; the transaction waits in the queue to be credited elsewhere."""
        try:
            tx = services.unmatch(self.get_object(), request.user)
        except services.BankError as exc:
            return Response({"detail": str(exc)}, status=409)
        return self._done(tx)

    @action(detail=True, methods=["post"])
    def reopen(self, request, *args, **kwargs):
        try:
            tx = services.reopen(self.get_object(), request.user)
        except services.BankError as exc:
            return Response({"detail": str(exc)}, status=409)
        return self._done(tx)


class InboundViewSet(OrganizationScopedMixin, viewsets.ViewSet):
    """The address banks send notices to; the owner can replace it if it leaks."""

    def _data(self):
        org = self.organization
        return {
            "address": org.inbound_address,
            "accounts": sorted(services.receiving_accounts(org)),
        }

    def list(self, request, *args, **kwargs):
        return Response(self._data())

    @action(detail=False, methods=["post"])
    def regenerate(self, request, *args, **kwargs):
        if not Membership.objects.filter(
            organization=self.organization, user=request.user, role=Membership.Role.OWNER
        ).exists():
            raise PermissionDenied("Adresu pro avíza mění vlastník organizace.")
        self.organization.inbound_token = new_inbound_token()
        self.organization.save(update_fields=["inbound_token"])
        return Response(self._data())
