from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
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
    property_name = serializers.CharField(source="property.name", read_only=True)

    class Meta:
        model = Unit
        fields = ["id", "property", "property_name", "label", "kind", "status"]


class NewUnitSerializer(serializers.Serializer):
    """A unit created together with a lease, in an existing or a new property."""

    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)
    property_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    property_address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    label = serializers.CharField(max_length=100)
    kind = serializers.ChoiceField(choices=Unit.Kind.choices, default=Unit.Kind.FLAT)

    def validate(self, attrs):
        if not attrs.get("property") and not attrs.get("property_name", "").strip():
            raise serializers.ValidationError(
                {"property_name": "Vyberte nemovitost nebo zadejte název nové."}
            )
        return attrs


class InitialRuleSerializer(serializers.Serializer):
    """A recurring item valid from the start of the lease."""

    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=ChargeRule.Kind.choices)
    label = serializers.CharField(max_length=200)
    amount = serializers.IntegerField(min_value=1)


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


def unique_item_key(label: str, taken: set[str], fallback: str = "item") -> str:
    base = slugify(label)[:40] or fallback
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    taken.add(key)
    return key


class LeaseSerializer(serializers.ModelSerializer):
    unit = OrgRelatedField(queryset=Unit.objects.all(), required=False)
    new_unit = NewUnitSerializer(write_only=True, required=False)
    initial_rules = InitialRuleSerializer(many=True, write_only=True, required=False)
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
            "new_unit",
            "initial_rules",
        ]

    def validate_variable_symbol(self, value):
        if value and not value.isdigit():
            raise serializers.ValidationError("Variabilní symbol může obsahovat jen číslice.")
        return value

    def validate_due_day(self, value):
        if not 1 <= value <= 31:
            raise serializers.ValidationError("Den splatnosti musí být 1 až 31.")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("unit") and not attrs.get("new_unit"):
            raise serializers.ValidationError({"unit": "Vyberte jednotku nebo založte novou."})
        if attrs.get("unit") and attrs.get("new_unit"):
            raise serializers.ValidationError(
                {"unit": "Zadejte buď existující, nebo novou jednotku."}
            )
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Konec nesmí být před začátkem."})
        if self.instance is not None and ("new_unit" in attrs or "initial_rules" in attrs):
            raise serializers.ValidationError(
                "Jednotku a počáteční položky lze zadat jen při založení smlouvy."
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        new_unit = validated_data.pop("new_unit", None)
        rules = validated_data.pop("initial_rules", [])
        organization = validated_data["organization"]
        if new_unit:
            prop = new_unit.get("property") or Property.objects.create(
                organization=organization,
                name=new_unit["property_name"].strip(),
                address=new_unit.get("property_address", "").strip(),
            )
            validated_data["unit"] = Unit.objects.create(
                organization=organization,
                property=prop,
                label=new_unit["label"],
                kind=new_unit["kind"],
            )
        lease = Lease.objects.create(**validated_data)
        taken: set[str] = set()
        for rule in rules:
            key = rule.get("item_key")
            if not key or key in taken:
                key = unique_item_key(key or rule["label"], taken)
            taken.add(key)
            ChargeRule.objects.create(
                organization=organization,
                lease=lease,
                item_key=key,
                kind=rule["kind"],
                label=rule["label"],
                amount=rule["amount"],
                valid_from=lease.start_date,
                valid_to=lease.end_date,
            )
        if lease.status == Lease.Status.ACTIVE and lease.unit.status == Unit.Status.AVAILABLE:
            lease.unit.status = Unit.Status.RENTED
            lease.unit.save(update_fields=["status"])
        return lease


class AmendmentChangeSerializer(serializers.ModelSerializer):
    unit = OrgRelatedField(queryset=Unit.objects.all(), required=False, allow_null=True)
    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)

    class Meta:
        model = AmendmentChange
        fields = ["id", "kind", "item_key", "charge_kind", "label", "unit", "amount", "valid_to"]
        extra_kwargs = {"amount": {"min_value": 1}}

    def validate(self, attrs):
        if attrs["kind"] == AmendmentChange.Kind.SET_AMOUNT and not attrs.get("item_key"):
            raise serializers.ValidationError({"item_key": "Vyberte položku, která se mění."})
        if attrs["kind"] == AmendmentChange.Kind.ADD_ITEM and not attrs.get("label", "").strip():
            raise serializers.ValidationError({"label": "Zadejte popis nové položky."})
        return attrs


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

    def validate_changes(self, value):
        if not value:
            raise serializers.ValidationError("Dodatek musí obsahovat alespoň jednu změnu.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        changes = validated_data.pop("changes")
        lease = validated_data["lease"]
        amendment = Amendment.objects.create(**validated_data)
        taken = set(
            ChargeRule.objects.filter(lease=lease).values_list("item_key", flat=True).distinct()
        )
        for change in changes:
            if change["kind"] == AmendmentChange.Kind.ADD_ITEM and not change.get("item_key"):
                change["item_key"] = unique_item_key(change["label"], taken)
                change.setdefault("charge_kind", ChargeRule.Kind.UNIT_RENT)
            AmendmentChange.objects.create(amendment=amendment, **change)
        return amendment


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Konflikt se stavem objektu."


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
    mixins.DestroyModelMixin,
):
    serializer_class = AmendmentSerializer

    def perform_destroy(self, instance):
        with transaction.atomic():
            locked = Amendment.objects.select_for_update().get(pk=instance.pk)
            if locked.status != Amendment.Status.DRAFT:
                raise Conflict("Potvrzený dodatek nelze smazat, je součástí historie smlouvy.")
            locked.delete()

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
