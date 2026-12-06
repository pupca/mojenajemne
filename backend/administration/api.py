"""/api/admin/...: the platform administration for superadmins (#96).

Everyone else gets 404, as if the section did not exist.
"""

from django.contrib.auth import get_user_model
from django.db.models import Count, Max, Q
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from leasing.models import Lease, Tenant
from organizations.models import Membership, Organization

from . import impersonation
from .models import AuditEntry


class IsSuperadmin(permissions.BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active and user.is_superuser):
            raise NotFound()
        return True


class AdminViewSet(viewsets.ViewSet):
    permission_classes = [IsSuperadmin]


class OrganizationViewSet(AdminViewSet):
    """All organizations with their size and when someone from them last signed in."""

    def list(self, request):
        orgs = (
            Organization.objects.annotate(
                n_properties=Count("properties", distinct=True),
                n_leases=Count(
                    "leases", filter=~Q(leases__status=Lease.Status.DRAFT), distinct=True
                ),
                n_tenants=Count("tenants", distinct=True),
                last_login=Max("memberships__user__last_login"),
            )
            .prefetch_related("memberships__user")
            .order_by("name")
        )
        return Response(
            [
                {
                    "id": o.pk,
                    "name": o.name,
                    "created_at": o.created_at,
                    "owners": sorted(
                        m.user.email or m.user.username
                        for m in o.memberships.all()
                        if m.role == Membership.Role.OWNER
                    ),
                    "members": len(o.memberships.all()),
                    "properties": o.n_properties,
                    "leases": o.n_leases,
                    "tenants": o.n_tenants,
                    "last_login": o.last_login,
                }
                for o in orgs
            ]
        )


class UserViewSet(AdminViewSet):
    """Search over everyone with an account: managers and tenants with portal access."""

    LIMIT = 50

    def list(self, request):
        User = get_user_model()
        query = request.query_params.get("q", "").strip()
        users = User.objects.all()
        for word in query.split():
            users = users.filter(
                Q(email__icontains=word)
                | Q(username__icontains=word)
                | Q(first_name__icontains=word)
                | Q(last_name__icontains=word)
                | Q(tenant_profiles__name__icontains=word)
            )
        users = list(
            users.distinct()
            .annotate(google=Count("socialaccount", filter=Q(socialaccount__provider="google")))
            .order_by("username")[: self.LIMIT + 1]
        )
        more = len(users) > self.LIMIT
        users = users[: self.LIMIT]
        ids = [u.pk for u in users]
        memberships = {}
        for m in Membership.objects.filter(user_id__in=ids).select_related("organization"):
            memberships.setdefault(m.user_id, []).append(
                {"id": m.organization_id, "name": m.organization.name, "role": m.role}
            )
        rentals = {}
        for lease in (
            Lease.objects.filter(tenant__user_id__in=ids)
            .exclude(status=Lease.Status.DRAFT)
            .select_related("tenant", "property", "organization")
        ):
            rentals.setdefault(lease.tenant.user_id, []).append(
                {
                    "id": lease.pk,
                    "property": lease.property.name,
                    "organization": lease.organization.name,
                }
            )
        names = dict(
            Tenant.objects.filter(user_id__in=ids).values_list("user_id", "name").distinct()
        )
        return Response(
            {
                "more": more,
                "results": [
                    {
                        "id": u.pk,
                        "email": u.email or u.username,
                        "name": u.get_full_name() or names.get(u.pk, ""),
                        "is_superuser": u.is_superuser,
                        "is_active": u.is_active,
                        "last_login": u.last_login,
                        "date_joined": u.date_joined,
                        "password": u.has_usable_password(),
                        "google": bool(u.google),
                        "organizations": memberships.get(u.pk, []),
                        "leases": rentals.get(u.pk, []),
                    }
                    for u in users
                ],
            }
        )

    @action(detail=True, methods=["post"])
    def impersonate(self, request, pk=None):
        """Přihlásit se jako: the superadmin's session ends, the user's starts (#88)."""
        from organizations.api import _me

        target = get_user_model().objects.filter(pk=pk).first()
        if target is None:
            raise NotFound()
        try:
            impersonation.start(request, target)
        except impersonation.ImpersonationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(_me(target, request))


class AuditSerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)
    organization_name = serializers.CharField(source="organization.name", default="")

    class Meta:
        model = AuditEntry
        fields = [
            "id",
            "created_at",
            "action",
            "action_label",
            "actor_email",
            "target_email",
            "organization_name",
            "detail",
            "ip",
        ]


class AuditViewSet(AdminViewSet):
    def list(self, request):
        entries = AuditEntry.objects.select_related("organization")[:200]
        return Response(AuditSerializer(entries, many=True).data)
