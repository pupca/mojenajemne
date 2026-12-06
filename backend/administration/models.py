"""Platform administration (#96): the audit of what superadmins do."""

from django.conf import settings
from django.db import models

from config.ids import uuid_pk
from organizations.models import Organization


class AuditEntry(models.Model):
    """One superadmin action. Never edited; kept when the actor or target is deleted."""

    class Action(models.TextChoices):
        GRANT_SUPERADMIN = "grant_superadmin", "Udělení superadmina"
        REVOKE_SUPERADMIN = "revoke_superadmin", "Odebrání superadmina"
        IMPERSONATE = "impersonate", "Přihlášení jako uživatel"
        CREATE_ORGANIZATION = "create_organization", "Založení organizace"
        UPDATE_ORGANIZATION = "update_organization", "Změna organizace"
        INVITE_MEMBER = "invite_member", "Pozvání do organizace"
        CHANGE_ROLE = "change_role", "Změna role v organizaci"
        REMOVE_MEMBER = "remove_member", "Odebrání z organizace"
        RESEND_INVITE = "resend_invite", "Nová pozvánka do organizace"
        SUSPEND_ORGANIZATION = "suspend_organization", "Pozastavení organizace"
        RESUME_ORGANIZATION = "resume_organization", "Obnovení organizace"
        SEND_PASSWORD_LINK = "send_password_link", "Odkaz na heslo"
        DEACTIVATE_USER = "deactivate_user", "Deaktivace účtu"
        ACTIVATE_USER = "activate_user", "Aktivace účtu"
        VIEW_NOTICE = "view_notice", "Zobrazení zdroje avíza"
        REPROCESS_NOTICE = "reprocess_notice", "Opakované zpracování avíza"
        UPDATE_LEASE = "update_lease", "Úprava smlouvy"
        START_LEASE = "start_lease", "Spuštění nájmu"
        DELETE_LEASE = "delete_lease", "Smazání smlouvy"
        CHANGE_LEASE_ITEM = "change_lease_item", "Úprava položky smlouvy"
        CHANGE_CHARGE = "change_charge", "Úprava předpisu"
        CHANGE_PAYMENT = "change_payment", "Úprava platby"
        CHANGE_PROPERTY = "change_property", "Úprava nemovitosti"
        CHANGE_TENANT = "change_tenant", "Úprava nájemníka"

    id = uuid_pk()
    created_at = models.DateTimeField(auto_now_add=True)
    action = models.CharField("akce", max_length=40, choices=Action.choices)
    # None: done from the command line on the server.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    actor_email = models.CharField("kdo", max_length=254, blank=True)
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    target_email = models.CharField("koho se týká", max_length=254, blank=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    detail = models.CharField("podrobnosti", max_length=500, blank=True)
    ip = models.GenericIPAddressField("IP adresa", null=True, blank=True)

    class Meta:
        verbose_name = "záznam auditu"
        verbose_name_plural = "audit správy platformy"
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["-created_at"])]

    def __str__(self) -> str:
        return f"{self.get_action_display()}: {self.target_email}"


def record(action, *, actor=None, target_user=None, organization=None, detail="", request=None):
    """Writes an audit entry; emails are copied so the entry survives deleted accounts."""
    from signing.api import client_ip

    return AuditEntry.objects.create(
        action=action,
        actor=actor,
        actor_email=getattr(actor, "email", "") or "",
        target_user=target_user,
        target_email=getattr(target_user, "email", "") or "",
        organization=organization,
        detail=detail[:500],
        ip=client_ip(request) if request is not None else None,
    )


class TaskStatus(models.Model):
    """The last run of one scheduled task (#95): one row per task, updated after every run."""

    task = models.CharField("úloha", max_length=100, primary_key=True)
    last_started_at = models.DateTimeField("poslední začátek", null=True, blank=True)
    last_finished_at = models.DateTimeField("poslední konec", null=True, blank=True)
    last_ok = models.BooleanField("poslední běh v pořádku", default=True)
    last_success_at = models.DateTimeField("poslední úspěch", null=True, blank=True)
    last_result = models.CharField("výsledek", max_length=300, blank=True)
    last_error_at = models.DateTimeField("poslední chyba", null=True, blank=True)
    last_error = models.CharField("chyba", max_length=500, blank=True)
    failures = models.PositiveIntegerField("chyb za sebou", default=0)

    class Meta:
        verbose_name = "stav úlohy"
        verbose_name_plural = "stav plánovaných úloh"

    def __str__(self) -> str:
        return self.task
