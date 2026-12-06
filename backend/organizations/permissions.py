"""Organization scoping for the API.

Every org-scoped endpoint lives under /api/orgs/<org_id>/. The view resolves the organization
only through the requesting user's memberships, so an object from another organization is
reported as not found rather than forbidden.
"""

from django.shortcuts import get_object_or_404
from rest_framework import permissions

from .models import Membership, Organization


class IsOrganizationManager(permissions.BasePermission):
    def has_permission(self, request, view) -> bool:
        return bool(request.user and request.user.is_authenticated)


class OrganizationScopedMixin:
    """Resolve `self.organization` from the URL and restrict querysets to it."""

    permission_classes = [IsOrganizationManager]
    manager_roles = (Membership.Role.OWNER, Membership.Role.MANAGER)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.organization = get_object_or_404(
            Organization,
            pk=self.kwargs["org_id"],
            memberships__user=request.user,
            memberships__role__in=self.manager_roles,
            suspended_at__isnull=True,  # Pozastavená (#91): as if it did not exist.
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["organization"] = getattr(self, "organization", None)
        return context
