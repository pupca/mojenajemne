from django.contrib import admin

from .models import BankTransaction


@admin.register(BankTransaction)
class BankTransactionAdmin(admin.ModelAdmin):
    list_display = ["booked_on", "organization", "amount", "variable_symbol", "status", "verified"]
    list_filter = ["status", "bank", "verified"]
    readonly_fields = [f.name for f in BankTransaction._meta.fields]
