from django.urls import include, path
from rest_framework.routers import SimpleRouter

from administration import api as admin_api
from administration import leases as admin_leases
from administration import ledger as admin_ledger
from administration import properties as admin_properties
from administration import tenants as admin_tenants
from banking import api as banking_api
from leasing import api as leasing_api
from ledger import api as ledger_api
from ledger import settlements as ledger_settlements
from notifications import api as notifications_api
from organizations import api as org_api
from organizations import landlord_api, members_api
from organizations.auth_adapters import google_urlpatterns

org = SimpleRouter()
org.register("properties", leasing_api.PropertyViewSet, basename="property")
org.register("tenants", leasing_api.TenantViewSet, basename="tenant")
org.register("leases", leasing_api.LeaseViewSet, basename="lease")
org.register("payments", ledger_api.PaymentViewSet, basename="payment")
org.register("overview", ledger_api.OverviewView, basename="overview")
org.register("members", members_api.MemberViewSet, basename="member")
org.register("landlord", landlord_api.LandlordViewSet, basename="landlord")
org.register("contacts", landlord_api.ContactViewSet, basename="contact")
org.register("bank/transactions", banking_api.BankTransactionViewSet, basename="bank-tx")
org.register("bank/inbound", banking_api.InboundViewSet, basename="bank-inbound")
org.register(
    "notifications/settings", notifications_api.SettingsViewSet, basename="notify-settings"
)
org.register("notifications/emails", notifications_api.SentEmailViewSet, basename="notify-emails")
org.register("notifications/reminders", notifications_api.ReminderViewSet, basename="reminder")

platform = SimpleRouter()
platform.register("organizations", admin_api.OrganizationViewSet, basename="admin-org")
platform.register("users", admin_api.UserViewSet, basename="admin-user")
platform.register("audit", admin_api.AuditViewSet, basename="admin-audit")
platform.register("emails", admin_api.EmailViewSet, basename="admin-email")
platform.register("bank", admin_api.BankViewSet, basename="admin-bank")
platform.register("system", admin_api.SystemViewSet, basename="admin-system")

platform_org = SimpleRouter()
platform_org.register("members", admin_api.OrganizationMemberViewSet, basename="admin-member")
platform_org.register("leases", admin_leases.LeaseViewSet, basename="admin-lease")
platform_org.register("properties", admin_properties.PropertyViewSet, basename="admin-property")
platform_org.register("tenants", admin_tenants.TenantViewSet, basename="admin-tenant")
platform_lease = SimpleRouter()
platform_lease.register("rules", admin_leases.ChargeRuleViewSet, basename="admin-lease-rule")
platform_lease.register("charges", admin_ledger.ChargeViewSet, basename="admin-lease-charge")
platform_lease.register("payments", admin_ledger.PaymentViewSet, basename="admin-lease-payment")

lease = SimpleRouter()
lease.register("rules", leasing_api.ChargeRuleViewSet, basename="lease-rule")
lease.register("amendments", leasing_api.AmendmentViewSet, basename="lease-amendment")
lease.register("charges", ledger_api.ChargeViewSet, basename="lease-charge")
lease.register("settlements", ledger_settlements.SettlementViewSet, basename="lease-settlement")
lease.register("deposits", ledger_api.DepositViewSet, basename="lease-deposit")
lease.register("documents", leasing_api.LeaseDocumentViewSet, basename="lease-document")

prop = SimpleRouter()
prop.register("photos", leasing_api.PropertyPhotoViewSet, basename="property-photo")


urlpatterns = [
    # Only the Google redirect and callback; allauth's own pages (signup, password) stay off.
    path("accounts/", include(google_urlpatterns)),
    path("api/admin/", include(platform.urls)),
    path("api/admin/organizations/<uuid:org_id>/", include(platform_org.urls)),
    path(
        "api/admin/organizations/<uuid:org_id>/leases/<uuid:lease_id>/",
        include(platform_lease.urls),
    ),
    path("api/auth/csrf/", org_api.csrf),
    path("api/auth/login/", org_api.login_view),
    path("api/auth/logout/", org_api.logout_view),
    path("api/auth/me/", org_api.me),
    path("api/auth/password/check/", org_api.password_check),
    path("api/auth/password/set/", org_api.password_set),
    path("api/auth/password/reset/", org_api.password_reset),
    path("api/portal/", include("portal.urls")),
    path("api/orgs/<uuid:org_id>/", include(org.urls)),
    path("api/orgs/<uuid:org_id>/leases/<uuid:lease_id>/", include(lease.urls)),
    path("api/orgs/<uuid:org_id>/properties/<uuid:property_id>/", include(prop.urls)),
]
