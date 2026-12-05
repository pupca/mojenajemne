import datetime as dt
import tempfile
import zipfile
from decimal import Decimal

from django.db import transaction
from django.db.models import Max, Prefetch
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from organizations.permissions import OrganizationScopedMixin

from . import listing, photos, services
from .models import (
    Amendment,
    AmendmentChange,
    ChargeRule,
    Lease,
    Property,
    Tenant,
    Unit,
    UnitPhoto,
)


class OrgRelatedField(serializers.PrimaryKeyRelatedField):
    """A FK field that only accepts objects of the active organization."""

    def get_queryset(self):
        return super().get_queryset().filter(organization=self.context["organization"])


def is_current(lease: Lease, today: dt.date) -> bool:
    """An active lease that covers today."""
    return (
        lease.status == Lease.Status.ACTIVE
        and lease.start_date <= today
        and (lease.end_date is None or lease.end_date >= today)
    )


def current_lease(unit: Unit, today: dt.date) -> Lease | None:
    return next((lease for lease in unit.leases.all() if is_current(lease, today)), None)


def occupancy(unit: Unit, today: dt.date) -> str:
    if unit.status == Unit.Status.INACTIVE:
        return "inactive"
    return "occupied" if current_lease(unit, today) else "vacant"


def lease_summary(lease: Lease) -> dict:
    return {
        "id": lease.id,
        "unit": lease.unit_id,
        "unit_label": lease.unit.label,
        "property_name": lease.unit.property.name,
        "tenants": [
            {"id": t.id, "name": t.name} for t in sorted(lease.tenants.all(), key=lambda t: t.id)
        ],
        "tenant_names": lease.tenant_names,
        "start_date": lease.start_date,
        "end_date": lease.end_date,
        "status": lease.status,
    }


# Leases with everything lease_summary needs, newest first.
LEASES_FOR_SUMMARY = Prefetch(
    "leases",
    queryset=Lease.objects.select_related("unit__property")
    .prefetch_related("tenants")
    .order_by("-start_date", "-id"),
)


class PropertySerializer(serializers.ModelSerializer):
    unit_count = serializers.SerializerMethodField()
    occupied_count = serializers.SerializerMethodField()
    vacant_count = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = ["id", "name", "address", "unit_count", "occupied_count", "vacant_count"]

    def _states(self, obj):
        today = timezone.localdate()
        return [occupancy(u, today) for u in obj.units.all()]

    def get_unit_count(self, obj):
        return len(obj.units.all())

    def get_occupied_count(self, obj):
        return self._states(obj).count("occupied")

    def get_vacant_count(self, obj):
        return self._states(obj).count("vacant")


def photo_url(photo: UnitPhoto) -> str:
    return f"/api/orgs/{photo.organization_id}/units/{photo.unit_id}/photos/{photo.pk}/file/"


class UnitPhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = UnitPhoto
        fields = ["id", "url", "width", "height", "position"]

    def get_url(self, obj):
        return photo_url(obj)


class UnitSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all())
    property_name = serializers.CharField(source="property.name", read_only=True)
    address = serializers.CharField(source="property.address", read_only=True)
    occupancy = serializers.SerializerMethodField()
    current_lease = serializers.SerializerMethodField()

    class Meta:
        model = Unit
        fields = [
            "id",
            "property",
            "property_name",
            "address",
            "label",
            "kind",
            "status",
            "occupancy",
            "current_lease",
            "area",
            "layout",
            "floor",
            "asking_rent",
            "asking_services",
            "available_from",
            "description",
            "photo_count",
            "cover_photo",
        ]
        extra_kwargs = {
            "area": {"min_value": Decimal("0.1")},
            "floor": {"min_value": -5, "max_value": 200},
            "asking_rent": {"min_value": 0},
            "asking_services": {"min_value": 0},
        }

    photo_count = serializers.SerializerMethodField()
    cover_photo = serializers.SerializerMethodField()

    def get_photo_count(self, obj):
        return len(obj.photos.all())

    def get_cover_photo(self, obj):
        first = next(iter(obj.photos.all()), None)
        return photo_url(first) if first else None

    def get_occupancy(self, obj):
        return occupancy(obj, timezone.localdate())

    def get_current_lease(self, obj):
        lease = current_lease(obj, timezone.localdate())
        return lease_summary(lease) if lease else None


class UnitDetailSerializer(UnitSerializer):
    """A unit with its tenant history: every lease, newest first."""

    leases = serializers.SerializerMethodField()
    photos = UnitPhotoSerializer(many=True, read_only=True)

    class Meta(UnitSerializer.Meta):
        fields = [*UnitSerializer.Meta.fields, "leases", "photos"]

    def get_leases(self, obj):
        return [lease_summary(lease) for lease in obj.leases.all()]


