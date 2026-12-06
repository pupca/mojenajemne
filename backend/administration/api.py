"""/api/admin/...: the platform administration for superadmins (#96).

Everyone else gets 404, as if the section did not exist.
"""

import datetime as dt
import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from leasing.models import Lease, Tenant
from notifications.api import ORG_FIELDS, OrganizationSettingsSerializer
from notifications.models import Kind, SentEmail
from organizations import members
from organizations.members_api import InviteSerializer, MemberSerializer, RoleSerializer
from organizations.models import Membership, Organization

from . import impersonation
from .models import AuditEntry, record


class IsSuperadmin(permissions.BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active and user.is_superuser):
            raise NotFound()
        return True


class AdminViewSet(viewsets.ViewSet):
    permission_classes = [IsSuperadmin]


def _sized(orgs):
    return orgs.annotate(
        n_properties=Count("properties", distinct=True),
        n_leases=Count("leases", filter=~Q(leases__status=Lease.Status.DRAFT), distinct=True),
        n_tenants=Count("tenants", distinct=True),
        last_login=Max("memberships__user__last_login"),
    ).prefetch_related("memberships__user")


def _summary(o: Organization) -> dict:
    return {
        "id": o.pk,
        "name": o.name,
        "created_at": o.created_at,
        "owners": sorted(
            m.user.email or m.user.username
            for m in o.memberships.all()
            if m.role == Membership.Role.OWNER
        ),
        "members": len(o.memberships.all()),
        "properties": o.n_properties,
        "leases": o.n_leases,
        "tenants": o.n_tenants,
        "last_login": o.last_login,
        "suspended_at": o.suspended_at,
        "suspended_reason": o.suspended_reason,
    }


def _shown(value) -> str:
    if isinstance(value, bool):
        return "ano" if value else "ne"
    return str(value)


class CreateOrganizationSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    owner_email = serializers.CharField(max_length=254)
    owner_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")


class UpdateOrganizationSerializer(OrganizationSettingsSerializer):
    name = serializers.CharField(max_length=200, required=False)


