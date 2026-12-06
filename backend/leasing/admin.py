from django.contrib import admin

from .models import (
    Amendment,
    AmendmentChange,
    ChargeRule,
    Lease,
    LeaseCoTenant,
    LeaseDocument,
    Property,
    Tenant,
)


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ["name", "address", "kind", "status", "organization"]
    list_filter = ["organization", "kind", "status"]
    search_fields = ["name", "address"]


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "phone", "organization"]
    list_filter = ["organization"]
    search_fields = ["name", "email", "phone"]


class ChargeRuleInline(admin.TabularInline):
    model = ChargeRule
    extra = 0
    fields = [
        "item_key",
        "kind",
        "label",
        "property",
        "amount",
        "valid_from",
        "valid_to",
        "amendment",
    ]
    readonly_fields = ["amendment"]


class LeaseCoTenantInline(admin.TabularInline):
    model = LeaseCoTenant
    extra = 0


@admin.register(Lease)
class LeaseAdmin(admin.ModelAdmin):
    list_display = ["__str__", "start_date", "end_date", "status", "organization"]
    list_filter = ["organization", "status"]
    search_fields = ["tenant__name", "property__name", "variable_symbol"]
    inlines = [ChargeRuleInline, LeaseCoTenantInline]


class AmendmentChangeInline(admin.TabularInline):
    model = AmendmentChange
    extra = 0


@admin.register(Amendment)
class AmendmentAdmin(admin.ModelAdmin):
    list_display = ["label", "lease", "effective_from", "status"]
    list_filter = ["organization", "status"]
    readonly_fields = ["status", "confirmed_at"]
    inlines = [AmendmentChangeInline]


@admin.register(LeaseDocument)
class LeaseDocumentAdmin(admin.ModelAdmin):
    list_display = ["title", "kind", "lease", "published", "created_at", "organization"]
    list_filter = ["organization", "kind", "published"]
    search_fields = ["title", "original_name"]
    readonly_fields = ["file", "original_name", "extension", "content_type", "size", "uploaded_by"]
