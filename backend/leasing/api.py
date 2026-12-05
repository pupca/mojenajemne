import datetime as dt
import tempfile
import zipfile
from decimal import Decimal

from django.db import transaction
from django.db.models import Max, Prefetch, ProtectedError
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from config.ids import parse_id
from ledger import services as ledger
from organizations.permissions import OrganizationScopedMixin
from portal import invites
from signing import services as signing
from signing.api import client_ip, signature_data, user_agent
from signing.models import SignatureRequest

from . import documents, listing, photos, services
from .models import (
    Amendment,
    AmendmentChange,
    ChargeRule,
    Lease,
    LeaseDocument,
    Property,
    PropertyPhoto,
    Tenant,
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


def current_lease(prop: Property, today: dt.date) -> Lease | None:
    return next((lease for lease in prop.leases.all() if is_current(lease, today)), None)


def occupancy(prop: Property, today: dt.date) -> str:
    if prop.status == Property.Status.INACTIVE:
        return "inactive"
    return "occupied" if current_lease(prop, today) else "vacant"


def lease_summary(lease: Lease) -> dict:
    return {
        "id": lease.id,
        "property": lease.property_id,
        "property_name": lease.property.name,
        "address": lease.property.address,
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
    queryset=Lease.objects.select_related("property")
    .prefetch_related("tenants")
    .order_by("-start_date", "-id"),
)


def photo_url(photo: PropertyPhoto) -> str:
    return (
        f"/api/orgs/{photo.organization_id}/properties/{photo.property_id}/photos/{photo.pk}/file/"
    )


class PropertyPhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyPhoto
        fields = ["id", "url", "width", "height", "position"]

    def get_url(self, obj):
        return photo_url(obj)


class PropertySerializer(serializers.ModelSerializer):
    occupancy = serializers.SerializerMethodField()
    current_lease = serializers.SerializerMethodField()
    photo_count = serializers.SerializerMethodField()
    cover_photo = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            "id",
            "name",
            "address",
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

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte název nemovitosti.")
        return value.strip()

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


class PropertyDetailSerializer(PropertySerializer):
    """A property with its tenant history (every lease, newest first) and photos."""

    leases = serializers.SerializerMethodField()
    photos = PropertyPhotoSerializer(many=True, read_only=True)

    class Meta(PropertySerializer.Meta):
        fields = [*PropertySerializer.Meta.fields, "leases", "photos"]

    def get_leases(self, obj):
        return [lease_summary(lease) for lease in obj.leases.all()]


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
            "note",
            "leases",
            "outstanding",
            "overdue",
            "portal_status",
            "portal_invited_at",
        ]
        read_only_fields = ["portal_invited_at"]

    portal_status = serializers.SerializerMethodField()

    def get_portal_status(self, obj) -> str:
        return invites.portal_status(obj)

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


class NewPropertySerializer(serializers.Serializer):
    """A property created together with a lease."""

    name = serializers.CharField(max_length=200)
    address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=Property.Kind.choices, default=Property.Kind.FLAT)

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte název nemovitosti.")
        return value.strip()


class InitialRuleSerializer(serializers.Serializer):
    """A recurring item valid from the start of the lease."""

    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=ChargeRule.Kind.choices)
    label = serializers.CharField(max_length=200)
    amount = serializers.IntegerField(min_value=1)


class ChargeRuleSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)

    class Meta:
        model = ChargeRule
        fields = [
            "id",
            "item_key",
            "kind",
            "label",
            "property",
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
    property = OrgRelatedField(queryset=Property.objects.all(), required=False)
    new_property = NewPropertySerializer(write_only=True, required=False)
    initial_rules = InitialRuleSerializer(many=True, write_only=True, required=False)
    tenants = OrgRelatedField(queryset=Tenant.objects.all(), many=True, required=False)
    new_tenants = NewTenantSerializer(many=True, write_only=True, required=False)
    tenant_names = serializers.CharField(read_only=True)
    tenant_list = serializers.SerializerMethodField()
    contact = OrgRelatedField(queryset=Tenant.objects.all(), required=False, allow_null=True)
    contact_detail = serializers.SerializerMethodField()
    property_name = serializers.CharField(source="property.name", read_only=True)
    address = serializers.CharField(source="property.address", read_only=True)
    charge_rules = ChargeRuleSerializer(many=True, read_only=True)
    locks = serializers.SerializerMethodField()

    class Meta:
        model = Lease
        fields = [
            "id",
            "property",
            "property_name",
            "address",
            "tenants",
            "new_tenants",
            "tenant_names",
            "tenant_list",
            "contact",
            "contact_detail",
            "start_date",
            "end_date",
            "status",
            "due_day",
            "variable_symbol",
            "bank_account",
            "payment_reference",
            "charge_rules",
            "locks",
            "new_property",
            "initial_rules",
        ]

    def get_locks(self, obj):
        """Only the detail needs them (the edit dialog); the list skips the queries."""
        view = self.context.get("view")
        if view is not None and getattr(view, "action", None) == "list":
            return None
        return services.lease_locks(obj)

    def get_tenant_list(self, obj):
        return [{"id": t.id, "name": t.name} for t in sorted(obj.tenants.all(), key=lambda t: t.id)]

    def get_contact_detail(self, obj):
        c = obj.contact
        if c is None:
            return None
        return {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "portal_status": invites.portal_status(c),
            "portal_invited_at": c.portal_invited_at,
        }

    def validate_variable_symbol(self, value):
        if value and not value.isdigit():
            raise serializers.ValidationError("Variabilní symbol může obsahovat jen číslice.")
        return value

    def validate_due_day(self, value):
        if not 1 <= value <= 31:
            raise serializers.ValidationError("Den splatnosti musí být 1 až 31.")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("property") and not attrs.get("new_property"):
            raise serializers.ValidationError(
                {"property": "Vyberte nemovitost nebo založte novou."}
            )
        if self.instance is None and not attrs.get("tenants") and not attrs.get("new_tenants"):
            raise serializers.ValidationError({"tenants": "Vyberte nájemníka nebo zadejte nového."})
        if self.instance is not None and "new_tenants" in attrs:
            raise serializers.ValidationError(
                {"new_tenants": "Nového nájemníka lze zadat jen při založení smlouvy."}
            )
        if attrs.get("property") and attrs.get("new_property"):
            raise serializers.ValidationError(
                {"property": "Zadejte buď existující, nebo novou nemovitost."}
            )
        contact = attrs.get("contact")
        if contact is not None:
            if "tenants" in attrs:
                tenant_ids = {t.id for t in attrs["tenants"]}
            elif self.instance is not None:
                tenant_ids = set(self.instance.tenants.values_list("id", flat=True))
            else:
                tenant_ids = set()
            if contact.id not in tenant_ids:
                raise serializers.ValidationError(
                    {"contact": "Kontaktní osoba musí být jeden z nájemníků smlouvy."}
                )
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Konec nesmí být před začátkem."})
        if self.instance is not None and ("new_property" in attrs or "initial_rules" in attrs):
            raise serializers.ValidationError(
                "Novou nemovitost a počáteční položky lze zadat jen při založení smlouvy."
            )
        if self.instance is not None and attrs.get("status", self.instance.status) != (
            self.instance.status
        ):
            # A draft starts through the start action (it issues the charges); a lease ends by
            # setting its end date.
            raise serializers.ValidationError(
                {"status": "Stav se mění spuštěním nájmu, ne úpravou smlouvy."}
            )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        new_property = validated_data.pop("new_property", None)
        rules = validated_data.pop("initial_rules", [])
        tenants = list(validated_data.pop("tenants", []))
        organization = validated_data["organization"]
        for person in validated_data.pop("new_tenants", []):
            tenants.append(Tenant.objects.create(organization=organization, **person))
        if new_property:
            validated_data["property"] = Property.objects.create(
                organization=organization, **new_property
            )
        lease = Lease.objects.create(**validated_data)
        lease.tenants.set(tenants)  # Sets the first tenant as the contact unless one was given.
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
        ledger.issue_due(lease)
        return lease

    @transaction.atomic
    def update(self, instance, validated_data):
        Lease.objects.select_for_update().filter(pk=instance.pk).first()
        try:
            services.change_term(
                instance,
                validated_data.get("start_date", instance.start_date),
                validated_data.get("end_date", instance.end_date),
                property_changed="property" in validated_data
                and validated_data["property"].pk != instance.property_id,
            )
        except services.LeaseChangeError as exc:
            raise serializers.ValidationError({exc.field: [str(exc)]}) from exc
        lease = super().update(instance, validated_data)
        lease.ensure_contact()
        return lease


class AmendmentChangeSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)
    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)

    class Meta:
        model = AmendmentChange
        fields = [
            "id",
            "kind",
            "item_key",
            "charge_kind",
            "label",
            "property",
            "amount",
            "valid_to",
        ]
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
                change.setdefault("charge_kind", ChargeRule.Kind.EXTRA_RENT)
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

    def get_serializer_class(self):
        return PropertyDetailSerializer if self.action == "retrieve" else PropertySerializer

    def get_queryset(self):
        return super().get_queryset().prefetch_related(LEASES_FOR_SUMMARY, "photos")

    def perform_destroy(self, instance):
        if instance.leases.exists() or instance.charge_rules.exists():
            raise Conflict("Nemovitost se smlouvou nelze smazat, patří k ní historie nájmů.")
        files = [(p.image.storage, p.image.name) for p in instance.photos.all()]
        instance.delete()
        transaction.on_commit(lambda: [storage.delete(name) for storage, name in files])

    @action(detail=True, methods=["get"])
    def listing(self, request, *args, **kwargs):
        prop = self.get_object()
        return Response(
            {
                "title": listing.listing_title(prop),
                "text": listing.listing_text(prop),
                "photo_count": len(prop.photos.all()),
            }
        )

    @action(detail=True, methods=["get"], url_path="photos-zip")
    def photos_zip(self, request, *args, **kwargs):
        prop = self.get_object()
        name = slugify(prop.name) or "nemovitost"
        buffer = tempfile.SpooledTemporaryFile(max_size=10 * 1024 * 1024)
        # JPEGs do not compress further; store them as they are.
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
            for index, photo in enumerate(prop.photos.all(), start=1):
                with photo.image.open("rb") as f:
                    archive.writestr(f"{name}-{index:02d}.jpg", f.read())
        buffer.seek(0)
        response = FileResponse(
            buffer, as_attachment=True, filename=f"{name}-fotky.zip", content_type="application/zip"
        )
        response["Cache-Control"] = "private, no-store"
        return response


class PropertyPhotoViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Photos under /properties/<property_id>/photos/. Upload one file per request in "image"."""

    serializer_class = PropertyPhotoSerializer
    parser_classes = [MultiPartParser, JSONParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.property = get_object_or_404(
            Property, organization=self.organization, pk=self.kwargs["property_id"]
        )

    def get_queryset(self):
        return PropertyPhoto.objects.filter(property=self.property)

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get("image")
        if upload is None:
            return Response({"image": "Vyberte fotku."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            content, width, height = photos.process_photo(upload)
        except photos.PhotoError as exc:
            return Response({"image": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            # Lock the property so concurrent uploads get distinct positions and respect the limit.
            Property.objects.select_for_update().get(pk=self.property.pk)
            existing = PropertyPhoto.objects.filter(property=self.property)
            if existing.count() >= photos.MAX_PHOTOS:
                return Response(
                    {"image": f"Nemovitost může mít nejvýš {photos.MAX_PHOTOS} fotek."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            last = existing.aggregate(m=Max("position"))["m"]
            photo = PropertyPhoto(
                organization=self.organization,
                property=self.property,
                width=width,
                height=height,
                position=0 if last is None else last + 1,
            )
            photo.image.save(content.name, content, save=False)
            photo.save()
        return Response(PropertyPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)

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
        order = [parse_id(i) for i in order] if isinstance(order, list) else None
        current = set(self.get_queryset().values_list("id", flat=True))
        if order is None or set(order) != current or len(order) != len(current):
            return Response(
                {"order": "Pošlete pořadí všech fotek nemovitosti."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for position, photo_id in enumerate(order):
                PropertyPhoto.objects.filter(pk=photo_id, property=self.property).update(
                    position=position
                )
        return Response(PropertyPhotoSerializer(self.get_queryset(), many=True).data)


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
        if not tenant.contact_for.exists():
            return Response(
                {"detail": "Do portálu se zve kontaktní osoba smlouvy."},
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


class LeaseViewSet(OrgModelViewSet):
    model = Lease
    serializer_class = LeaseSerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("property", "contact__user")
            .prefetch_related("charge_rules", "tenants")
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        lease = Lease.objects.select_for_update().get(pk=instance.pk)
        reason = services.lease_locks(lease)["delete"]
        if reason:
            raise Conflict(reason)
        # Only drafts are left: amendments without effect and the initial monthly items.
        lease.charge_rules.all().delete()
        lease.amendments.all().delete()
        lease.tenants.clear()
        try:
            lease.delete()
        except ProtectedError as exc:  # A charge or payment created meanwhile.
            raise Conflict("Smlouva má mezitím předpisy nebo platby, nelze ji smazat.") from exc

    @action(detail=True, methods=["get", "post"])
    def start(self, request, *args, **kwargs):
        """GET: which charges starting the lease issues now. POST: start it (draft → active)."""
        lease = self.get_object()
        if request.method == "GET":
            return Response({"months": ledger.start_preview(lease)})
        try:
            past = request.data.get("past", True) is not False
            created = ledger.start_lease(lease, past=past)
        except ledger.LedgerError as exc:
            raise Conflict(str(exc)) from exc
        lease = self.get_queryset().get(pk=lease.pk)
        return Response({**self.get_serializer(lease).data, "charges_created": created})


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

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(organization=self.organization, lease=self.lease)
        ledger.issue_due(self.lease)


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


class LeaseDocumentSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    signature = serializers.SerializerMethodField()
    signature_history = serializers.SerializerMethodField()
    locked = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()
    amendment_label = serializers.CharField(source="amendment.label", read_only=True, default="")
    url = serializers.SerializerMethodField()

    class Meta:
        model = LeaseDocument
        fields = [
            "id",
            "kind",
            "kind_label",
            "title",
            "amendment",
            "amendment_label",
            "original_name",
            "content_type",
            "size",
            "published",
            "created_at",
            "url",
            "signature",
            "signature_history",
            "locked",
            "uploaded_by_name",
        ]
        read_only_fields = ["original_name", "content_type", "size", "created_at"]

    def get_url(self, obj) -> str:
        return f"/api/orgs/{obj.organization_id}/leases/{obj.lease_id}/documents/{obj.pk}/file/"

    def get_signature(self, obj):
        return signature_data(signing.active_request(obj))

    def get_signature_history(self, obj):
        """Earlier rounds (cancelled or declined), newest first, without the active one."""
        active = signing.active_request(obj)
        earlier = obj.signature_requests.exclude(pk=active.pk if active else None)
        return [
            {
                "id": r.id,
                "method": r.method,
                "status": r.status,
                "status_label": r.get_status_display(),
                "created_at": r.created_at,
                "cancelled_at": r.cancelled_at,
                "decline_reason": next(
                    (s.decline_reason for s in r.signers.all() if s.decline_reason), ""
                ),
            }
            for r in earlier.prefetch_related("signers")
        ]

    def get_locked(self, obj) -> bool:
        return signing.is_locked(obj)

    def get_uploaded_by_name(self, obj) -> str:
        user = obj.uploaded_by
        return (user.get_full_name() or user.email) if user else ""

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Vyplňte název.")
        return value

    def validate_amendment(self, value):
        lease = self.context["lease"]
        if value is not None and value.lease_id != lease.pk:
            raise serializers.ValidationError("Dodatek patří k jiné smlouvě.")
        return value


class LeaseDocumentViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
):
    """Documents under /leases/<lease_id>/documents/. Upload one file per request in "file"."""

    serializer_class = LeaseDocumentSerializer
    parser_classes = [MultiPartParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return LeaseDocument.objects.filter(lease=self.lease).select_related(
            "amendment", "uploaded_by"
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "lease": self.lease}

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": "Vyberte soubor."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            extension, content_type = documents.check_upload(upload)
        except documents.DocumentError as exc:
            return Response({"file": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        data = {
            "kind": request.data.get("kind") or LeaseDocument.Kind.OTHER,
            "title": request.data.get("title") or documents.title_from_name(upload.name),
            "amendment": request.data.get("amendment") or None,
            "published": str(request.data.get("published", "")).lower() in {"1", "true"},
        }
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        document = LeaseDocument(
            organization=self.organization,
            lease=self.lease,
            original_name=upload.name[:255],
            extension=extension,
            content_type=content_type,
            size=upload.size,
            uploaded_by=request.user,
            **serializer.validated_data,
        )
        signed = str(request.data.get("signed", "")).lower() in {"1", "true"}
        # Upload and ask for the signature at once; if the request fails, nothing is saved.
        ask = not signed and str(request.data.get("request_signature", "")).lower() in {"1", "true"}
        sign_now = str(request.data.get("sign_now", "")).lower() in {"1", "true"}
        signed_on = None
        if signed and request.data.get("signed_on"):
            signed_on = serializers.DateField().run_validation(request.data["signed_on"])
        document.file.save(upload.name, upload, save=False)
        try:
            with transaction.atomic():
                document.save()
                if signed:
                    # Uploading a document that was signed before (on paper or elsewhere).
                    signing.mark_signed(document, request.user, signed_on)
                if ask:
                    signing.request_signature(
                        document,
                        request.user,
                        sign_now,
                        client_ip(request),
                        user_agent(request),
                    )
        except signing.SigningError as exc:
            document.file.storage.delete(document.file.name)
            return Response({"signature": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            document.file.storage.delete(document.file.name)  # No orphaned file.
            raise
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        document = self.get_object()
        if signing.is_locked(document):
            return Response(
                {"detail": "Dokument čeká na podpis nebo je podepsaný, smazat ho nelze."},
                status=status.HTTP_409_CONFLICT,
            )
        storage, name = document.file.storage, document.file.name
        with transaction.atomic():
            # Cancelled or declined requests go with the document; their audit has no use alone.
            SignatureRequest.objects.filter(document=document).delete()
            document.delete()
        transaction.on_commit(lambda: storage.delete(name))
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _signature_action(self, run):
        try:
            run()
        except signing.SigningError as exc:
            return Response({"detail": str(exc)}, status=exc.status)
        document = self.get_object()
        return Response(self.get_serializer(document).data)

    @action(detail=True, methods=["post"], url_path="signature")
    def request_signature(self, request, *args, **kwargs):
        """Ask the lease contact and the manager to sign the PDF; with sign_now the manager
        signs right away."""
        document = self.get_object()
        sign_now = request.data.get("sign_now") is True
        return self._signature_action(
            lambda: signing.request_signature(
                document, request.user, sign_now, client_ip(request), user_agent(request)
            )
        )

    @action(detail=True, methods=["post"], url_path="signature/external")
    def mark_signed(self, request, *args, **kwargs):
        """The file is already signed outside the app; body {signed_on?, note?}."""
        document = self.get_object()
        signed_on = request.data.get("signed_on") or None
        if signed_on:
            signed_on = serializers.DateField().run_validation(signed_on)
        note = str(request.data.get("note", ""))
        return self._signature_action(
            lambda: signing.mark_signed(document, request.user, signed_on, note)
        )

    def _open_request(self):

        return SignatureRequest.objects.filter(
            document=self.get_object(), status=SignatureRequest.Status.PENDING
        ).first()

    @action(detail=True, methods=["post"], url_path="signature/cancel")
    def cancel_signature(self, request, *args, **kwargs):
        """Cancels the pending request or removes the "signed outside the app" mark."""
        open_request = (
            self._open_request()
            or SignatureRequest.objects.filter(
                document=self.get_object(),
                method=SignatureRequest.Method.EXTERNAL,
                status=SignatureRequest.Status.COMPLETED,
            ).first()
        )
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(lambda: signing.cancel(open_request))

    @action(detail=True, methods=["post"], url_path="signature/remind")
    def remind_signature(self, request, *args, **kwargs):
        """E-mails the tenant again (the portal invitation if they have not logged in yet)."""
        open_request = self._open_request()
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(lambda: signing.remind(open_request))

    @action(detail=True, methods=["post"], url_path="signature/sign")
    def sign_signature(self, request, *args, **kwargs):
        """The manager signs as the landlord, confirmed by being logged in."""
        open_request = self._open_request()
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(
            lambda: signing.sign_as_landlord(
                open_request, request.user, client_ip(request), user_agent(request)
            )
        )

    @action(detail=True, methods=["get"])
    def file(self, request, *args, **kwargs):
        """Once signed in the app, only the signed PDF is available (with the signature pages)."""
        document = self.get_object()
        signed = signing.signed_copy(document)
        response = FileResponse(
            (signed.signed_file if signed else document.file).open("rb"),
            as_attachment=request.query_params.get("inline") != "1"
            or document.content_type != "application/pdf",
            filename=f"{document.title} - podepsáno.pdf" if signed else document.original_name,
            content_type="application/pdf" if signed else document.content_type,
        )
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "sandbox"
        return response
