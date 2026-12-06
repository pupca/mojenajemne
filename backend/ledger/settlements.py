"""Vyúčtování of a lease (#130): /api/orgs/<org>/leases/<lease>/settlements/.

The manager uploads the settlement file and its result. The file becomes a lease document the
tenant sees in the portal. A nedoplatek becomes a one-off charge to pay on its own (the regular
charges stay as they are) and the e-mail carries a QR payment. A přeplatek is sent back
separately and never touches the balance; the manager records when it was sent.
"""

from django.db import IntegrityError, transaction
from rest_framework import mixins, serializers, status
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from leasing import documents
from leasing.api.common import Conflict, LeaseChildViewSet
from leasing.models import Lease, LeaseDocument
from notifications import services as notify

from .models import Charge, Settlement


class SettlementSerializer(serializers.ModelSerializer):
    due_date = serializers.DateField(required=False, allow_null=True, write_only=True)
    charge = serializers.SerializerMethodField()
    document = serializers.SerializerMethodField()

    class Meta:
        model = Settlement
        fields = [
            "id",
            "period",
            "result",
            "amount",
            "due_date",
            "charge",
            "document",
            "refunded_on",
            "note",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_charge(self, obj):
        charge = obj.charge
        return charge and {"id": charge.id, "label": charge.label, "due_date": charge.due_date}

    def get_document(self, obj):
        doc = obj.document
        base = self.context["base"]
        return {"id": doc.id, "title": doc.title, "url": f"{base}documents/{doc.id}/file/"}

    def validate_period(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Vyplňte období, například 2026.")
        return value

    def validate(self, attrs):
        if self.instance is None:
            result, amount = attrs.get("result"), attrs.get("amount") or 0
            if result == Settlement.Result.EVEN:
                attrs["amount"] = 0
            elif amount <= 0:
                raise serializers.ValidationError({"amount": "Zadejte kladnou částku v Kč."})
            if result == Settlement.Result.DEBT and not attrs.get("due_date"):
                raise serializers.ValidationError({"due_date": "Zadejte splatnost nedoplatku."})
            if result != Settlement.Result.DEBT:
                attrs.pop("due_date", None)
        elif "refunded_on" in attrs and attrs["refunded_on"]:
            if self.instance.result != Settlement.Result.REFUND:
                raise serializers.ValidationError(
                    {"refunded_on": "Vrácení se zapisuje jen u přeplatku."}
                )
        return attrs


class SettlementViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
):
    serializer_class = SettlementSerializer
    parser_classes = [MultiPartParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return Settlement.objects.filter(lease=self.lease).select_related("charge", "document")

    def get_serializer_context(self):
        base = f"/api/orgs/{self.organization.id}/leases/{self.lease.id}/"
        return {**super().get_serializer_context(), "base": base}

    def create(self, request, *args, **kwargs):
        if self.lease.status == Lease.Status.DRAFT:
            raise Conflict("Vyúčtování jde přidat až k uzavřené smlouvě.")
        serializer = self.get_serializer(
            data={
                key: request.data.get(key)
                for key in ("period", "result", "amount", "due_date", "note")
                if request.data.get(key) not in (None, "")
            }
        )
        serializer.is_valid(raise_exception=True)
        upload = request.FILES.get("file")
        if upload is None:
            raise serializers.ValidationError({"file": "Vyberte soubor s vyúčtováním."})
        try:
            extension, content_type = documents.check_upload(upload)
        except documents.DocumentError as exc:
            raise serializers.ValidationError({"file": str(exc)}) from exc
        data = serializer.validated_data
        period = data["period"]
        if Settlement.objects.filter(lease=self.lease, period=period).exists():
            raise Conflict(f"Vyúčtování za {period} už je zadané.")
        document = LeaseDocument(
            organization=self.organization,
            lease=self.lease,
            kind=LeaseDocument.Kind.SETTLEMENT,
            title=f"Vyúčtování {period}",
            original_name=upload.name[:255],
            extension=extension,
            content_type=content_type,
            size=upload.size,
            published=True,
            uploaded_by=request.user,
        )
        document.file.save(upload.name, upload, save=False)
        try:
            with transaction.atomic():
                document.save()
                charge = None
                if data["result"] == Settlement.Result.DEBT:
                    charge = Charge.objects.create(
                        organization=self.organization,
                        lease=self.lease,
                        kind=Charge.Kind.ONE_OFF,
                        label=f"Nedoplatek z vyúčtování {period}",
                        due_date=data["due_date"],
                        amount=data["amount"],
                        created_by=request.user,
                    )
                item = Settlement.objects.create(
                    organization=self.organization,
                    lease=self.lease,
                    period=period,
                    result=data["result"],
                    amount=data["amount"],
                    document=document,
                    charge=charge,
                    note=data.get("note", ""),
                    created_by=request.user,
                )
                notify.settlement(item)
        except IntegrityError as exc:
            # The same period submitted twice at once: the second one stops here.
            document.file.storage.delete(document.file.name)
            raise Conflict(f"Vyúčtování za {period} už je zadané.") from exc
        except Exception:
            document.file.storage.delete(document.file.name)  # No orphaned file.
            raise
        return Response(self.get_serializer(item).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        item = self.get_object()
        data = {k: v for k, v in request.data.items() if k in ("refunded_on", "note")}
        serializer = self.get_serializer(item, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        """Removes the settlement with its document and the nedoplatek charge."""
        item = self.get_object()
        document, charge = item.document, item.charge
        storage, name = document.file.storage, document.file.name
        with transaction.atomic():
            item.delete()
            if charge:
                charge.delete()
            document.delete()
        transaction.on_commit(lambda: storage.delete(name))
        return Response(status=status.HTTP_204_NO_CONTENT)
