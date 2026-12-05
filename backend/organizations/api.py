from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import Membership


def _me(user) -> dict:
    memberships = Membership.objects.filter(user=user).select_related("organization")
    return {
        "id": user.pk,
        "email": user.email,
        "name": user.get_full_name() or user.get_username(),
        "is_staff": user.is_staff,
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
    login(request, user)
    return Response(_me(user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def me(request):
    return Response(_me(request.user))
