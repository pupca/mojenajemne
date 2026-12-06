"""Landlord profile and contact persons (#100): who the tenants rent from and whom they call.

/api/orgs/<id>/landlord/ (GET, PATCH) and /api/orgs/<id>/contacts/. Everyone in the
organization sees them; only the owner changes them.
"""

import re

from django.db import transaction
from django.db.models import Max
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .models import Contact, Membership, Organization
from .permissions import OrganizationScopedMixin

OWNERS_ONLY = "Údaje pronajímatele a kontakty mění vlastník organizace."
PHONE = re.compile(r"^\+?[0-9 ()/-]+$")


def normalize_ico(value: str) -> str:
    """Eight digits with the mod-11 check digit; shorter old numbers get leading zeros."""
    digits = re.sub(r"\s", "", value or "")
    if not digits:
        return ""
    if not digits.isdigit() or len(digits) > 8:
        raise serializers.ValidationError("IČ má 8 číslic.")
    digits = digits.zfill(8)
    remainder = sum(int(d) * (8 - i) for i, d in enumerate(digits[:7])) % 11
    if int(digits[7]) != (11 - remainder) % 10:
        raise serializers.ValidationError("Toto IČ neexistuje, zkontrolujte číslice.")
    return digits


def normalize_dic(value: str) -> str:
    dic = re.sub(r"\s", "", value or "").upper()
    if dic and not re.fullmatch(r"[A-Z]{2}[0-9A-Z]{2,12}", dic):
        raise serializers.ValidationError("DIČ začíná kódem země, například CZ12345678.")
    return dic


def normalize_phone(value: str) -> str:
    phone = " ".join((value or "").split())
    if phone and (not PHONE.match(phone) or sum(c.isdigit() for c in phone) < 9):
        raise serializers.ValidationError("Zadejte telefon, například +420 777 000 111.")
    return phone


class LandlordSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(source="landlord_display_name", read_only=True)
    # Typed with spaces; normalized to the model's length by the validators below.
    ico = serializers.CharField(max_length=20, required=False, allow_blank=True)
    dic = serializers.CharField(max_length=20, required=False, allow_blank=True)
    contact_phone = serializers.CharField(max_length=40, required=False, allow_blank=True)

    class Meta:
        model = Organization
        fields = [
            "landlord_kind",
            "landlord_name",
            "display_name",
            "ico",
            "dic",
            "address",
            "contact_email",
            "contact_phone",
        ]

    def validate_landlord_name(self, value):
        return value.strip()

    def validate_address(self, value):
        return value.strip()

    def validate_ico(self, value):
        return normalize_ico(value)

    def validate_dic(self, value):
        return normalize_dic(value)

    def validate_contact_phone(self, value):
        return normalize_phone(value)


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ["id", "name", "role", "phone", "email", "public", "position"]
        read_only_fields = ["position"]

    phone = serializers.CharField(max_length=40, required=False, allow_blank=True)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Vyplňte jméno.")
        return value

    def validate_role(self, value):
        return value.strip()

    def validate_phone(self, value):
        return normalize_phone(value)

    def validate(self, attrs):
        phone = attrs.get("phone", getattr(self.instance, "phone", ""))
        email = attrs.get("email", getattr(self.instance, "email", ""))
        if not phone and not email:
            raise serializers.ValidationError({"phone": "Vyplňte telefon nebo e-mail."})
        return attrs


class OwnerOnlyMixin(OrganizationScopedMixin):
    def _role(self):
        return (
            Membership.objects.filter(organization=self.organization, user=self.request.user)
            .values_list("role", flat=True)
            .first()
        )

    def _owner_only(self):
        if self._role() != Membership.Role.OWNER:
            raise PermissionDenied(OWNERS_ONLY)


class LandlordViewSet(OwnerOnlyMixin, viewsets.ViewSet):
    """GET the profile; PATCH it (owner)."""

    def _data(self):
        data = LandlordSerializer(self.organization).data
        data["can_edit"] = self._role() == Membership.Role.OWNER
        return data

    def list(self, request, *args, **kwargs):
        return Response(self._data())

    @action(detail=False, methods=["patch"], url_path="update")
    def update_profile(self, request, *args, **kwargs):
        self._owner_only()
        serializer = LandlordSerializer(self.organization, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self._data())


class ContactViewSet(OwnerOnlyMixin, viewsets.ModelViewSet):
    serializer_class = ContactSerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return Contact.objects.filter(organization=self.organization)

    def perform_create(self, serializer):
        self._owner_only()
        last = self.get_queryset().aggregate(last=Max("position"))["last"]
        serializer.save(organization=self.organization, position=0 if last is None else last + 1)

    def perform_update(self, serializer):
        self._owner_only()
        serializer.save()

    def perform_destroy(self, instance):
        self._owner_only()
        instance.delete()

    @action(detail=True, methods=["post"])
    def move(self, request, *args, **kwargs):
        """{"direction": "up" | "down"}: swap with the neighbour, renumbering the list."""
        self._owner_only()
        direction = request.data.get("direction")
        if direction not in ("up", "down"):
            return Response({"direction": "Očekává se up nebo down."}, status=400)
        moved = self.get_object()  # 404 for another organization's contact.
        with transaction.atomic():
            contacts = list(self.get_queryset().select_for_update())
            index = next(i for i, c in enumerate(contacts) if c.pk == moved.pk)
            other = index - 1 if direction == "up" else index + 1
            if 0 <= other < len(contacts):
                contacts[index], contacts[other] = contacts[other], contacts[index]
            for position, contact in enumerate(contacts):
                if contact.position != position:
                    contact.position = position
                    contact.save(update_fields=["position"])
        return Response(
            ContactSerializer(self.get_queryset(), many=True).data, status=status.HTTP_200_OK
        )
