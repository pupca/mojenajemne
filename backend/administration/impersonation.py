"""Přihlásit se jako (#88): a superadmin continues as another user, the simple way.

The superadmin's own session ends; the only way back is to log out and log in again. The new
session remembers who switched, so the app shows a banner and refuses what must stay personal:
signing or declining documents and setting a password.
"""

from django.contrib.auth import login, logout
from rest_framework.exceptions import PermissionDenied

from .models import AuditEntry, record

SESSION_KEY = "impersonated_by"


class ImpersonationError(Exception):
    pass


def impersonator(request) -> dict | None:
    """{"id", "email"} of the superadmin who switched into this session, else None."""
    session = getattr(request, "session", None)
    return session.get(SESSION_KEY) if session is not None else None


def deny_if_impersonating(request, what: str) -> None:
    if impersonator(request):
        raise PermissionDenied(
            f"Po přihlášení přes administraci nejde {what} za uživatele. Musí to udělat on sám."
        )


def start(request, target):
    admin = request.user
    if target.pk == admin.pk:
        raise ImpersonationError("Sám za sebe se přihlásit nejde.")
    if target.is_superuser:
        raise ImpersonationError("Za jiného superadmina se přihlásit nejde.")
    if not target.is_active:
        raise ImpersonationError("Účet je deaktivovaný.")
    record(
        AuditEntry.Action.IMPERSONATE,
        actor=admin,
        target_user=target,
        detail="Přihlášení jako uživatel z administrace.",
        request=request,
    )
    # The switch is not the user's own sign-in: keep their last login (it also says whether a
    # tenant has used their portal invitation).
    last_login = target.last_login
    logout(request)
    login(request, target, backend="django.contrib.auth.backends.ModelBackend")
    type(target).objects.filter(pk=target.pk).update(last_login=last_login)
    target.last_login = last_login
    request.session[SESSION_KEY] = {"id": str(admin.pk), "email": admin.email or admin.username}
    return target
