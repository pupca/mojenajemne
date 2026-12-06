from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from administration.impersonation import impersonator
from leasing.models import Lease
from portal import invites

from . import suspension
from .models import Membership


def _me(user, request=None) -> dict:
    memberships = (
        Membership.objects.filter(user=user, organization__suspended_at__isnull=True)
        .select_related("organization")
        .order_by("pk")
    )
    return {
        "id": user.pk,
        "email": user.email,
        "name": user.get_full_name() or user.get_username(),
        # Administrace (#96): the operator's section at /admin.
        "is_superuser": user.is_superuser,
        # Přihlásit se jako (#88): the superadmin who switched into this session.
        "impersonated_by": (impersonator(request) or {}).get("email") if request else None,
        # Tenant portal: the user is the tenant of at least one lease.
        "portal": Lease.objects.filter(
            tenant__user=user, organization__suspended_at__isnull=True
        ).exists(),
        "organizations": [
            {"id": m.organization_id, "name": m.organization.name, "role": m.role}
            for m in memberships
        ],
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def csrf(request):
    """Sets the CSRF cookie for the SPA and says which login methods are available."""
    google = bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)
    return Response({"csrfToken": get_token(request), "google": google})


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):
    data = LoginSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    user = authenticate(request, **data.validated_data)
    if user is None:
        return Response(
            {"detail": "Neplatné přihlašovací údaje."}, status=status.HTTP_400_BAD_REQUEST
        )
    if names := suspension.locked_out(user):
        return Response({"detail": suspension.message(names)}, status=status.HTTP_403_FORBIDDEN)
    login(request, user)
    return Response(_me(user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def me(request):
    if names := suspension.locked_out(request.user):
        logout(request)  # Suspended while signed in: the session ends here.
        return Response({"detail": suspension.message(names)}, status=status.HTTP_403_FORBIDDEN)
    return Response(_me(request.user, request))


def _user_from(uid: str, token: str):
    """The user of a valid invitation or reset link, else None."""
    from django.utils.encoding import force_str
    from django.utils.http import urlsafe_base64_decode

    try:
        user = get_user_model().objects.get(
            pk=force_str(urlsafe_base64_decode(uid)), is_active=True
        )
    except (ValueError, TypeError, OverflowError, get_user_model().DoesNotExist):
        return None
    return user if default_token_generator.check_token(user, token) else None


INVALID_LINK = "Odkaz neplatí nebo už byl použit. Nechte si poslat nový."


@api_view(["POST"])
@permission_classes([AllowAny])
def password_check(request):
    user = _user_from(str(request.data.get("uid", "")), str(request.data.get("token", "")))
    if user is None:
        return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"email": user.email})


@api_view(["POST"])
@permission_classes([AllowAny])
def password_set(request):
    """Sets the password from an invitation or reset link and logs the user in."""
    user = _user_from(str(request.data.get("uid", "")), str(request.data.get("token", "")))
    if user is None:
        return Response({"detail": INVALID_LINK}, status=status.HTTP_400_BAD_REQUEST)
    password = str(request.data.get("password", ""))
    try:
        validate_password(password, user)
    except ValidationError as exc:
        return Response({"password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
    user.set_password(password)
    user.save(update_fields=["password"])  # Changes the hash, so the link stops working.
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return Response(_me(user))


@api_view(["POST"])
@permission_classes([AllowAny])
def password_reset(request):
    email = str(request.data.get("email", "")).strip()
    if email:
        invites.send_password_reset(email)
    return Response({"detail": "Pokud k e-mailu existuje účet, poslali jsme na něj odkaz."})
