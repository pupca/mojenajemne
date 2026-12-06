"""Leases, their charge rules and amendments."""

import secrets
from contextlib import contextmanager

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils.text import slugify
from rest_framework import mixins, serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from ledger import services as ledger
from portal import invites

from .. import services
from ..models import (
    Amendment,
    AmendmentChange,
    ChargeRule,
    Lease,
    Property,
    Tenant,
)
from .common import (
    Conflict,
    LeaseChildViewSet,
    OrgModelViewSet,
    OrgRelatedField,
    missing_contact_fields,
)
from .properties import NewPropertySerializer
from .tenants import NewTenantSerializer


class InitialRuleSerializer(serializers.Serializer):
    """A recurring item valid from the start of the lease."""

    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)
    kind = serializers.ChoiceField(choices=ChargeRule.Kind.choices)
    label = serializers.CharField(max_length=200)
    amount = serializers.IntegerField(min_value=1)


class ChargeRuleSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)

    class Meta:
        model = ChargeRule
        fields = [
            "id",
            "item_key",
            "kind",
            "label",
            "property",
            "amount",
            "valid_from",
            "valid_to",
            "amendment",
        ]
        read_only_fields = ["amendment"]


def unique_item_key(label: str, taken: set[str], fallback: str = "item") -> str:
    base = slugify(label)[:40] or fallback
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    taken.add(key)
    return key


VS_TAKEN = "Tento variabilní symbol už má jiná smlouva. Vygenerujte jiný."


def _vs(value: str) -> str:
    return value.lstrip("0")


def variable_symbol_taken(organization, value: str, exclude: Lease | None = None) -> bool:
    """Taken in the organization, ignoring leading zeros as the bank matching does."""
    others = Lease.objects.filter(organization=organization).exclude(variable_symbol="")
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    wanted = _vs(value)
    return any(_vs(vs) == wanted for vs in others.values_list("variable_symbol", flat=True))


def generate_variable_symbol(organization) -> str:
    """A random six-digit VS no lease of the organization has (decided 6. 12. 2026, #63)."""
    for _ in range(50):
        candidate = str(100_000 + secrets.randbelow(900_000))
        if not variable_symbol_taken(organization, candidate):
            return candidate
    raise Conflict("Volný variabilní symbol se nepodařilo najít, zkuste to znovu.")


@contextmanager
def vs_conflict():
    """Two saves of the same VS at once: the database refuses the second one."""
    try:
        yield
    except IntegrityError as exc:
        if "lease_variable_symbol_unique" not in str(exc):
            raise
        raise serializers.ValidationError({"variable_symbol": [VS_TAKEN]}) from exc


class LeaseSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False)
    new_property = NewPropertySerializer(write_only=True, required=False)
    initial_rules = InitialRuleSerializer(many=True, write_only=True, required=False)
    tenants = OrgRelatedField(queryset=Tenant.objects.all(), many=True, required=False)
    new_tenants = NewTenantSerializer(many=True, write_only=True, required=False)
    tenant_names = serializers.CharField(read_only=True)
    tenant_list = serializers.SerializerMethodField()
    # Always the first tenant (decided 6. 12. 2026, #58); not chosen separately.
    contact = serializers.PrimaryKeyRelatedField(read_only=True)
    contact_detail = serializers.SerializerMethodField()
    property_name = serializers.CharField(source="property.name", read_only=True)
    address = serializers.CharField(source="property.address", read_only=True)
    charge_rules = ChargeRuleSerializer(many=True, read_only=True)
    locks = serializers.SerializerMethodField()

    class Meta:
        model = Lease
        fields = [
            "id",
            "property",
            "property_name",
            "address",
            "tenants",
            "new_tenants",
            "tenant_names",
            "tenant_list",
            "contact",
            "contact_detail",
            "start_date",
            "end_date",
            "status",
            "due_day",
            "variable_symbol",
            "bank_account",
            "payment_reference",
            "charge_rules",
            "locks",
            "new_property",
            "initial_rules",
        ]

    def get_locks(self, obj):
        """Only the detail needs them (the edit dialog); the list skips the queries."""
        view = self.context.get("view")
        if view is not None and getattr(view, "action", None) == "list":
            return None
        return services.lease_locks(obj)

    def get_tenant_list(self, obj):
        """The contact person first, then the other tenants."""
        ordered = sorted(obj.tenants.all(), key=lambda t: (t.id != obj.contact_id, t.id))
        return [{"id": t.id, "name": t.name} for t in ordered]

    def get_contact_detail(self, obj):
        c = obj.contact
        if c is None:
            return None
        return {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "portal_status": invites.portal_status(c),
            "portal_invited_at": c.portal_invited_at,
        }

    def validate_variable_symbol(self, value):
        if value and not value.isdigit():
            raise serializers.ValidationError("Variabilní symbol může obsahovat jen číslice.")
        if value and variable_symbol_taken(
            self.context["view"].organization, value, exclude=self.instance
        ):
            raise serializers.ValidationError(VS_TAKEN)
        return value

    def validate_due_day(self, value):
        if not 1 <= value <= 31:
            raise serializers.ValidationError("Den splatnosti musí být 1 až 31.")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("property") and not attrs.get("new_property"):
            raise serializers.ValidationError(
                {"property": "Vyberte nemovitost nebo založte novou."}
            )
        if self.instance is None and not attrs.get("tenants") and not attrs.get("new_tenants"):
            raise serializers.ValidationError({"tenants": "Vyberte nájemníka nebo zadejte nového."})
        if self.instance is not None and "new_tenants" in attrs:
            raise serializers.ValidationError(
                {"new_tenants": "Nového nájemníka lze zadat jen při založení smlouvy."}
            )
        if attrs.get("property") and attrs.get("new_property"):
            raise serializers.ValidationError(
                {"property": "Zadejte buď existující, nebo novou nemovitost."}
            )
        if "contact" in self.initial_data:
            raise serializers.ValidationError(
                {"contact": "Kontaktní osoba je vždy první nájemník smlouvy."}
            )
        self._validate_contact(attrs)
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Konec nesmí být před začátkem."})
        if self.instance is not None and ("new_property" in attrs or "initial_rules" in attrs):
            raise serializers.ValidationError(
                "Novou nemovitost a počáteční položky lze zadat jen při založení smlouvy."
            )
        if self.instance is not None and attrs.get("status", self.instance.status) != (
            self.instance.status
        ):
            # A draft starts through the start action (it issues the charges); a lease ends by
            # setting its end date.
            raise serializers.ValidationError(
                {"status": "Stav se mění spuštěním nájmu, ne úpravou smlouvy."}
            )
        return attrs

    def _validate_contact(self, attrs):
        """The first tenant becomes the contact person and needs an e-mail and a phone."""
        if attrs.get("tenants"):
            first = attrs["tenants"][0]
            if missing_contact_fields(first):
                raise serializers.ValidationError(
                    {
                        "tenants": f"{first.name} bude kontaktní osoba a musí mít e-mail "
                        "i telefon. Doplňte je u nájemníka."
                    }
                )
        elif attrs.get("new_tenants"):
            if errors := missing_contact_fields(attrs["new_tenants"][0]):
                rows = [{} for _ in attrs["new_tenants"]]
                rows[0] = {key: [message] for key, message in errors.items()}
                raise serializers.ValidationError({"new_tenants": rows})

    @transaction.atomic
    def create(self, validated_data):
        new_property = validated_data.pop("new_property", None)
        rules = validated_data.pop("initial_rules", [])
        tenants = list(validated_data.pop("tenants", []))
        organization = validated_data["organization"]
        for person in validated_data.pop("new_tenants", []):
            tenants.append(Tenant.objects.create(organization=organization, **person))
        if new_property:
            validated_data["property"] = Property.objects.create(
                organization=organization, **new_property
            )
        with vs_conflict():
            lease = Lease.objects.create(**validated_data, contact=tenants[0] if tenants else None)
        lease.tenants.set(tenants)
        taken: set[str] = set()
        for rule in rules:
            key = rule.get("item_key")
            if not key or key in taken:
                key = unique_item_key(key or rule["label"], taken)
            taken.add(key)
            ChargeRule.objects.create(
                organization=organization,
                lease=lease,
                item_key=key,
                kind=rule["kind"],
                label=rule["label"],
                amount=rule["amount"],
                valid_from=lease.start_date,
                valid_to=lease.end_date,
            )
        ledger.issue_due(lease)
        return lease

    @transaction.atomic
    def update(self, instance, validated_data):
        Lease.objects.select_for_update().filter(pk=instance.pk).first()
        try:
            services.change_term(
                instance,
                validated_data.get("start_date", instance.start_date),
                validated_data.get("end_date", instance.end_date),
                property_changed="property" in validated_data
                and validated_data["property"].pk != instance.property_id,
            )
        except services.LeaseChangeError as exc:
            raise serializers.ValidationError({exc.field: [str(exc)]}) from exc
        tenants = validated_data.get("tenants")
        with vs_conflict():
            lease = super().update(instance, validated_data)
        if tenants:
            Lease.objects.filter(pk=lease.pk).update(contact=tenants[0])
            lease.contact = tenants[0]
        lease.ensure_contact()
        return lease


