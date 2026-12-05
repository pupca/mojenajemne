from django.contrib import admin

from .models import Amendment, AmendmentChange, ChargeRule, Lease, Property, Tenant, Unit


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ["name", "address", "organization"]
    list_filter = ["organization"]
    search_fields = ["name", "address"]


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "phone", "organization"]
    list_filter = ["organization"]
    search_fields = ["name", "email", "phone"]


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ["label", "property", "kind", "status", "organization"]
    list_filter = ["organization", "kind", "status"]
    search_fields = ["label", "property__name"]


class ChargeRuleInline(admin.TabularInline):
    model = ChargeRule
    extra = 0
    fields = ["item_key", "kind", "label", "unit", "amount", "valid_from", "valid_to", "amendment"]
    readonly_fields = ["amendment"]


@admin.register(Lease)
class LeaseAdmin(admin.ModelAdmin):
    list_display = ["__str__", "start_date", "end_date", "status", "organization"]
    list_filter = ["organization", "status"]
    search_fields = ["tenants__name", "unit__label", "variable_symbol"]
    filter_horizontal = ["tenants"]
    inlines = [ChargeRuleInline]


class AmendmentChangeInline(admin.TabularInline):
    model = AmendmentChange
    extra = 0


@admin.register(Amendment)
class AmendmentAdmin(admin.ModelAdmin):
    list_display = ["label", "lease", "effective_from", "status"]
    list_filter = ["organization", "status"]
    readonly_fields = ["status", "confirmed_at"]
    inlines = [AmendmentChangeInline]
