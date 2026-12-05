"""IDs are UUIDv7: not guessable, in creation order, and a malformed ID is just "not found"."""

import uuid

from config.ids import parse_id, uuid7
from leasing.models import Property


def test_uuid7_is_version_7_and_increasing():
    ids = [uuid7() for _ in range(5000)]  # many within one millisecond
    assert all(i.version == 7 and i.variant == uuid.RFC_4122 for i in ids)
    assert ids == sorted(ids) and len(set(ids)) == len(ids)


def test_parse_id():
    value = uuid7()
    assert parse_id(str(value)) == value
    assert parse_id("12") is None and parse_id(None) is None and parse_id("x" * 36) is None


def test_records_get_uuid_keys_in_creation_order(pilot):
    first = Property.objects.create(organization=pilot["org"], name="A", address="Ulice 1")
    second = Property.objects.create(organization=pilot["org"], name="A", address="Ulice 1")
    assert isinstance(first.pk, uuid.UUID)
    # Same name: the id tiebreaker of the default ordering keeps creation order.
    assert list(Property.objects.filter(name="A")) == [first, second]


def test_malformed_ids_are_not_found(pilot):
    p = pilot
    org = f"/api/orgs/{p['org'].pk}"
    assert p["client"].get("/api/orgs/1/leases/").status_code == 404
    assert p["client"].get(f"{org}/leases/12/").status_code == 404
    assert p["client"].get(f"{org}/leases/{uuid7()}/").status_code == 404
    assert p["client"].get(f"{org}/payments/?lease=12").json() == []
    assert p["client"].get(f"{org}/payments/?lease={p['lease'].pk}").status_code == 200
