"""What tenants see of their landlord (#101): the portal card, Reply-To and the e-mail footer.

Only the profile (#100) and the contacts marked "ukázat nájemníkům"; hidden contacts and the
organization's internal data never leave here. With nothing filled in, the first owner's e-mail
stands in, so a tenant always has somewhere to write.
"""

from .models import Membership, Organization


def _owner_email(org: Organization) -> str:
    owner = (
        Membership.objects.filter(
            organization=org, role=Membership.Role.OWNER, user__is_active=True
        )
        .exclude(user__email="")
        .select_related("user")
        .order_by("created_at")
        .first()
    )
    return owner.user.email if owner else ""


def card(org: Organization) -> dict:
    contacts = [
        {"name": c.name, "role": c.role, "phone": c.phone, "email": c.email}
        for c in org.contacts.filter(public=True)
    ]
    email, phone = org.contact_email, org.contact_phone
    if not (email or phone or contacts):
        email = _owner_email(org)
    return {
        "kind": org.landlord_kind,
        "name": org.landlord_display_name,
        "ico": org.ico,
        "dic": org.dic,
        "address": org.address,
        "email": email,
        "phone": phone,
        "contacts": contacts,
    }


def reply_to(landlord: dict) -> str:
    """The landlord's e-mail, else the first shown contact's."""
    if landlord["email"]:
        return landlord["email"]
    return next((c["email"] for c in landlord["contacts"] if c["email"]), "")


def footer(landlord: dict) -> list[str]:
    """Lines under a tenant's e-mail: the landlord and whom to call."""
    main = ", ".join(x for x in [landlord["phone"], landlord["email"]] if x)
    lines = [f"Pronajímatel: {landlord['name']}" + (f", {main}" if main else "")]
    for c in landlord["contacts"]:
        reach = ", ".join(x for x in [c["phone"], c["email"]] if x)
        lines.append(f"{c['name']}" + (f" ({c['role']})" if c["role"] else "") + f": {reach}")
    return lines


def address_tenant(email, org: Organization):
    """Fill in who the tenant's e-mail is from and where replies go."""
    landlord = card(org)
    email.organization = landlord["name"]
    email.reply_to = reply_to(landlord)
    email.contact = footer(landlord)
    return email
