"""Administrace → nájemníci organizace (#120).

/api/admin/organizations/<org>/tenants/: the app's tenant serializer (same validation) for a
superadmin, suspended organizations included. Tenants are created with a lease in the app; here
they are edited, invited to the portal and deleted only without leases. The audit records which
fields changed, never the values of the identity document or the birth date.
"""

from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from leasing.api.common import LEASES_FOR_SUMMARY, Conflict
from leasing.api.tenants import TenantSerializer
from leasing.models import Lease, Tenant
from ledger.services import balances_by_lease
from portal import invites

from .api import IsSuperadmin
from .leases import OrganizationScope
from .models import AuditEntry

AUDITED = {
    "name": "jméno",
    "email": "e-mail",
    "phone": "telefon",
    "payment_account": "účet",
    "permanent_address": "trvalé bydliště",
    "delivery_address": "adresa pro doručování",
    "vat_payer": "plátce DPH",
    "note": "poznámka",
}
# Changed, but the values stay out of the audit.
HIDDEN = {"birth_date": "datum narození", "id_kind": "druh dokladu", "id_number": "číslo dokladu"}


def _shown(value) -> str:
    if isinstance(value, bool):
        return "ano" if value else "ne"
    return str(value) if value not in (None, "") else "—"


class TenantViewSet(
    OrganizationScope,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsSuperadmin]
    serializer_class = TenantSerializer
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return (
            Tenant.objects.filter(organization=self.organization)
            .select_related("user")
            .prefetch_related(LEASES_FOR_SUMMARY)
            .order_by("name", "id")
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if getattr(self, "action", None) == "list":
            ids = Lease.objects.filter(organization=self.organization).values_list("id", flat=True)
            context["balances"] = balances_by_lease(ids)
        return context

    def retrieve(self, request, *args, **kwargs):
        tenant = self.get_object()
        return Response(
            {
                **self.get_serializer(tenant).data,
                "organization": {"id": self.organization.id, "name": self.organization.name},
            }
        )

    def _audit(self, text: str):
        self.audit(AuditEntry.Action.CHANGE_TENANT, text)

    def partial_update(self, request, *args, **kwargs):
        tenant = self.get_object()
        before = {key: getattr(tenant, key) for key in (*AUDITED, *HIDDEN)}
        serializer = self.get_serializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            tenant = serializer.save()
            changes = [
                f"{label} {_shown(before[key])} → {_shown(getattr(tenant, key))}"
                if key in AUDITED
                else f"{label} změněno"
                for key, label in {**AUDITED, **HIDDEN}.items()
                if getattr(tenant, key) != before[key]
            ]
            if changes:
                self._audit(f"{before['name']}: {', '.join(changes)}")
        return self.retrieve(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        tenant = self.get_object()
        if tenant.leases.exists():
            raise Conflict("Nájemník má smlouvy. Nejdřív je smažte na stránce smlouvy.")
        with transaction.atomic():
            name = tenant.name
            tenant.delete()
            self._audit(f"Smazaný nájemník {name}")
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="portal-invite")
    def portal_invite(self, request, *args, **kwargs):
        """Access to the tenant portal and an e-mail how to log in, as in the app."""
        tenant = self.get_object()
        if self.organization.suspended_at:
            raise Conflict(
                "Organizace je pozastavená, portál nájemník neuvidí. Nejdřív ji obnovte."
            )
        if not tenant.leases.exists():
            raise ValidationError({"detail": "Do portálu se zve nájemník se smlouvou."})
        try:
            invites.invite(tenant)
        except invites.InviteError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        self._audit(f"{tenant.name}: pozvánka do portálu na {tenant.email}")
        return self.retrieve(request, *args, **kwargs)
