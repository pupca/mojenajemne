"""add_member sets up an empty database: the owner's account and their organizations."""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from organizations.models import Membership, Organization

ORGS = ["--create-organization", "Rodina Nováků", "--create-organization", "Testovací"]


def bootstrap():
    call_command("add_member", "Majitel@Example.test", "--role", "owner", "--superadmin", *ORGS)


def test_creates_the_owner_and_both_organizations(db):
    bootstrap()
    user = get_user_model().objects.get()
    assert user.email == "majitel@example.test" and user.is_superuser
    assert not user.has_usable_password() and not user.is_staff
    orgs = Organization.objects.order_by("name")
    assert [o.name for o in orgs] == ["Rodina Nováků", "Testovací"]
    assert len({o.inbound_token for o in orgs}) == 2
    assert {(m.organization.name, m.role) for m in Membership.objects.all()} == {
        ("Rodina Nováků", "owner"),
        ("Testovací", "owner"),
    }


def test_running_it_again_creates_nothing_new(db):
    bootstrap()
    tokens = set(Organization.objects.values_list("inbound_token", flat=True))
    bootstrap()
    assert get_user_model().objects.count() == 1
    assert set(Organization.objects.values_list("inbound_token", flat=True)) == tokens
    assert Membership.objects.count() == 2


def test_refuses_ambiguous_input(db):
    with pytest.raises(CommandError, match="buď"):
        call_command("add_member", "a@example.test", "--organization", Organization().pk, *ORGS)
    Organization.objects.create(name="Dvojí")
    Organization.objects.create(name="Dvojí")
    with pytest.raises(CommandError, match="víc"):
        call_command("add_member", "a@example.test", "--create-organization", "Dvojí")
