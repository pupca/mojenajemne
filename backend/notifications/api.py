"""/api/orgs/<id>/notifications/...: settings, sent e-mails and reminders (#44)."""

from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from organizations.models import Membership
from organizations.permissions import OrganizationScopedMixin

from . import services
from .models import Kind, Reminder, SentEmail

ORG_FIELDS = [
    "notify_tenant_payment_received",
    "notify_tenant_extra_charge",
    "reminders_enabled",
    "reminder_after_days",
    "reminder_repeat_days",
]
MINE_FIELDS = ["notify_bank_review", "notify_bank_auto", "notify_tenant_signed"]


class OrganizationSettingsSerializer(serializers.Serializer):
    notify_tenant_payment_received = serializers.BooleanField(required=False)
    notify_tenant_extra_charge = serializers.BooleanField(required=False)
    reminders_enabled = serializers.BooleanField(required=False)
    reminder_after_days = serializers.IntegerField(min_value=1, max_value=90, required=False)
    reminder_repeat_days = serializers.IntegerField(min_value=3, max_value=90, required=False)


class MineSerializer(serializers.Serializer):
    notify_bank_review = serializers.BooleanField(required=False)
    notify_bank_auto = serializers.BooleanField(required=False)
    notify_tenant_signed = serializers.BooleanField(required=False)


class SettingsViewSet(OrganizationScopedMixin, viewsets.ViewSet):
    """GET the settings; PATCH {organization: {...}} (owner) and/or {mine: {...}}."""

    def _membership(self):
        return Membership.objects.get(organization=self.organization, user=self.request.user)

    def _data(self):
        membership = self._membership()
        return {
            "organization": {f: getattr(self.organization, f) for f in ORG_FIELDS},
            "mine": {f: getattr(membership, f) for f in MINE_FIELDS},
            "can_edit_organization": membership.role == Membership.Role.OWNER,
        }

    def list(self, request, *args, **kwargs):
        return Response(self._data())

    def partial_update(self, request, *args, **kwargs):
        return self._update(request)

    @action(detail=False, methods=["patch"], url_path="update")
    def update_settings(self, request, *args, **kwargs):
        return self._update(request)

    def _update(self, request):
        membership = self._membership()
        org_data = request.data.get("organization")
        mine_data = request.data.get("mine")
        if org_data is not None:
            if membership.role != Membership.Role.OWNER:
                raise PermissionDenied("Upozornění nájemníkům a upomínky nastavuje vlastník.")
            serializer = OrganizationSettingsSerializer(data=org_data, partial=True)
            serializer.is_valid(raise_exception=True)
            for key, value in serializer.validated_data.items():
                setattr(self.organization, key, value)
            self.organization.save(update_fields=list(serializer.validated_data) or None)
        if mine_data is not None:
            serializer = MineSerializer(data=mine_data, partial=True)
            serializer.is_valid(raise_exception=True)
            for key, value in serializer.validated_data.items():
                setattr(membership, key, value)
            if serializer.validated_data:
                membership.save(update_fields=list(serializer.validated_data))
        return Response(self._data())


def _lease_ref(lease):
    if lease is None:
        return None
    return {"id": lease.pk, "label": f"{lease.property.name} ({lease.tenant.name})"}


class SentEmailSerializer(serializers.ModelSerializer):
    kind_label = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    lease = serializers.SerializerMethodField()

    class Meta:
        model = SentEmail
        fields = [
            "id",
            "kind",
            "kind_label",
            "recipients",
            "subject",
            "status",
            "status_label",
            "error",
            "lease",
            "created_at",
        ]

    def get_kind_label(self, obj) -> str:
        return Kind(obj.kind).label if obj.kind in Kind.values else ""

    def get_lease(self, obj):
        return _lease_ref(obj.lease)


class SentEmailViewSet(OrganizationScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """The newest 200 e-mails of the organization; ?kind=, ?lease=, ?failed=1."""

    serializer_class = SentEmailSerializer

    def get_queryset(self):
        qs = SentEmail.objects.filter(organization=self.organization).select_related(
            "lease__property", "lease__tenant"
        )
        params = self.request.query_params
        if params.get("kind"):
            qs = qs.filter(kind=params["kind"])
        if params.get("lease"):
            qs = qs.filter(lease_id=params["lease"])
        if params.get("failed"):
            qs = qs.filter(status=SentEmail.Status.FAILED)
        return qs[:200]


class ReminderSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    lease = serializers.SerializerMethodField()
    tenant_email = serializers.CharField(source="lease.tenant.email", read_only=True)

    class Meta:
        model = Reminder
        fields = [
            "id",
            "status",
            "status_label",
            "overdue",
            "oldest_due",
            "proposed_on",
            "sent_at",
            "decided_at",
            "note",
            "lease",
            "tenant_email",
        ]

    def get_lease(self, obj):
        return _lease_ref(obj.lease)


OPEN = (Reminder.Status.PROPOSED, Reminder.Status.SENDING, Reminder.Status.FAILED)


class ReminderViewSet(OrganizationScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """?open=1: what waits (held back, failed, unclear); ?lease=: all of one lease;
    else the latest 100 decided ones."""

    serializer_class = ReminderSerializer

    def get_queryset(self):
        qs = Reminder.objects.filter(organization=self.organization).select_related(
            "lease__property", "lease__tenant"
        )
        if self.action != "list":
            return qs
        params = self.request.query_params
        if params.get("open"):
            return qs.filter(status__in=OPEN)
        if params.get("lease"):  # The history of one lease, open ones included.
            return qs.filter(lease_id=params["lease"])[:100]
        return qs.exclude(status__in=OPEN)[:100]

    def _done(self, reminder):
        return Response(self.get_serializer(self.get_queryset().get(pk=reminder.pk)).data)

    @action(detail=True, methods=["post"])
    def send(self, request, *args, **kwargs):
        try:
            reminder = services.send_reminder(self.get_object(), request.user)
        except services.ReminderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return self._done(reminder)

    @action(detail=True, methods=["post"])
    def dismiss(self, request, *args, **kwargs):
        try:
            reminder = services.dismiss_reminder(self.get_object(), request.user)
        except services.ReminderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return self._done(reminder)

    @action(detail=True, methods=["post"], url_path="mark-sent")
    def mark_sent(self, request, *args, **kwargs):
        """An unclear outcome the manager checked: the tenant did get it."""
        try:
            reminder = services.mark_sent(self.get_object(), request.user)
        except services.ReminderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return self._done(reminder)

    @action(detail=False, methods=["post"])
    def run(self, request, *args, **kwargs):
        """Runs the reminder job now (e.g. right after switching it on): sends what is due."""
        from django.utils import timezone

        if not self.organization.reminders_enabled:
            return Response({"detail": "Upomínky jsou vypnuté."}, status=status.HTTP_409_CONFLICT)
        return Response(services.run_reminders(self.organization, timezone.localdate()))
