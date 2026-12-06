"""Tenants and their portal invitations."""

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from portal import invites

from ..models import (
    Lease,
    Tenant,
)
from .common import (
    LEASES_FOR_SUMMARY,
    Conflict,
    OrgModelViewSet,
    is_current,
    lease_summary,
    missing_contact_fields,
)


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

    def validate(self, attrs):
        if self.instance is not None and self.instance.contact_for.exists():
            keys = ("email", "phone")
            merged = {key: attrs.get(key, getattr(self.instance, key)) for key in keys}
            if errors := missing_contact_fields(merged):
                raise serializers.ValidationError(errors)
        return attrs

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
