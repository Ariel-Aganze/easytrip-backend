from __future__ import annotations

from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import mixins, serializers, viewsets

from apps.audit.services import audit
from apps.common.permissions import IsAdministrator

from ..models import Currency, ExchangeRate


class ExchangeRateSerializer(serializers.ModelSerializer):
    base = serializers.SlugRelatedField(slug_field="code", queryset=Currency.objects.all())
    quote = serializers.SlugRelatedField(slug_field="code", queryset=Currency.objects.all())
    effective_at = serializers.DateTimeField(required=False)

    class Meta:
        model = ExchangeRate
        fields = ["id", "base", "quote", "rate", "effective_at", "source", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        if attrs["base"] == attrs["quote"]:
            raise serializers.ValidationError(_("Base and quote currencies must differ."))
        if attrs["rate"] <= 0:
            raise serializers.ValidationError({"rate": _("Must be positive.")})
        attrs.setdefault("effective_at", timezone.now())
        return attrs


class AdminExchangeRateViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """GET/POST /admin/exchange-rates/?base=&quote= — rates are append-only
    (a new row supersedes the previous one from its effective_at)."""

    permission_classes = [IsAdministrator]
    serializer_class = ExchangeRateSerializer

    def get_queryset(self):
        qs = ExchangeRate.objects.all()
        params = self.request.query_params
        if base := params.get("base"):
            qs = qs.filter(base_id=base.upper())
        if quote := params.get("quote"):
            qs = qs.filter(quote_id=quote.upper())
        return qs

    def perform_create(self, serializer):
        rate = serializer.save()
        audit(
            action="exchange_rate.create",
            target=rate,
            request=self.request,
            base=rate.base_id,
            quote=rate.quote_id,
            rate=rate.rate,
        )
