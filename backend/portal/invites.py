"""Portal accounts for tenants.

The lease's contact person logs into the tenant portal. A manager invites them (or the first
signature request does); the invitation creates an account without a password and e-mails a
link to set one. Google login works too, for the same verified e-mail.
"""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db.models import Q
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode


class InviteError(Exception):
    pass


def _base() -> str:
    return settings.APP_BASE_URL.rstrip("/")


def portal_link(lease=None) -> str:
    return f"{_base()}/portal/{lease.pk}" if lease else f"{_base()}/portal"


def password_link(user) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return f"{_base()}/heslo/{uid}/{default_token_generator.make_token(user)}"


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

    lease = tenant.contact_for.select_related("property", "organization").first()
    organization = lease.organization.name if lease else tenant.organization.name
    lines = [f"Dobrý den,\n\n{organization} vás zve do portálu nájemníka Moje nájemné."]
    lines.append("V portálu vidíte, kolik a kdy platit, historii plateb a dokumenty ke smlouvě.")
    if document is not None:
        lines.append(f"Čeká tam na vás k podpisu dokument „{document.title}“.")
    if can_log_in(tenant):
        lines.append(f"Přihlaste se svým účtem:\n{portal_link(lease)}")
    else:
        lines.append(
            f"Nastavte si heslo (odkaz platí {settings.PASSWORD_RESET_TIMEOUT // 86400} dní):\n"
            f"{password_link(user)}"
        )
        if settings.GOOGLE_CLIENT_ID:
            lines.append(f"Můžete se také přihlásit přes Google s e-mailem {user.email}.")
    subject = "Dokument k podpisu" if document is not None else "Pozvánka do portálu nájemníka"
    send_mail(f"{subject} · {organization}", "\n\n".join(lines) + "\n", None, [user.email])


def send_password_reset(email: str) -> None:
    """Silently does nothing for unknown e-mails, so the form does not reveal accounts."""
    User = get_user_model()
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is None:
        return
    send_mail(
        "Nové heslo · Moje nájemné",
        "Dobrý den,\n\nnové heslo si nastavíte zde (odkaz platí "
        f"{settings.PASSWORD_RESET_TIMEOUT // 86400} dní):\n{password_link(user)}\n\n"
        "Pokud jste o nové heslo nežádali, e-mail ignorujte.\n",
        None,
        [user.email],
    )
