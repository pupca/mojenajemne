from django.urls import path

from . import api

urlpatterns = [
    path("leases/", api.leases),
    path("leases/<int:lease_id>/", api.lease_detail),
    path("leases/<int:lease_id>/documents/", api.documents),
    path("leases/<int:lease_id>/documents/<int:document_id>/file/", api.document_file),
    path("leases/<int:lease_id>/documents/<int:document_id>/sign/", api.sign),
    path("leases/<int:lease_id>/documents/<int:document_id>/decline/", api.decline),
]
