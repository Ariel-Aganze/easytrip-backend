from __future__ import annotations

from rest_framework import serializers
from rest_framework.generics import ListAPIView

from apps.common.permissions import IsAdministrator

from ..models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default=None)
    actor_phone = serializers.CharField(source="actor.phone_number", default=None)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "created_at",
            "action",
            "actor",
            "actor_name",
            "actor_phone",
            "target_type",
            "target_id",
            "target_label",
            "data",
            "ip_address",
        ]
        read_only_fields = fields


class AuditLogListView(ListAPIView):
    """GET /admin/audit-log/?action=&actor=&target_id= (prefix match on action, e.g. 'payout.')."""

    permission_classes = [IsAdministrator]
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor")
        params = self.request.query_params
        if action := params.get("action"):
            qs = qs.filter(action__startswith=action)
        if actor := params.get("actor"):
            qs = qs.filter(actor_id=actor)
        if target := params.get("target_id"):
            qs = qs.filter(target_id=target)
        return qs
