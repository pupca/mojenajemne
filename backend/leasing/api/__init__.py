"""The manager API of the leasing app, split by area. URLs import the viewsets from here."""

from .common import LeaseChildViewSet, OrgModelViewSet, OrgRelatedField
from .lease_documents import LeaseDocumentViewSet
from .leases import AmendmentViewSet, ChargeRuleViewSet, LeaseViewSet
from .properties import PropertyPhotoViewSet, PropertyViewSet
from .tenants import TenantViewSet

__all__ = [
    "AmendmentViewSet",
    "ChargeRuleViewSet",
    "LeaseChildViewSet",
    "LeaseDocumentViewSet",
    "LeaseViewSet",
    "OrgModelViewSet",
    "OrgRelatedField",
    "PropertyPhotoViewSet",
    "PropertyViewSet",
    "TenantViewSet",
]
