from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from organizations.permissions import OrganizationScopedMixin

from . import services
from .models import Amendment, AmendmentChange, ChargeRule, Lease, Property, Unit


class OrgRelatedField(serializers.PrimaryKeyRelatedField):
    """A FK field that only accepts objects of the active organization."""

    def get_queryset(self):
        return super().get_queryset().filter(organization=self.context["organization"])


class PropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = ["id", "name", "address"]


class UnitSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all())

    class Meta:
        model = Unit
        fields = ["id", "property", "label", "kind", "status"]


class ChargeRuleSerializer(serializers.ModelSerializer):
    unit = OrgRelatedField(queryset=Unit.objects.all(), required=False, allow_null=True)

    class Meta:
        model = ChargeRule
        fields = [
            "id",
            "item_key",
            "kind",
            "label",
            "unit",
            "amount",
            "valid_from",
            "valid_to",
            "amendment",
        ]
        read_only_fields = ["amendment"]


class LeaseSerializer(serializers.ModelSerializer):
    unit = OrgRelatedField(queryset=Unit.objects.all())
    unit_label = serializers.CharField(source="unit.label", read_only=True)
    address = serializers.CharField(source="unit.property.address", read_only=True)
    charge_rules = ChargeRuleSerializer(many=True, read_only=True)

    class Meta:
        model = Lease
        fields = [
            "id",
            "unit",
            "unit_label",
            "address",
            "tenant_names",
            "start_date",
            "end_date",
            "status",
            "due_day",
            "variable_symbol",
            "bank_account",
            "payment_reference",
            "charge_rules",
        ]


class AmendmentChangeSerializer(serializers.ModelSerializer):
    unit = OrgRelatedField(queryset=Unit.objects.all(), required=False, allow_null=True)

    class Meta:
        model = AmendmentChange
        fields = ["id", "kind", "item_key", "charge_kind", "label", "unit", "amount", "valid_to"]


class AmendmentSerializer(serializers.ModelSerializer):
    changes = AmendmentChangeSerializer(many=True)

    class Meta:
        model = Amendment
        fields = [
            "id",
            "lease",
            "label",
            "signed_on",
            "effective_from",
            "status",
            "confirmed_at",
            "changes",
        ]
        read_only_fields = ["lease", "status", "confirmed_at"]

    def create(self, validated_data):
        changes = validated_data.pop("changes")
        amendment = Amendment.objects.create(**validated_data)
        for change in changes:
            AmendmentChange.objects.create(amendment=amendment, **change)
        return amendment


class OrgModelViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    model = None

    def get_queryset(self):
        return self.model.objects.filter(organization=self.organization)

    def perform_create(self, serializer):
        serializer.save(organization=self.organization)


class PropertyViewSet(OrgModelViewSet):
    model = Property
    serializer_class = PropertySerializer


class UnitViewSet(OrgModelViewSet):
    model = Unit
    serializer_class = UnitSerializer


class LeaseViewSet(OrgModelViewSet):
    model = Lease
    serializer_class = LeaseSerializer

    def get_queryset(self):
        return (
            super().get_queryset().select_related("unit__property").prefetch_related("charge_rules")
        )


class LeaseChildViewSet(OrganizationScopedMixin, viewsets.GenericViewSet):
    """Base for resources nested under /leases/<lease_id>/."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.lease = get_object_or_404(
            Lease, organization=self.organization, pk=self.kwargs["lease_id"]
        )


class ChargeRuleViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
):
    """Initial rules of a lease. Later changes go through amendments."""

    serializer_class = ChargeRuleSerializer

    def get_queryset(self):
        return ChargeRule.objects.filter(lease=self.lease)

    def perform_create(self, serializer):
        serializer.save(organization=self.organization, lease=self.lease)


class AmendmentViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
):
    serializer_class = AmendmentSerializer

    def get_queryset(self):
        return Amendment.objects.filter(lease=self.lease).prefetch_related("changes")

    def perform_create(self, serializer):
        serializer.save(organization=self.organization, lease=self.lease)

    @action(detail=True, methods=["get"])
    def preview(self, request, *args, **kwargs):
        return Response(services.preview(self.get_object()))

    @action(detail=True, methods=["post"])
    def confirm(self, request, *args, **kwargs):
        try:
            amendment = services.confirm(self.get_object())
        except services.AmendmentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(amendment).data)
