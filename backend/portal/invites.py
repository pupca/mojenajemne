"""Portal accounts for tenants.

The lease's tenant logs into the tenant portal. A manager invites them (or the first
signature request does); the invitation creates an account without a password and e-mails a
link to set one. Google login works too, for the same verified e-mail.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Q
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

import mailing
from mailing import Action, Email, app_url, b, password_days
from organizations.landlord import address_tenant


class InviteError(Exception):
    pass


def portal_link(lease=None) -> str:
    return app_url(f"/portal/{lease.pk}") if lease else app_url("/portal")


def password_link(user) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return app_url(f"/heslo/{uid}/{default_token_generator.make_token(user)}")


def can_log_in(tenant) -> bool:
    """The tenant has an account they have already used or can use (a password is set)."""
    user = tenant.user
    return bool(user and user.is_active and (user.has_usable_password() or user.last_login))


def portal_status(tenant) -> str:
    if tenant.user_id is None:
        return "none"
    return "active" if tenant.user.last_login else "invited"


def _account_for(tenant):
    User = get_user_model()
    if tenant.user_id:
        return tenant.user
    email = tenant.email.strip().lower()
    user = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).first()
    if user is None:
        first, _, last = tenant.name.strip().rpartition(" ")
        user = User.objects.create_user(
            username=email, email=email, first_name=first or last, last_name=last if first else ""
        )  # No password: the invitation link sets one.
    return user


def invite(tenant, document=None) -> None:
    """Gives the tenant a portal account (or reuses theirs) and e-mails how to log in."""
    if not tenant.email:
        raise InviteError("Nájemník nemá e-mail. Doplňte ho a pozvěte ho znovu.")
    user = _account_for(tenant)
    if not user.is_active:
        raise InviteError("Účet s tímto e-mailem je zablokovaný.")
    tenant.user = user
    tenant.portal_invited_at = timezone.now()
    tenant.save(update_fields=["user", "portal_invited_at"])

    lease = tenant.leases.select_related("property", "organization").first()
    organization = lease.organization.name if lease else tenant.organization.name
    paragraphs = [
        f"{b(organization)} vás zve do portálu nájemníka aplikace MojeNajemne.cz.",
        "V portálu vidíte, kolik a kdy platit, platební údaje s QR kódem, historii plateb "
        "a dokumenty ke smlouvě.",
    ]
    if document is not None:
        paragraphs.append(f"Čeká tam na vás k podpisu dokument {b(document.title)}.")
    notes = []
    if can_log_in(tenant):
        action = Action("Otevřít portál", portal_link(lease))
    else:
        action = Action("Nastavit heslo", password_link(user))
        paragraphs.append(f"Nejdřív si nastavte heslo. Odkaz platí {password_days()} dní.")
        if settings.GOOGLE_CLIENT_ID:
            notes.append(f"Můžete se také přihlásit přes Google s e-mailem {b(user.email)}.")
    subject = "Dokument k podpisu" if document is not None else "Pozvánka do portálu nájemníka"
    mailing.send(
        address_tenant(
            Email(
                subject=f"{subject} · {organization}",
                preheader=(
                    f"{organization} vás žádá o podpis dokumentu {document.title}."
                    if document is not None
                    else f"{organization} vás zve do portálu nájemníka."
                ),
                paragraphs=paragraphs,
                action=action,
                notes=notes,
                organization=organization,
            ),
            lease.organization if lease else tenant.organization,
        ),
        [user.email],
        organization=lease.organization if lease else tenant.organization,
        kind="signature_request" if document is not None else "portal_invite",
        lease=lease,
    )


def send_password_reset(email: str) -> None:
    """Silently does nothing for unknown e-mails, so the form does not reveal accounts."""
    User = get_user_model()
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is None:
        return
    send_password_link(user)


def send_password_link(user, *, by_operator: bool = False) -> None:
    """The e-mail with a link to set a new password; the password itself never passes here."""
    first = (
        f"provozovatel aplikace MojeNajemne.cz vám posílá odkaz pro nastavení hesla k účtu "
        f"{b(user.email)}."
        if by_operator
        else "někdo (nejspíš vy) požádal o nové heslo k účtu "
        f"{b(user.email)} v aplikaci MojeNajemne.cz."
    )
    mailing.send(
        Email(
            subject="Nové heslo · MojeNajemne.cz",
            preheader="Odkaz pro nastavení nového hesla.",
            paragraphs=[
                first,
                f"Nové heslo si nastavíte přes odkaz níže. Odkaz platí {password_days()} dní.",
            ],
            action=Action("Nastavit nové heslo", password_link(user)),
            notes=["Pokud jste o nové heslo nežádali, e-mail ignorujte. Heslo zůstane beze změny."],
        ),
        [user.email],
        kind="password_reset",
    )
