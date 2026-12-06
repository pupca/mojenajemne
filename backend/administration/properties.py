"""Administrace → nemovitosti organizace (#119).

/api/admin/organizations/<org>/properties/: the app's property serializer (same validation) for a
superadmin, suspended organizations included. A property is deleted only without leases; those
go first on the admin lease page (#121). Photos stay in the organization's app. Audited.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.response import Response

from leasing.api.common import LEASES_FOR_SUMMARY, Conflict, lease_summary, occupancy
from leasing.api.properties import PropertySerializer
from leasing.models import Property

from .api import IsSuperadmin
from .leases import OrganizationScope
from .models import AuditEntry

# Fields whose change goes into the audit detail.
AUDITED = {
    "name": "název",
    "address": "adresa",
    "kind": "druh",
    "status": "stav",
    "area": "plocha",
    "layout": "dispozice",
    "floor": "podlaží",
    "asking_rent": "nabízené nájemné",
    "asking_services": "nabízené zálohy",
    "available_from": "volné od",
    "description": "popis",
}


def _shown(prop: Property, key: str) -> str:
    value = getattr(prop, key)
    if key in ("kind", "status"):
        return getattr(prop, f"get_{key}_display")()
    if key == "description":
        return "…" if value else "—"
    return "—" if value in (None, "") else str(value)


class PropertyViewSet(OrganizationScope, viewsets.ModelViewSet):
    permission_classes = [IsSuperadmin]
    serializer_class = PropertySerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return (
            Property.objects.filter(organization=self.organization)
            .prefetch_related(LEASES_FOR_SUMMARY, "photos")
            .order_by("name", "id")
        )

    def _row(self, prop: Property) -> dict:
        return {
            "id": prop.id,
            "name": prop.name,
            "address": prop.address,
            "kind": prop.kind,
            "status": prop.status,
            "occupancy": occupancy(prop, timezone.localdate()),
            "leases": len(prop.leases.all()),
            "photos": len(prop.photos.all()),
        }

    def list(self, request, *args, **kwargs):
        return Response([self._row(p) for p in self.get_queryset()])

    def retrieve(self, request, *args, **kwargs):
        prop = self.get_object()
        return Response(
            {
                **self.get_serializer(prop).data,
                "organization": {"id": self.organization.id, "name": self.organization.name},
                "leases": [lease_summary(lease) for lease in prop.leases.all()],
                "photos": len(prop.photos.all()),
            }
        )

    def _audit(self, text: str):
        self.audit(AuditEntry.Action.CHANGE_PROPERTY, text)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            prop = serializer.save(organization=self.organization)
            self._audit(f"Nová nemovitost {prop.name} ({prop.get_kind_display()})")
        return Response({"id": prop.id, "name": prop.name}, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        prop = self.get_object()
        before = {key: _shown(prop, key) for key in AUDITED}
        serializer = self.get_serializer(prop, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            prop = serializer.save()
            changes = [
                f"{label} {before[key]} → {_shown(prop, key)}"
                for key, label in AUDITED.items()
                if _shown(prop, key) != before[key]
            ]
            if changes:
                self._audit(f"{prop.name}: {', '.join(changes)}")
        return self.retrieve(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        prop = self.get_object()
        if prop.leases.exists() or prop.charge_rules.exists():
            raise Conflict(
                "Nemovitost má smlouvy. Nejdřív je smažte na stránce smlouvy v Administraci."
            )
        files = [(p.image.storage, p.image.name) for p in prop.photos.all()]
        with transaction.atomic():
            name = prop.name
            prop.delete()
            self._audit(f"Smazaná nemovitost {name} (fotky {len(files)})")
            transaction.on_commit(lambda: [storage.delete(n) for storage, n in files])
        return Response(status=status.HTTP_204_NO_CONTENT)