class AmendmentChangeSerializer(serializers.ModelSerializer):
    property = OrgRelatedField(queryset=Property.objects.all(), required=False, allow_null=True)
    item_key = serializers.SlugField(max_length=50, required=False, allow_blank=True)

    class Meta:
        model = AmendmentChange
        fields = [
            "id",
            "kind",
            "item_key",
            "charge_kind",
            "label",
            "property",
            "amount",
            "valid_to",
        ]
        extra_kwargs = {"amount": {"min_value": 1}}

    def validate(self, attrs):
        if attrs["kind"] == AmendmentChange.Kind.SET_AMOUNT and not attrs.get("item_key"):
            raise serializers.ValidationError({"item_key": "Vyberte položku, která se mění."})
        if attrs["kind"] == AmendmentChange.Kind.ADD_ITEM and not attrs.get("label", "").strip():
            raise serializers.ValidationError({"label": "Zadejte popis nové položky."})
        return attrs


class AmendmentSerializer(serializers.ModelSerializer):
    changes = AmendmentChangeSerializer(many=True)

    class Meta:
        model = Amendment
        fields = [
            "id",
            "lease",
            "label",
            "signed_on",
            "effective_from",
            "status",
            "confirmed_at",
            "changes",
        ]
        read_only_fields = ["lease", "status", "confirmed_at"]

    def validate_changes(self, value):
        if not value:
            raise serializers.ValidationError("Dodatek musí obsahovat alespoň jednu změnu.")
        return value

    @transaction.atomic
    def create(self, validated_data):
        changes = validated_data.pop("changes")
        lease = validated_data["lease"]
        amendment = Amendment.objects.create(**validated_data)
        taken = set(
            ChargeRule.objects.filter(lease=lease).values_list("item_key", flat=True).distinct()
        )
        for change in changes:
            if change["kind"] == AmendmentChange.Kind.ADD_ITEM and not change.get("item_key"):
                change["item_key"] = unique_item_key(change["label"], taken)
                change.setdefault("charge_kind", ChargeRule.Kind.EXTRA_RENT)
            AmendmentChange.objects.create(amendment=amendment, **change)
        return amendment


class LeaseViewSet(OrgModelViewSet):
    model = Lease
    serializer_class = LeaseSerializer

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("property", "contact__user")
            .prefetch_related("charge_rules", "tenants")
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        lease = Lease.objects.select_for_update().get(pk=instance.pk)
        reason = services.lease_locks(lease)["delete"]
        if reason:
            raise Conflict(reason)
        # Only drafts are left: amendments without effect and the initial monthly items.
        lease.charge_rules.all().delete()
        lease.amendments.all().delete()
        lease.tenants.clear()
        try:
            lease.delete()
        except ProtectedError as exc:  # A charge or payment created meanwhile.
            raise Conflict("Smlouva má mezitím předpisy nebo platby, nelze ji smazat.") from exc

    @action(detail=False, methods=["get"], url_path="variable-symbol")
    def variable_symbol(self, request, *args, **kwargs):
        """A free VS for the form; the save checks it again."""
        return Response({"variable_symbol": generate_variable_symbol(self.organization)})

    @action(detail=True, methods=["get", "post"])
    def start(self, request, *args, **kwargs):
        """GET: which charges starting the lease issues now. POST: start it (draft → active)."""
        lease = self.get_object()
        if request.method == "GET":
            return Response({"months": ledger.start_preview(lease)})
        try:
            past = request.data.get("past", True) is not False
            created = ledger.start_lease(lease, past=past)
        except ledger.LedgerError as exc:
            raise Conflict(str(exc)) from exc
        lease = self.get_queryset().get(pk=lease.pk)
        return Response({**self.get_serializer(lease).data, "charges_created": created})


class ChargeRuleViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
):
    """Initial rules of a lease. Later changes go through amendments."""

    serializer_class = ChargeRuleSerializer

    def get_queryset(self):
        return ChargeRule.objects.filter(lease=self.lease)

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(organization=self.organization, lease=self.lease)
        ledger.issue_due(self.lease)


class AmendmentViewSet(
    LeaseChildViewSet,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
):
    serializer_class = AmendmentSerializer

    def perform_destroy(self, instance):
        with transaction.atomic():
            locked = Amendment.objects.select_for_update().get(pk=instance.pk)
            if locked.status != Amendment.Status.DRAFT:
                raise Conflict("Potvrzený dodatek nelze smazat, je součástí historie smlouvy.")
            locked.delete()

    def get_queryset(self):
        return Amendment.objects.filter(lease=self.lease).prefetch_related("changes")

    def perform_create(self, serializer):
        serializer.save(organization=self.organization, lease=self.lease)

    @action(detail=True, methods=["get"])
    def preview(self, request, *args, **kwargs):
        return Response(services.preview(self.get_object()))

    @action(detail=True, methods=["post"])
    def confirm(self, request, *args, **kwargs):
        try:
            amendment = services.confirm(self.get_object())
        except services.AmendmentError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(amendment).data)