class OrganizationViewSet(AdminViewSet):
    """All organizations; the detail with its settings; founding one with its first owner (#90)."""

    def list(self, request):
        return Response([_summary(o) for o in _sized(Organization.objects.order_by("name"))])

    def _detail(self, pk):
        org = _sized(Organization.objects.filter(pk=pk)).first()
        if org is None:
            raise NotFound()
        return {
            **_summary(org),
            "inbound_address": org.inbound_address,
            "settings": {f: getattr(org, f) for f in ORG_FIELDS},
        }

    def retrieve(self, request, pk=None):
        return Response(self._detail(pk))

    def create(self, request):
        data = CreateOrganizationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        name = data.validated_data["name"].strip()
        if not name:
            return Response({"name": ["Zadejte název."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                org = Organization.objects.create(name=name)
                owner = members.invite(
                    org,
                    request.user,
                    data.validated_data["owner_email"],
                    data.validated_data["owner_name"],
                    Membership.Role.OWNER,
                    send=False,
                )
                record(
                    AuditEntry.Action.CREATE_ORGANIZATION,
                    actor=request.user,
                    target_user=owner.user,
                    organization=org,
                    detail=f"{org.name}, vlastník {owner.user.email}",
                    request=request,
                )
        except members.MemberError as exc:
            field = "owner_email" if exc.field == "email" else exc.field
            return Response({field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        members.send_invitation(owner, request.user)  # After the commit.
        return Response(self._detail(org.pk), status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        org = get_object_or_404(Organization, pk=pk)
        data = UpdateOrganizationSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changes = dict(data.validated_data)
        if "name" in changes:
            changes["name"] = changes["name"].strip()
            if not changes["name"]:
                return Response({"name": ["Zadejte název."]}, status=status.HTTP_400_BAD_REQUEST)
        changed = {k: v for k, v in changes.items() if getattr(org, k) != v}
        if changed:
            detail = ", ".join(
                f"{Organization._meta.get_field(k).verbose_name}: "
                f"{_shown(getattr(org, k))} → {_shown(v)}"
                for k, v in changed.items()
            )
            with transaction.atomic():
                for key, value in changed.items():
                    setattr(org, key, value)
                org.save(update_fields=list(changed))
                record(
                    AuditEntry.Action.UPDATE_ORGANIZATION,
                    actor=request.user,
                    organization=org,
                    detail=detail,
                    request=request,
                )
        return Response(self._detail(org.pk))

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        """Pozastavit (#91): nobody reaches the organization, its jobs skip it, data stays."""
        reason = str(request.data.get("reason", "")).strip()[:300]
        if not reason:
            return Response({"reason": ["Uveďte důvod."]}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            org = get_object_or_404(Organization.objects.select_for_update(), pk=pk)
            if org.suspended_at is None:
                org.suspended_at = timezone.now()
                org.suspended_reason = reason
                org.save(update_fields=["suspended_at", "suspended_reason"])
                record(
                    AuditEntry.Action.SUSPEND_ORGANIZATION,
                    actor=request.user,
                    organization=org,
                    detail=reason,
                    request=request,
                )
        return Response(self._detail(pk))

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        with transaction.atomic():
            org = get_object_or_404(Organization.objects.select_for_update(), pk=pk)
            if org.suspended_at is not None:
                detail = f"Pozastavena od {timezone.localtime(org.suspended_at):%d. %m. %Y}: "
                org.suspended_at = None
                detail += org.suspended_reason
                org.suspended_reason = ""
                org.save(update_fields=["suspended_at", "suspended_reason"])
                record(
                    AuditEntry.Action.RESUME_ORGANIZATION,
                    actor=request.user,
                    organization=org,
                    detail=detail,
                    request=request,
                )
        return Response(self._detail(pk))


class OrganizationMemberViewSet(
    mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet
):
    """/api/admin/organizations/<id>/members/: the owner's member actions, for a superadmin."""

    permission_classes = [IsSuperadmin]
    serializer_class = MemberSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # Permission first: 404 for non-superadmins.
        self.organization = get_object_or_404(Organization, pk=kwargs["org_id"])

    def get_queryset(self):
        return (
            Membership.objects.filter(organization=self.organization)
            .select_related("user", "organization")
            .order_by("user__first_name", "user__last_name", "user__email")
        )

    def _audit(self, action_, membership, detail=""):
        record(
            action_,
            actor=self.request.user,
            target_user=membership.user,
            organization=self.organization,
            detail=detail,
            request=self.request,
        )

    def _error(self, exc: members.MemberError) -> Response:
        return Response({exc.field: [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)

    def create(self, request, *args, **kwargs):
        data = InviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                membership = members.invite(
                    self.organization, request.user, **data.validated_data, send=False
                )
                self._audit(
                    AuditEntry.Action.INVITE_MEMBER, membership, membership.get_role_display()
                )
        except members.MemberError as exc:
            return self._error(exc)
        members.send_invitation(membership, request.user)
        return Response(self.get_serializer(membership).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        data = RoleSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        membership = self.get_object()
        before = membership.get_role_display()
        try:
            with transaction.atomic():
                membership = members.change_role(
                    membership, request.user, data.validated_data["role"]
                )
                self._audit(
                    AuditEntry.Action.CHANGE_ROLE,
                    membership,
                    f"{before} → {membership.get_role_display()}",
                )
        except members.MemberError as exc:
            return self._error(exc)
        return Response(self.get_serializer(membership).data)

    def destroy(self, request, *args, **kwargs):
        membership = self.get_object()
        try:
            with transaction.atomic():
                self._audit(
                    AuditEntry.Action.REMOVE_MEMBER, membership, membership.get_role_display()
                )
                members.remove(membership, request.user)
        except members.MemberError as exc:
            return self._error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def resend(self, request, *args, **kwargs):
        membership = self.get_object()
        members.send_invitation(membership, request.user)
        self._audit(AuditEntry.Action.RESEND_INVITE, membership)
        return Response(self.get_serializer(membership).data)


class UserViewSet(AdminViewSet):
    """Search over everyone with an account: managers and tenants with portal access."""

    LIMIT = 50

    def list(self, request):
        User = get_user_model()
        query = request.query_params.get("q", "").strip()
        users = User.objects.all()
        for word in query.split():
            users = users.filter(
                Q(email__icontains=word)
                | Q(username__icontains=word)
                | Q(first_name__icontains=word)
                | Q(last_name__icontains=word)
                | Q(tenant_profiles__name__icontains=word)
            )
        users = list(
            users.distinct()
            .annotate(google=Count("socialaccount", filter=Q(socialaccount__provider="google")))
            .order_by("username")[: self.LIMIT + 1]
        )
        more = len(users) > self.LIMIT
        return Response({"more": more, "results": self._rows(users[: self.LIMIT], request)})

    def _rows(self, users, request):
        ids = [u.pk for u in users]
        memberships = {}
        for m in Membership.objects.filter(user_id__in=ids).select_related("organization"):
            memberships.setdefault(m.user_id, []).append(
                {"id": m.organization_id, "name": m.organization.name, "role": m.role}
            )
        rentals = {}
        for lease in (
            Lease.objects.filter(tenant__user_id__in=ids)
            .exclude(status=Lease.Status.DRAFT)
            .select_related("tenant", "property", "organization")
        ):
            rentals.setdefault(lease.tenant.user_id, []).append(
                {
                    "id": lease.pk,
                    "property": lease.property.name,
                    "organization": lease.organization.name,
                }
            )
        names = dict(
            Tenant.objects.filter(user_id__in=ids).values_list("user_id", "name").distinct()
        )
        return [
            {
                "id": u.pk,
                "email": u.email or u.username,
                "name": u.get_full_name() or names.get(u.pk, ""),
                "is_superuser": u.is_superuser,
                "is_active": u.is_active,
                "is_me": u.pk == request.user.pk,
                "last_login": u.last_login,
                "date_joined": u.date_joined,
                "password": u.has_usable_password(),
                "google": bool(u.google),
                "organizations": memberships.get(u.pk, []),
                "leases": rentals.get(u.pk, []),
            }
            for u in users
        ]

    def _target(self, pk):
        target = get_user_model().objects.filter(pk=pk).first()
        if target is None:
            raise NotFound()
        return target

    def _refuse(self, message):
        return Response({"detail": message}, status=status.HTTP_409_CONFLICT)

    def _done(self, request, target, action_, detail=""):
        record(action_, actor=request.user, target_user=target, detail=detail, request=request)
        return Response(self._row(target, request))

    @action(detail=True, methods=["post"], url_path="password-link")
    def password_link(self, request, pk=None):
        """Odkaz na heslo (#92): the user sets the password; the superadmin never sees it."""
        from portal.invites import send_password_link

        target = self._target(pk)
        if not target.is_active:
            return self._refuse("Účet je deaktivovaný, nejdřív ho aktivujte.")
        if not target.email:
            return self._refuse("Účet nemá e-mail.")
        send_password_link(target, by_operator=True)
        return self._done(request, target, AuditEntry.Action.SEND_PASSWORD_LINK, target.email)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        """No sign-in (password or Google); open sessions stop working at once."""
        target = self._target(pk)
        if target.pk == request.user.pk:
            return self._refuse("Sám sebe deaktivovat nejde.")
        if target.is_superuser:
            return self._refuse("Superadmina nejde deaktivovat, nejdřív mu odeberte roli.")
        if target.is_active:
            with transaction.atomic():
                type(target).objects.filter(pk=target.pk).update(is_active=False)
                target.is_active = False
                record(
                    AuditEntry.Action.DEACTIVATE_USER,
                    actor=request.user,
                    target_user=target,
                    request=request,
                )
        return Response(self._row(target, request))

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        target = self._target(pk)
        if not target.is_active:
            with transaction.atomic():
                type(target).objects.filter(pk=target.pk).update(is_active=True)
                target.is_active = True
                record(
                    AuditEntry.Action.ACTIVATE_USER,
                    actor=request.user,
                    target_user=target,
                    request=request,
                )
        return Response(self._row(target, request))

    @action(detail=True, methods=["post"], url_path="superadmin")
    def superadmin(self, request, pk=None):
        """{"grant": true|false}: Administrace for another person; never for oneself."""
        target = self._target(pk)
        grant = request.data.get("grant")
        if not isinstance(grant, bool):
            return Response(
                {"grant": ["Zadejte true nebo false."]}, status=status.HTTP_400_BAD_REQUEST
            )
        if target.pk == request.user.pk:
            return self._refuse("Svoji roli superadmina měnit nejde.")
        if grant and not target.is_active:
            return self._refuse("Účet je deaktivovaný, nejdřív ho aktivujte.")
        if target.is_superuser != grant:
            with transaction.atomic():
                type(target).objects.filter(pk=target.pk).update(is_superuser=grant)
                target.is_superuser = grant
                record(
                    AuditEntry.Action.GRANT_SUPERADMIN
                    if grant
                    else AuditEntry.Action.REVOKE_SUPERADMIN,
                    actor=request.user,
                    target_user=target,
                    detail="Z administrace.",
                    request=request,
                )
        return Response(self._row(target, request))

    def _row(self, user, request):
        """One user as in the list (after an action the row is replaced)."""
        user = (
            get_user_model()
            .objects.annotate(
                google=Count("socialaccount", filter=Q(socialaccount__provider="google"))
            )
            .get(pk=user.pk)
        )
        return self._rows([user], request)[0]

    @action(detail=True, methods=["post"])
    def impersonate(self, request, pk=None):
        """Přihlásit se jako: the superadmin's session ends, the user's starts (#88)."""
        from organizations.api import _me

        target = get_user_model().objects.filter(pk=pk).first()
        if target is None:
            raise NotFound()
        try:
            impersonation.start(request, target)
        except impersonation.ImpersonationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(_me(target, request))


class AuditSerializer(serializers.ModelSerializer):
    action_label = serializers.CharField(source="get_action_display", read_only=True)
    organization_name = serializers.CharField(source="organization.name", default="")

    class Meta:
        model = AuditEntry
        fields = [
            "id",
            "created_at",
            "action",
            "action_label",
            "actor_email",
            "target_email",
            "organization_name",
            "detail",
            "ip",
        ]


class AuditViewSet(AdminViewSet):
    def list(self, request):
        entries = AuditEntry.objects.select_related("organization")[:200]
        return Response(AuditSerializer(entries, many=True).data)


class EmailSerializer(serializers.ModelSerializer):
    """One sent e-mail across the platform (#93); the organization may be none."""

    kind_label = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    organization = serializers.SerializerMethodField()

    class Meta:
        model = SentEmail
        fields = [
            "id",
            "created_at",
            "organization",
            "kind",
            "kind_label",
            "recipients",
            "subject",
            "status",
            "status_label",
            "error",
        ]

    def get_kind_label(self, obj) -> str:
        return Kind(obj.kind).label if obj.kind in Kind.values else ""

    def get_organization(self, obj):
        org = obj.organization
        return {"id": org.pk, "name": org.name} if org else None


class EmailViewSet(AdminViewSet):
    """E-maily (#93): the newest 200 across the platform; ?failed=1, ?organization=<id>|none,
    ?kind=, ?q= (recipients or subject). `failed_week` counts failures of the last 7 days."""

    LIMIT = 200

    def list(self, request):
        params = request.query_params
        emails = SentEmail.objects.select_related("organization")
        if params.get("failed"):
            emails = emails.filter(status=SentEmail.Status.FAILED)
        organization = params.get("organization", "")
        if organization == "none":
            emails = emails.filter(organization__isnull=True)
        elif organization:
            try:
                emails = emails.filter(organization_id=uuid.UUID(organization))
            except ValueError:
                emails = emails.none()
        if params.get("kind"):
            emails = emails.filter(kind=params["kind"])
        for word in params.get("q", "").split():
            emails = emails.filter(Q(recipients__icontains=word) | Q(subject__icontains=word))
        week = timezone.now() - dt.timedelta(days=7)
        return Response(
            {
                "failed_week": SentEmail.objects.filter(
                    status=SentEmail.Status.FAILED, created_at__gte=week
                ).count(),
                "kinds": [{"value": k.value, "label": k.label} for k in Kind],
                "results": EmailSerializer(emails[: self.LIMIT], many=True).data,
            }
        )


class BankViewSet(AdminViewSet):
    """Avíza (#94): per organization whether notices arrive and get processed, and the notices
    the app refused. ?resolved=1 lists the resolved ones instead."""

    STALE_DAYS = 14

    def list(self, request):
        from banking.models import BankTransaction, RejectedNotice
        from banking.services import OPEN

        now = timezone.now()
        month = now - dt.timedelta(days=30)
        orgs = Organization.objects.annotate(
            last_notice=Max("banktransaction__received_at"),
            review=Count(
                "banktransaction",
                filter=Q(banktransaction__status__in=OPEN),
                distinct=True,
            ),
            unverified=Count(
                "banktransaction",
                filter=Q(
                    banktransaction__verified=False,
                    banktransaction__received_at__gte=month,
                    banktransaction__source=BankTransaction.Source.EMAIL,
                ),
                distinct=True,
            ),
        ).order_by("name")
        rejected = dict(
            RejectedNotice.objects.filter(created_at__gte=month, organization__isnull=False)
            .values_list("organization")
            .annotate(n=Count("pk"))
        )
        stale = now - dt.timedelta(days=self.STALE_DAYS)
        notices = RejectedNotice.objects.select_related("organization", "transaction").filter(
            resolved_at__isnull=not request.query_params.get("resolved")
        )
        return Response(
            {
                "organizations": [
                    {
                        "id": o.pk,
                        "name": o.name,
                        "suspended": o.suspended_at is not None,
                        "last_notice": o.last_notice,
                        "stale": bool(o.last_notice and o.last_notice < stale),
                        "review": o.review,
                        "unverified": o.unverified,
                        "rejected": rejected.get(o.pk, 0),
                    }
                    for o in orgs
                ],
                "unassigned": RejectedNotice.objects.filter(
                    created_at__gte=month, organization__isnull=True
                ).count(),
                "rejected": [self._notice(n) for n in notices[:200]],
            }
        )

    def _notice(self, n) -> dict:
        tx = n.transaction
        return {
            "id": n.pk,
            "created_at": n.created_at,
            "last_seen_at": n.last_seen_at,
            "source": n.source,
            "source_label": n.get_source_display(),
            "reason": n.reason,
            "subject": n.subject,
            "sender": n.sender,
            "organization": {"id": n.organization_id, "name": n.organization.name}
            if n.organization
            else None,
            "resolved_at": n.resolved_at,
            "transaction": {"amount": tx.amount, "status_label": tx.get_status_display()}
            if tx
            else None,
        }

    def _get(self, pk):
        from banking.models import RejectedNotice

        try:
            return RejectedNotice.objects.select_related("organization").get(pk=pk)
        except (RejectedNotice.DoesNotExist, ValueError, ValidationError) as exc:
            raise NotFound() from exc

    @action(detail=True, methods=["get"])
    def source(self, request, pk=None):
        """The original message as text; personal and bank data, so every view is audited."""
        notice = self._get(pk)
        record(
            AuditEntry.Action.VIEW_NOTICE,
            actor=request.user,
            organization=notice.organization,
            detail=f"{notice.subject or 'bez předmětu'} ({notice.reason})",
            request=request,
        )
        return Response({"raw": notice.raw})

    @action(detail=True, methods=["post"])
    def reprocess(self, request, pk=None):
        from banking.services import reprocess

        notice, tx = reprocess(self._get(pk), request.user, request)
        notice.refresh_from_db()
        return Response({"processed": tx is not None, "notice": self._notice(notice)})


TASK_LABELS = {
    "ledger.tasks.generate_current_month": "Vystavení předpisů",
    "notifications.tasks.send_reminders": "Upomínky dlužníkům",
    "banking.tasks.fetch_notices": "Stahování bankovních avíz",
}


def _interval(schedule) -> int:
    """Seconds between runs: a number, or a crontab once an hour or once a day."""
    if isinstance(schedule, int | float):
        return int(schedule)
    if isinstance(schedule, dt.timedelta):
        return int(schedule.total_seconds())
    minutes, hours = getattr(schedule, "minute", set()), getattr(schedule, "hour", set())
    if len(minutes) == 1:
        return 86400 if len(hours) == 1 else 3600
    return 60


class SystemViewSet(AdminViewSet):
    """Systém (#95): the deployed version and the state of every scheduled task."""

    def list(self, request):
        from django.conf import settings

        from .models import TaskStatus

        now = timezone.now()
        statuses = {s.task: s for s in TaskStatus.objects.all()}
        tasks = []
        for key, entry in settings.CELERY_BEAT_SCHEDULE.items():
            task = entry["task"]
            interval = _interval(entry["schedule"])
            s = statuses.get(task)
            if s is not None and not s.last_ok:
                state = "failing"
            elif s is None or s.last_success_at is None:
                state = "never"
            elif now - s.last_success_at > dt.timedelta(seconds=3 * interval):
                state = "stale"
            else:
                state = "ok"
            tasks.append(
                {
                    "key": key,
                    "task": task,
                    "label": TASK_LABELS.get(task, task),
                    "interval": interval,
                    "state": state,
                    "last_started_at": s and s.last_started_at,
                    "last_finished_at": s and s.last_finished_at,
                    "last_success_at": s and s.last_success_at,
                    "last_result": s.last_result if s else "",
                    "last_error_at": s and s.last_error_at,
                    "last_error": s.last_error if s else "",
                    "failures": s.failures if s else 0,
                }
            )
        version = settings.APP_VERSION
        return Response(
            {
                "version": version,
                "commit_url": f"{settings.APP_REPOSITORY_URL}/commit/{version}" if version else "",
                "tasks": tasks,
            }
        )
