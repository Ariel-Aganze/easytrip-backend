from __future__ import annotations

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.geo.models import Country, Currency

from ..models import AgentMembership, Operator, OperatorDocument, PayoutAccount


class PayoutAccountSerializer(serializers.ModelSerializer):
    currency = serializers.SlugRelatedField(slug_field="code", queryset=Currency.objects.all())

    class Meta:
        model = PayoutAccount
        fields = [
            "id",
            "provider",
            "msisdn",
            "account_name",
            "currency",
            "is_default",
            "is_verified",
            "created_at",
        ]
        read_only_fields = ["id", "is_verified", "created_at"]


class OperatorDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = OperatorDocument
        fields = ["id", "document_type", "status", "note", "created_at"]
        read_only_fields = ["id", "status", "note", "created_at"]


class OperatorDocumentUploadSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=OperatorDocument.DocumentType.choices)
    file = serializers.FileField()


class OperatorDocumentAdminSerializer(serializers.ModelSerializer):
    """Admin-only: includes the file URL (admins are trusted reviewers)."""

    file = serializers.FileField(read_only=True)

    class Meta:
        model = OperatorDocument
        fields = ["id", "document_type", "status", "note", "file", "created_at"]


class OperatorSerializer(serializers.ModelSerializer):
    country = serializers.SlugRelatedField(slug_field="code", queryset=Country.objects.all())

    class Meta:
        model = Operator
        fields = [
            "id",
            "operator_type",
            "legal_name",
            "display_name",
            "country",
            "address",
            "contact_email",
            "contact_phone",
            "status",
            "rejection_reason",
            "submitted_at",
            "verified_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "rejection_reason",
            "submitted_at",
            "verified_at",
            "created_at",
        ]


class OperatorAdminSerializer(OperatorSerializer):
    documents = serializers.SerializerMethodField()
    payout_accounts = PayoutAccountSerializer(many=True, read_only=True)

    class Meta(OperatorSerializer.Meta):
        fields = OperatorSerializer.Meta.fields + ["documents", "payout_accounts", "verified_by"]

    @extend_schema_field(OperatorDocumentAdminSerializer(many=True))
    def get_documents(self, obj):
        return OperatorDocumentAdminSerializer(
            obj.documents.all(), many=True, context=self.context
        ).data


class RejectSerializer(serializers.Serializer):
    reason = serializers.CharField()


class AgentMembershipSerializer(serializers.ModelSerializer):
    agent_name = serializers.CharField(source="user.full_name", read_only=True)
    agent_phone = serializers.CharField(source="user.phone_number", read_only=True)

    class Meta:
        model = AgentMembership
        fields = ["id", "agent_name", "agent_phone", "status", "created_at"]
        read_only_fields = fields


class AddAgentSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=16)
