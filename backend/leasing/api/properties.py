"""Properties and their photos."""

import tempfile
import zipfile
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from config.ids import parse_id
from organizations.permissions import OrganizationScopedMixin

from .. import listing, photos
from ..models import (
    Property,
    PropertyPhoto,
)
from .common import (
    LEASES_FOR_SUMMARY,
    Conflict,
    OrgModelViewSet,
    current_lease,
    lease_summary,
    occupancy,
    upcoming_lease,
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
    upcoming_lease = serializers.SerializerMethodField()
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
            "upcoming_lease",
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

    def get_upcoming_lease(self, obj):
        lease = upcoming_lease(obj, timezone.localdate())
        return lease_summary(lease) if lease else None


class PropertyDetailSerializer(PropertySerializer):
    """A property with its tenant history (every lease, newest first) and photos."""

    leases = serializers.SerializerMethodField()
    photos = PropertyPhotoSerializer(many=True, read_only=True)

    class Meta(PropertySerializer.Meta):
        fields = [*PropertySerializer.Meta.fields, "leases", "photos"]

    def get_leases(self, obj):
        return [lease_summary(lease) for lease in obj.leases.all()]


class NewPropertySerializer(serializers.Serializer):
    """A property created together with a lease."""

    name = serializers.CharField(max_length=200)
    address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=Property.Kind.choices, default=Property.Kind.FLAT)

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Zadejte název nemovitosti.")
        return value.strip()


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
