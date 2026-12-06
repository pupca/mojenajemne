"""People in an organization: invitations, roles and removal.

The owner invites a person by e-mail. The invitation creates an account without a password
(or reuses an existing one) and e-mails a link to set the password; Google login works for
the same e-mail. Only owners manage people, and an organization always keeps one owner.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

import mailing
from mailing import Action, Email, app_url, b, password_days
from portal.invites import password_link

from .models import Membership, Organization


class MemberError(Exception):
    def __init__(self, message: str, field: str = "detail"):
        super().__init__(message)
        self.field = field


def status(membership: Membership) -> str:
    """'active' once the person has logged in, else 'invited'."""
    return "active" if membership.user.last_login else "invited"


def send_invitation(membership: Membership, inviter) -> None:
    user = membership.user
    org = membership.organization
    who = inviter.get_full_name() or inviter.email
    role = membership.get_role_display().lower()
    paragraphs = [
        f"{b(who)} vás zve do organizace {b(org.name)} v aplikaci MojeNajemne.cz jako {role}.",
        "Budete v ní evidovat nemovitosti, nájemníky, smlouvy a platby.",
    ]
    notes = []
    if user.has_usable_password() or user.last_login:
        action = Action("Otevřít MojeNajemne.cz", app_url("/prehled"))
        paragraphs.append("Přihlaste se svým účtem, organizaci najdete v menu organizace.")
    else:
        action = Action("Nastavit heslo", password_link(user))
        paragraphs.append(f"Nejdřív si nastavte heslo. Odkaz platí {password_days()} dní.")
        if settings.GOOGLE_CLIENT_ID:
            notes.append(f"Můžete se také přihlásit přes Google s e-mailem {b(user.email)}.")
    mailing.send(
        Email(
            subject=f"Pozvánka do organizace {org.name}",
            preheader=f"{who} vás zve do organizace {org.name}.",
            paragraphs=paragraphs,
            action=action,
            notes=notes,
            organization=org.name,
        ),
        [user.email],
        organization=org,
        kind="member_invite",
    )
    membership.invited_at = timezone.now()
    membership.invited_by = inviter
    membership.save(update_fields=["invited_at", "invited_by"])


def invite(
    organization: Organization, inviter, email: str, name: str, role: str, send: bool = True
) -> Membership:
    """Adds the person; with send=False the caller e-mails the invitation after its commit."""
    email = email.strip().lower()
    try:
        validate_email(email)
    except ValidationError as exc:
        raise MemberError("Zadejte platný e-mail.", "email") from exc
    User = get_user_model()
    try:
        with transaction.atomic():
            user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
            if user is not None and not user.is_active:
                raise MemberError("Účet s tímto e-mailem je zablokovaný.", "email")
            if user is not None and not user.email:  # Older accounts had only a username.
                user.email = email
                user.save(update_fields=["email"])
            if user is None:
                first, _, last = name.strip().rpartition(" ")
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    first_name=first or last,
                    last_name=last if first else "",
                )  # No password: the invitation link sets one.
            membership = Membership.objects.create(user=user, organization=organization, role=role)
    except IntegrityError as exc:  # Already a member (or the same invitation running twice).
        raise MemberError("Tento člověk už v organizaci je.", "email") from exc
    if send:
        send_invitation(membership, inviter)  # After commit: no e-mail for a rolled-back invite.
    return membership


def _not_self(membership: Membership, actor) -> None:
    if membership.user_id == actor.pk:
        raise MemberError("Svoji roli ani členství měnit nemůžete, požádejte jiného vlastníka.")


LAST_OWNER = (
    "Organizace musí mít aspoň jednoho vlastníka. Nejdřív udělejte vlastníkem někoho dalšího."
)


def _keeps_an_owner(membership: Membership) -> None:
    """Raises when the change would leave the organization without an owner."""
    if membership.role != Membership.Role.OWNER:
        return
    others = Membership.objects.select_for_update().filter(
        organization_id=membership.organization_id, role=Membership.Role.OWNER
    )
    if not others.exclude(pk=membership.pk).exists():
        raise MemberError(LAST_OWNER)


@transaction.atomic
def change_role(membership: Membership, actor, role: str) -> Membership:
    membership = Membership.objects.select_for_update().get(pk=membership.pk)
    _not_self(membership, actor)
    if role != Membership.Role.OWNER:
        _keeps_an_owner(membership)
    membership.role = role
    membership.save(update_fields=["role"])
    return membership


@transaction.atomic
def remove(membership: Membership, actor) -> None:
    membership = Membership.objects.select_for_update().get(pk=membership.pk)
    _not_self(membership, actor)
    _keeps_an_owner(membership)
    membership.delete()
