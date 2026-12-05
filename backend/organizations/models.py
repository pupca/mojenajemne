from django.conf import settings
from django.db import models


class Organization(models.Model):
    name = models.CharField("název", max_length=200)
    default_due_day = models.PositiveSmallIntegerField("výchozí den splatnosti", default=15)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "organizace"
        verbose_name_plural = "organizace"

    def __str__(self) -> str:
        return self.name


class Membership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Vlastník organizace"
        MANAGER = "manager", "Správce"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField("role", max_length=20, choices=Role.choices, default=Role.MANAGER)
    created_at = models.DateTimeField(auto_now_add=True)
    invited_at = models.DateTimeField("pozvánka odeslána", null=True, blank=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="pozval",
    )

    class Meta:
        verbose_name = "členství"
        verbose_name_plural = "členství"
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="unique_membership"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.get_role_display()})"
