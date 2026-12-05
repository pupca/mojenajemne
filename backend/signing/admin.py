from django.contrib import admin

from .models import SignatureRequest, Signer


class SignerInline(admin.TabularInline):
    model = Signer
    extra = 0
    can_delete = False
    fields = ["role", "name", "email", "status", "signed_at", "verified_by", "ip_address"]
    readonly_fields = fields


@admin.register(SignatureRequest)
class SignatureRequestAdmin(admin.ModelAdmin):
    """Audit view only: signatures change through the app, never by hand."""

    list_display = ["document", "status", "created_at", "completed_at", "organization"]
    list_filter = ["organization", "status"]
    readonly_fields = [
        "organization",
        "document",
        "status",
        "document_sha256",
        "created_by",
        "completed_at",
        "cancelled_at",
    ]
    inlines = [SignerInline]

    def has_add_permission(self, request):
        return False