class TenantSerializer(serializers.ModelSerializer):
    leases = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = ["id", "name", "email", "phone", "note", "leases", "outstanding", "overdue"]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte jméno a příjmení.")
        return value.strip()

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

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte jméno a příjmení.")
        return value.strip()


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
    tenants = OrgRelatedField(queryset=Tenant.objects.all(), many=True, required=False)
    new_tenants = NewTenantSerializer(many=True, write_only=True, required=False)
    tenant_names = serializers.CharField(read_only=True)
    tenant_list = serializers.SerializerMethodField()
    unit_label = serializers.CharField(source="unit.label", read_only=True)
    property_name = serializers.CharField(source="unit.property.name", read_only=True)
    address = serializers.CharField(source="unit.property.address", read_only=True)
    charge_rules = ChargeRuleSerializer(many=True, read_only=True)

    class Meta:
        model = Lease
        fields = [
            "id",
            "unit",
            "unit_label",
            "property_name",
            "address",
            "tenants",
            "new_tenants",
            "tenant_names",
            "tenant_list",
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

    def get_tenant_list(self, obj):
        return [{"id": t.id, "name": t.name} for t in sorted(obj.tenants.all(), key=lambda t: t.id)]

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
        if self.instance is None and not attrs.get("tenants") and not attrs.get("new_tenants"):
            raise serializers.ValidationError({"tenants": "Vyberte nájemníka nebo zadejte nového."})
        if self.instance is not None and "new_tenants" in attrs:
            raise serializers.ValidationError(
                {"new_tenants": "Nového nájemníka lze zadat jen při založení smlouvy."}
            )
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
        tenants = list(validated_data.pop("tenants", []))
        organization = validated_data["organization"]
        for person in validated_data.pop("new_tenants", []):
            tenants.append(Tenant.objects.create(organization=organization, **person))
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
        lease.tenants.set(tenants)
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

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .prefetch_related(Prefetch("units", queryset=Unit.objects.prefetch_related("leases")))
        )


class UnitViewSet(OrgModelViewSet):
    model = Unit
    serializer_class = UnitSerializer

    def get_serializer_class(self):
        return UnitDetailSerializer if self.action == "retrieve" else UnitSerializer

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("property")
            .prefetch_related(LEASES_FOR_SUMMARY, "photos")
        )
        if prop := self.request.query_params.get("property"):
            qs = qs.filter(property_id=prop) if prop.isdigit() else qs.none()
        return qs

    @action(detail=True, methods=["get"])
    def listing(self, request, *args, **kwargs):
        unit = self.get_object()
        return Response(
            {
                "title": listing.listing_title(unit),
                "text": listing.listing_text(unit),
                "photo_count": len(unit.photos.all()),
            }
        )

    @action(detail=True, methods=["get"], url_path="photos-zip")
    def photos_zip(self, request, *args, **kwargs):
        unit = self.get_object()
        name = slugify(unit.label) or "jednotka"
        buffer = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
        # JPEGs do not compress further; store them as they are.
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
            for index, photo in enumerate(unit.photos.all(), start=1):
                with photo.image.open("rb") as f:
                    archive.writestr(f"{name}-{index:02d}.jpg", f.read())
        buffer.seek(0)
        response = FileResponse(
            buffer, as_attachment=True, filename=f"{name}-fotky.zip", content_type="application/zip"
        )
        response["Cache-Control"] = "private, no-store"
        return response


class UnitPhotoViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Photos under /units/<unit_id>/photos/. Upload one file per request in field "image"."""

    serializer_class = UnitPhotoSerializer
    parser_classes = [MultiPartParser, JSONParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.unit = get_object_or_404(
            Unit, organization=self.organization, pk=self.kwargs["unit_id"]
        )

    def get_queryset(self):
        return UnitPhoto.objects.filter(unit=self.unit)

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get("image")
        if upload is None:
            return Response({"image": "Vyberte fotku."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            content, width, height = photos.process_photo(upload)
        except photos.PhotoError as exc:
            return Response({"image": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            # Lock the unit so concurrent uploads get distinct positions and respect the limit.
            Unit.objects.select_for_update().get(pk=self.unit.pk)
            existing = UnitPhoto.objects.filter(unit=self.unit)
            if existing.count() >= photos.MAX_PHOTOS_PER_UNIT:
                return Response(
                    {"image": f"Jednotka může mít nejvýš {photos.MAX_PHOTOS_PER_UNIT} fotek."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            last = existing.aggregate(m=Max("position"))["m"]
            photo = UnitPhoto(
                organization=self.organization,
                unit=self.unit,
                width=width,
                height=height,
                position=0 if last is None else last + 1,
            )
            photo.image.save(content.name, content, save=False)
            photo.save()
        return Response(UnitPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        storage, name = instance.image.storage, instance.image.name
        instance.delete()
        transaction.on_commit(lambda: storage.delete(name))

    @action(detail=True, methods=["get"])
    def file(self, request, *args, **kwargs):
        photo = self.get_object()
        response = FileResponse(photo.image.open("rb"), content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=3600"
        return response

    @action(detail=False, methods=["post"])
    def reorder(self, request, *args, **kwargs):
        """Body {"order": [photo ids]}: the first one becomes the cover photo."""
        order = request.data.get("order")
        current = set(self.get_queryset().values_list("id", flat=True))
        if not isinstance(order, list) or set(order) != current or len(order) != len(current):
            return Response(
                {"order": "Pošlete pořadí všech fotek jednotky."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for position, photo_id in enumerate(order):
                UnitPhoto.objects.filter(pk=photo_id, unit=self.unit).update(position=position)
        return Response(UnitPhotoSerializer(self.get_queryset(), many=True).data)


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

    def perform_destroy(self, instance):
        if instance.leases.exists():
            raise Conflict("Nájemníka se smlouvou nelze smazat, patří do historie jednotky.")
        instance.delete()


class LeaseViewSet(OrgModelViewSet):
    model = Lease
    serializer_class = LeaseSerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("unit__property")
            .prefetch_related("charge_rules", "tenants")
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
