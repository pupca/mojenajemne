from django.contrib import admin

from .models import Charge, Deposit, Payment


@admin.register(Charge)
class ChargeAdmin(admin.ModelAdmin):
    list_display = ["label", "lease", "period", "due_date", "amount", "kind"]
    list_filter = ["organization", "kind", "period"]
    search_fields = ["label", "lease__tenants__name"]
    readonly_fields = ["rule", "created_at", "created_by"]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["received_on", "amount", "lease", "variable_symbol", "cancelled_at"]
    list_filter = ["organization", "source"]
    search_fields = ["variable_symbol", "counter_account", "note"]
    readonly_fields = ["recorded_at", "recorded_by", "cancelled_at", "cancelled_by"]


@admin.register(Deposit)
class DepositAdmin(admin.ModelAdmin):
    list_display = ["lease", "amount", "received_on", "returned_on"]
    list_filter = ["organization"]
