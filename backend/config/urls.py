from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from leasing import api as leasing_api
from ledger import api as ledger_api
from organizations import api as org_api

org = SimpleRouter()
org.register("properties", leasing_api.PropertyViewSet, basename="property")
org.register("units", leasing_api.UnitViewSet, basename="unit")
org.register("tenants", leasing_api.TenantViewSet, basename="tenant")
org.register("leases", leasing_api.LeaseViewSet, basename="lease")
org.register("payments", ledger_api.PaymentViewSet, basename="payment")
org.register("income", ledger_api.IncomeView, basename="income")

lease = SimpleRouter()
lease.register("rules", leasing_api.ChargeRuleViewSet, basename="lease-rule")
lease.register("amendments", leasing_api.AmendmentViewSet, basename="lease-amendment")
lease.register("charges", ledger_api.ChargeViewSet, basename="lease-charge")
lease.register("deposits", ledger_api.DepositViewSet, basename="lease-deposit")

unit = SimpleRouter()
unit.register("photos", leasing_api.UnitPhotoViewSet, basename="unit-photo")

admin.site.site_header = "Moje nájemné · správa"
admin.site.site_title = "Moje nájemné"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/csrf/", org_api.csrf),
    path("api/auth/login/", org_api.login_view),
    path("api/auth/logout/", org_api.logout_view),
    path("api/auth/me/", org_api.me),
    path("api/orgs/<int:org_id>/", include(org.urls)),
    path("api/orgs/<int:org_id>/leases/<int:lease_id>/", include(lease.urls)),
    path("api/orgs/<int:org_id>/units/<int:unit_id>/", include(unit.urls)),
]
