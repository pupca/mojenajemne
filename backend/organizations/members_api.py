"""/api/orgs/<id>/members/: everyone in the organization sees the list, owners manage it."""

from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from . import members
from .models import Membership
from .permissions import OrganizationScopedMixin

OWNERS_ONLY = "Lidi v organizaci spravuje její vlastník."


class MemberSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    status = serializers.SerializerMethodField()
    is_me = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["id", "name", "email", "role", "role_label", "status", "invited_at", "is_me"]
        read_only_fields = ["invited_at"]

    def get_name(self, obj) -> str:
        return obj.user.get_full_name() or self.get_email(obj)

    def get_email(self, obj) -> str:
        return obj.user.email or obj.user.get_username()

    def get_status(self, obj) -> str:
        return members.status(obj)

    def get_is_me(self, obj) -> bool:
        return obj.user_id == self.context["request"].user.pk


class InviteSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(choices=Membership.Role.choices, default=Membership.Role.MANAGER)


class RoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=Membership.Role.choices)


class MemberViewSet(
    OrganizationScopedMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MemberSerializer

    def get_queryset(self):
        return (
            Membership.objects.filter(organization=self.organization)
            .select_related("user", "organization")
            .order_by("user__first_name", "user__last_name", "user__email")
        )

    def _owner_only(self):
        if not Membership.objects.filter(
            organization=self.organization, user=self.request.user, role=Membership.Role.OWNER
        ).exists():
            raise PermissionDenied(OWNERS_ONLY)

    def _error(self, exc: members.MemberError) -> Response:
        return Response({exc.field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    def create(self, request, *args, **kwargs):
        self._owner_only()
        data = InviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            membership = members.invite(self.organization, request.user, **data.validated_data)
        except members.MemberError as exc:
            return self._error(exc)
        return Response(self.get_serializer(membership).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        self._owner_only()
        data = RoleSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            membership = members.change_role(
                self.get_object(), request.user, data.validated_data["role"]
            )
        except members.MemberError as exc:
            return self._error(exc)
        return Response(self.get_serializer(membership).data)

    def destroy(self, request, *args, **kwargs):
        self._owner_only()
        try:
            members.remove(self.get_object(), request.user)
        except members.MemberError as exc:
            return self._error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def resend(self, request, *args, **kwargs):
        self._owner_only()
        membership = self.get_object()
        members.send_invitation(membership, request.user)
        return Response(self.get_serializer(membership).data)
