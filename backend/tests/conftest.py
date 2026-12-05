import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from leasing.models import ChargeRule, Lease, Property, Tenant, Unit
from organizations.models import Membership, Organization


@pytest.fixture
def pilot(db):
    """The pilot scenario from mojenajemne-pilot.md: flat 2B, parking G12, 25 000 + 3 000 Kč."""
    org = Organization.objects.create(name="Pilot")
    user = get_user_model().objects.create_user("spravce@pilot.test", password="x")
    Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
    house = Property.objects.create(organization=org, name="Pod Dvorem 12")
    flat = Unit.objects.create(organization=org, property=house, label="Byt 2B")
    parking = Unit.objects.create(
        organization=org, property=house, label="Stání G12", kind=Unit.Kind.PARKING
    )
    lease = Lease.objects.create(
        organization=org,
        unit=flat,
        start_date=dt.date(2026, 6, 1),
        status=Lease.Status.ACTIVE,
        due_day=15,
        variable_symbol="2026002",
        bank_account="19-2000145399/0800",
    )
    tenant = Tenant.objects.create(organization=org, name="Jana Nováková")
    lease.tenants.add(tenant)
    for key, kind, label, amount in [
        ("rent", "rent", "Nájemné", 25_000_00),
        ("advance-services", "advance", "Zálohy na služby", 3_000_00),
    ]:
        ChargeRule.objects.create(
            organization=org,
            lease=lease,
            item_key=key,
            kind=kind,
            label=label,
            amount=amount,
            valid_from=lease.start_date,
        )
    client = APIClient()
    client.force_authenticate(user)
    return {
        "org": org,
        "user": user,
        "lease": lease,
        "tenant": tenant,
        "parking": parking,
        "client": client,
    }


@pytest.fixture
def outsider(db):
    """A manager of a second organization."""
    org = Organization.objects.create(name="Druhá správa")
    user = get_user_model().objects.create_user("spravce@druha.test", password="x")
    Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
    client = APIClient()
    client.force_authenticate(user)
    return {"org": org, "client": client}


def lease_url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/{suffix}"
