from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import DeviceToken, Notification, NotificationPreference
from .serializers import NotificationPreferenceSerializer, NotificationSerializer

_INBOX_PREFERENCE = {"PUSH": 0, "SMS": 1, "WHATSAPP": 2, "EMAIL": 3}


class NotificationListView(ListAPIView):
    """GET /notifications/ — every delivery attempt (one row per channel).
    GET /notifications/?inbox=1 — one row per event, for an in-app inbox:
    the same message sent by push + SMS + email appears once (shortest text)."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("inbox") not in ("1", "true"):
            return qs
        best: dict[str, Notification] = {}
        for n in qs.order_by("-created_at")[:500]:
            # dedupe_key = "<EVENT>:<related id>:<CHANNEL>[...]"; fall back to the row id
            group = ":".join((n.dedupe_key or str(n.id)).split(":")[:2])
            current = best.get(group)
            if current is None or _INBOX_PREFERENCE.get(n.channel, 9) < _INBOX_PREFERENCE.get(
                current.channel, 9
            ):
                best[group] = n
        ids = [n.id for n in best.values()]
        return Notification.objects.filter(id__in=ids).order_by("-created_at")


class NotificationPreferenceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=NotificationPreferenceSerializer)
    def get(self, request):
        pref, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return Response(NotificationPreferenceSerializer(pref).data)

    @extend_schema(
        request=NotificationPreferenceSerializer, responses=NotificationPreferenceSerializer
    )
    def put(self, request):
        pref, _ = NotificationPreference.objects.get_or_create(user=request.user)
        serializer = NotificationPreferenceSerializer(pref, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class DeviceTokenSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceToken
        fields = ["id", "token", "platform", "is_active", "created_at", "last_seen_at"]
        read_only_fields = ["id", "is_active", "created_at", "last_seen_at"]
        extra_kwargs = {"token": {"validators": []}}  # re-registering is an upsert


class DeviceTokenView(APIView):
    """POST /notifications/devices/ {"token", "platform"} — register (or move)
    this device to the logged-in user. DELETE /notifications/devices/ {"token"}
    on logout."""

    serializer_class = DeviceTokenSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DeviceTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device, created = DeviceToken.objects.update_or_create(
            token=serializer.validated_data["token"],
            defaults={
                "user": request.user,
                "platform": serializer.validated_data["platform"],
                "is_active": True,
            },
        )
        return Response(
            DeviceTokenSerializer(device).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request):
        token = request.data.get("token") or request.query_params.get("token")
        DeviceToken.objects.filter(user=request.user, token=token).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
