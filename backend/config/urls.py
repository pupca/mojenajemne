from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from leasing import api as leasing_api
from ledger import api as ledger_api
from organizations import api as org_api
from organizations.auth_adapters import google_urlpatterns
from signing import api as signing_api

org = SimpleRouter()
org.register("properties", leasing_api.PropertyViewSet, basename="property")
org.register("tenants", leasing_api.TenantViewSet, basename="tenant")
org.register("leases", leasing_api.LeaseViewSet, basename="lease")
org.register("payments", ledger_api.PaymentViewSet, basename="payment")
org.register("income", ledger_api.IncomeView, basename="income")
org.register("overview", ledger_api.OverviewView, basename="overview")

lease = SimpleRouter()
lease.register("rules", leasing_api.ChargeRuleViewSet, basename="lease-rule")
lease.register("amendments", leasing_api.AmendmentViewSet, basename="lease-amendment")
lease.register("charges", ledger_api.ChargeViewSet, basename="lease-charge")
lease.register("deposits", ledger_api.DepositViewSet, basename="lease-deposit")
lease.register("documents", leasing_api.LeaseDocumentViewSet, basename="lease-document")

prop = SimpleRouter()
prop.register("photos", leasing_api.PropertyPhotoViewSet, basename="property-photo")

admin.site.site_header = "Moje nájemné · správa"
admin.site.site_title = "Moje nájemné"

urlpatterns = [
    path("admin/", admin.site.urls),
    # Only the Google redirect and callback; allauth's own pages (signup, password) stay off.
    path("accounts/", include(google_urlpatterns)),
    path("api/auth/csrf/", org_api.csrf),
    # Public signing pages: the personal link token is the credential.
    path("api/sign/<str:token>/", signing_api.detail),
    path("api/sign/<str:token>/file/", signing_api.document_file),
    path("api/sign/<str:token>/code/", signing_api.send_code),
    path("api/sign/<str:token>/sign/", signing_api.sign),
    path("api/sign/<str:token>/decline/", signing_api.decline),
    path("api/auth/login/", org_api.login_view),
    path("api/auth/logout/", org_api.logout_view),
    path("api/auth/me/", org_api.me),
    path("api/orgs/<int:org_id>/", include(org.urls)),
    path("api/orgs/<int:org_id>/leases/<int:lease_id>/", include(lease.urls)),
    path("api/orgs/<int:org_id>/properties/<int:property_id>/", include(prop.urls)),
]
