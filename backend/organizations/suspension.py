"""Pozastavená organizace (#91): nobody reaches it, its jobs do not run, its data stays.

A person with access elsewhere (another organization, a lease at another landlord) still signs
in and simply does not see it; only someone whose every access is suspended is refused.
"""

from leasing.models import Lease

from .models import Membership, Organization

ACTIVE = {"suspended_at__isnull": True}


def message(names: list[str]) -> str:
    which = ", ".join(sorted(set(names)))
    return (
        f"Organizace {which} je pozastavená, přihlášení do ní teď nejde. "
        "Obraťte se na provozovatele MojeNajemne.cz."
    )


def locked_out(user) -> list[str]:
    """Names of the suspended organizations when they are the user's only access, else []."""
    if not user or not user.is_authenticated or user.is_superuser:
        return []
    orgs = Organization.objects.filter(
        pk__in=Membership.objects.filter(user=user).values("organization")
    ).union(
        Organization.objects.filter(
            pk__in=Lease.objects.filter(tenant__user=user).values("organization")
        )
    )
    orgs = list(orgs)
    if not orgs or any(o.suspended_at is None for o in orgs):
        return []
    return [o.name for o in orgs]
