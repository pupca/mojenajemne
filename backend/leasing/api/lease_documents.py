"""Lease documents and their signatures."""

from django.db import transaction
from django.http import FileResponse
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from administration.impersonation import deny_if_impersonating
from signing import services as signing
from signing.api import client_ip, signature_data, user_agent
from signing.models import SignatureRequest

from .. import documents
from ..models import (
    LeaseDocument,
)
from .common import LeaseChildViewSet


class LeaseDocumentSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    signature = serializers.SerializerMethodField()
    signature_history = serializers.SerializerMethodField()
    locked = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()
    amendment_label = serializers.CharField(source="amendment.label", read_only=True, default="")
    url = serializers.SerializerMethodField()

    class Meta:
        model = LeaseDocument
        fields = [
            "id",
            "kind",
            "kind_label",
            "title",
            "amendment",
            "amendment_label",
            "original_name",
            "content_type",
            "size",
            "published",
            "created_at",
            "url",
            "signature",
            "signature_history",
            "locked",
            "uploaded_by_name",
        ]
        read_only_fields = ["original_name", "content_type", "size", "created_at"]

    def get_url(self, obj) -> str:
        return f"/api/orgs/{obj.organization_id}/leases/{obj.lease_id}/documents/{obj.pk}/file/"

    def get_signature(self, obj):
        return signature_data(signing.active_request(obj))

    def get_signature_history(self, obj):
        """Earlier rounds (cancelled or declined), newest first, without the active one."""
        active = signing.active_request(obj)
        earlier = obj.signature_requests.exclude(pk=active.pk if active else None)
        return [
            {
                "id": r.id,
                "method": r.method,
                "status": r.status,
                "status_label": r.get_status_display(),
                "created_at": r.created_at,
                "cancelled_at": r.cancelled_at,
                "decline_reason": next(
                    (s.decline_reason for s in r.signers.all() if s.decline_reason), ""
                ),
            }
            for r in earlier.prefetch_related("signers")
        ]

    def get_locked(self, obj) -> bool:
        return signing.is_locked(obj)

    def get_uploaded_by_name(self, obj) -> str:
        user = obj.uploaded_by
        return (user.get_full_name() or user.email) if user else ""

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Vyplňte název.")
        return value

    def validate_published(self, value):
        document = self.instance
        if (
            not value
            and document is not None
            and document.signature_requests.filter(status=SignatureRequest.Status.PENDING).exists()
        ):
            raise serializers.ValidationError(
                "Dokument čeká na podpis nájemníka, skrýt ho půjde po podpisu nebo zrušení žádosti."
            )
        return value

    def validate_amendment(self, value):
        lease = self.context["lease"]
        if value is not None and value.lease_id != lease.pk:
            raise serializers.ValidationError("Dodatek patří k jiné smlouvě.")
        return value


class LeaseDocumentViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
):
    """Documents under /leases/<lease_id>/documents/. Upload one file per request in "file"."""

    serializer_class = LeaseDocumentSerializer
    parser_classes = [MultiPartParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return LeaseDocument.objects.filter(lease=self.lease).select_related(
            "amendment", "uploaded_by"
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "lease": self.lease}

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"file": "Vyberte soubor."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            extension, content_type = documents.check_upload(upload)
        except documents.DocumentError as exc:
            return Response({"file": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        data = {
            "kind": request.data.get("kind") or LeaseDocument.Kind.OTHER,
            "title": request.data.get("title") or documents.title_from_name(upload.name),
            "amendment": request.data.get("amendment") or None,
            # Visible to the tenant unless the manager unticks it (#72).
            "published": str(request.data.get("published", "1")).lower() not in {"0", "false"},
        }
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        document = LeaseDocument(
            organization=self.organization,
            lease=self.lease,
            original_name=upload.name[:255],
            extension=extension,
            content_type=content_type,
            size=upload.size,
            uploaded_by=request.user,
            **serializer.validated_data,
        )
        signed = str(request.data.get("signed", "")).lower() in {"1", "true"}
        # Upload and ask for the signature at once; if the request fails, nothing is saved.
        ask = not signed and str(request.data.get("request_signature", "")).lower() in {"1", "true"}
        sign_now = str(request.data.get("sign_now", "")).lower() in {"1", "true"}
        if sign_now:
            deny_if_impersonating(request, "podepsat dokument")
        signed_on = None
        if signed and request.data.get("signed_on"):
            signed_on = serializers.DateField().run_validation(request.data["signed_on"])
        document.file.save(upload.name, upload, save=False)
        try:
            with transaction.atomic():
                document.save()
                if signed:
                    # Uploading a document that was signed before (on paper or elsewhere).
                    signing.mark_signed(document, request.user, signed_on)
                if ask:
                    signing.request_signature(
                        document,
                        request.user,
                        sign_now,
                        client_ip(request),
                        user_agent(request),
                        # Multipart: the chosen co-tenants, absent = all of them (#80).
                        request.data.getlist("co_tenants")
                        if "co_tenants" in request.data
                        else None,
                    )
        except signing.SigningError as exc:
            document.file.storage.delete(document.file.name)
            return Response({"signature": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            document.file.storage.delete(document.file.name)  # No orphaned file.
            raise
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        document = self.get_object()
        if signing.is_locked(document):
            return Response(
                {"detail": "Dokument čeká na podpis nebo je podepsaný, smazat ho nelze."},
                status=status.HTTP_409_CONFLICT,
            )
        storage, name = document.file.storage, document.file.name
        with transaction.atomic():
            # Cancelled or declined requests go with the document; their audit has no use alone.
            SignatureRequest.objects.filter(document=document).delete()
            document.delete()
        transaction.on_commit(lambda: storage.delete(name))
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _signature_action(self, run):
        try:
            run()
        except signing.SigningError as exc:
            return Response({"detail": str(exc)}, status=exc.status)
        document = self.get_object()
        return Response(self.get_serializer(document).data)

    @action(detail=True, methods=["post"], url_path="signature")
    def request_signature(self, request, *args, **kwargs):
        """Ask the lease tenant (and co-tenants) and the manager to sign the PDF; with sign_now
        the manager signs right away."""
        document = self.get_object()
        sign_now = request.data.get("sign_now") is True
        if sign_now:
            deny_if_impersonating(request, "podepsat dokument")
        co_tenants = request.data.get("co_tenants")  # Ids; absent = all co-tenants (#80).
        if co_tenants is not None and not isinstance(co_tenants, list):
            return Response({"co_tenants": "Očekává se seznam."}, status=400)
        return self._signature_action(
            lambda: signing.request_signature(
                document,
                request.user,
                sign_now,
                client_ip(request),
                user_agent(request),
                co_tenants,
            )
        )

    @action(detail=True, methods=["post"], url_path="signature/external")
    def mark_signed(self, request, *args, **kwargs):
        """The file is already signed outside the app; body {signed_on?, note?}."""
        document = self.get_object()
        signed_on = request.data.get("signed_on") or None
        if signed_on:
            signed_on = serializers.DateField().run_validation(signed_on)
        note = str(request.data.get("note", ""))
        return self._signature_action(
            lambda: signing.mark_signed(document, request.user, signed_on, note)
        )

    def _open_request(self):

        return SignatureRequest.objects.filter(
            document=self.get_object(), status=SignatureRequest.Status.PENDING
        ).first()

    @action(detail=True, methods=["post"], url_path="signature/cancel")
    def cancel_signature(self, request, *args, **kwargs):
        """Cancels the pending request or removes the "signed outside the app" mark."""
        open_request = (
            self._open_request()
            or SignatureRequest.objects.filter(
                document=self.get_object(),
                method=SignatureRequest.Method.EXTERNAL,
                status=SignatureRequest.Status.COMPLETED,
            ).first()
        )
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(lambda: signing.cancel(open_request))

    @action(detail=True, methods=["post"], url_path="signature/remind")
    def remind_signature(self, request, *args, **kwargs):
        """E-mails the tenant again (the portal invitation if they have not logged in yet)."""
        open_request = self._open_request()
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(lambda: signing.remind(open_request))

    @action(detail=True, methods=["post"], url_path="signature/sign")
    def sign_signature(self, request, *args, **kwargs):
        """The manager signs as the landlord, confirmed by being logged in."""
        deny_if_impersonating(request, "podepsat dokument")
        open_request = self._open_request()
        if open_request is None:
            return Response({"detail": "Žádná žádost nečeká."}, status=status.HTTP_409_CONFLICT)
        return self._signature_action(
            lambda: signing.sign_as_landlord(
                open_request, request.user, client_ip(request), user_agent(request)
            )
        )

    @action(detail=True, methods=["get"])
    def file(self, request, *args, **kwargs):
        """Once signed in the app, only the signed PDF is available (with the signature pages)."""
        document = self.get_object()
        signed = signing.signed_copy(document)
        response = FileResponse(
            (signed.signed_file if signed else document.file).open("rb"),
            as_attachment=request.query_params.get("inline") != "1"
            or document.content_type != "application/pdf",
            filename=f"{document.title} - podepsáno.pdf" if signed else document.original_name,
            content_type="application/pdf" if signed else document.content_type,
        )
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "sandbox"
        return response
