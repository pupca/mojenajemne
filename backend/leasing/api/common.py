"""Pieces shared by the leasing API modules."""

import datetime as dt

from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status, viewsets
from rest_framework.exceptions import APIException

from organizations.permissions import OrganizationScopedMixin

from ..models import (
    Lease,
    Property,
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


def upcoming_lease(prop: Property, today: dt.date) -> Lease | None:
    """The nearest started lease that begins after today (#46): the property is promised."""
    future = [
        lease
        for lease in prop.leases.all()
        if lease.status == Lease.Status.ACTIVE and lease.start_date > today
    ]
    return min(future, key=lambda lease: lease.start_date, default=None)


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
        "tenant": {"id": lease.tenant_id, "name": lease.tenant.name},
        "tenant_names": lease.tenant_names,
        "start_date": lease.start_date,
        "end_date": lease.end_date,
        "status": lease.status,
    }


# Leases with everything lease_summary needs, newest first.
LEASES_FOR_SUMMARY = Prefetch(
    "leases",
    queryset=Lease.objects.select_related("property", "tenant")
    .prefetch_related("co_tenants")
    .order_by("-start_date", "-id"),
)


CONTACT_FIELDS = {"email": "e-mail", "phone": "telefon"}


def missing_contact_fields(data) -> dict[str, str]:
    """Errors for a lease tenant's missing e-mail or phone: the app writes to them."""
    get = data.get if isinstance(data, dict) else lambda key: getattr(data, key, "")
    return {
        key: f"Nájemník smlouvy musí mít {label}."
        for key, label in CONTACT_FIELDS.items()
        if not (get(key) or "").strip()
    }


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Konflikt se stavem objektu."


class OrgModelViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    model = None

    def get_queryset(self):
        return self.model.objects.filter(organization=self.organization)

    def perform_create(self, serializer):
        serializer.save(organization=self.organization)


class LeaseChildViewSet(OrganizationScopedMixin, viewsets.GenericViewSet):
    """Base for resources nested under /leases/<lease_id>/."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.lease = get_object_or_404(
            Lease, organization=self.organization, pk=self.kwargs["lease_id"]
        )
