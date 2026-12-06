from django.urls import path

from . import api

urlpatterns = [
    path("settings/", api.account_settings),
    path("leases/", api.leases),
    path("leases/<uuid:lease_id>/", api.lease_detail),
    path("leases/<uuid:lease_id>/history/", api.history),
    path("leases/<uuid:lease_id>/payments/", api.payments),
    path("leases/<uuid:lease_id>/notifications/", api.notification_settings),
    path("leases/<uuid:lease_id>/documents/", api.documents),
    path("leases/<uuid:lease_id>/documents/<uuid:document_id>/file/", api.document_file),
    path("leases/<uuid:lease_id>/documents/<uuid:document_id>/sign/", api.sign),
    path("leases/<uuid:lease_id>/documents/<uuid:document_id>/decline/", api.decline),
]
