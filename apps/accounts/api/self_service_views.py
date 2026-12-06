"""Self-service account endpoints: profile, password change, phone
verification and password reset by SMS code."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit.services import audit
from apps.common.exceptions import ApplicationError

from .. import otp
from .serializers import UserSerializer

User = get_user_model()


def _language(user) -> str:
    pref = getattr(user, "notification_preference", None)
    return getattr(pref, "language", "en") if pref else "en"


def _check_password_strength(password: str, user) -> None:
    """Django's validators raise a plain ValidationError (-> 500); surface it as a 400."""
    from django.core.exceptions import ValidationError as DjangoValidationError

    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError({"new_password": list(exc.messages)}) from None


def _revoke_sessions(user) -> None:
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["full_name", "email"]

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError(_("A user with this email already exists."))
        return value or None


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


class CodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=10)


class ResetRequestSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=16)


class ResetConfirmSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=16)
    code = serializers.CharField(max_length=10)
    new_password = serializers.CharField(write_only=True)


class PasswordChangeView(APIView):
    """POST /auth/password/change/ — logs out every other session."""

    serializer_class = PasswordChangeSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_verify"

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["current_password"]):
            raise ApplicationError(_("Your current password is incorrect."))
        new = serializer.validated_data["new_password"]
        _check_password_strength(new, user)
        user.set_password(new)
        user.save(update_fields=["password"])
        _revoke_sessions(user)
        audit(action="user.password_change", target=user, request=request)
        return Response({"detail": "Password changed. Please log in again on other devices."})


class PhoneVerifyRequestView(APIView):
    """POST /auth/phone/verify/request/ — SMS a code to my phone."""

    serializer_class = DetailSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        if request.user.phone_verified:
            return Response({"detail": "Your phone number is already verified."})
        otp.issue_code(
            purpose=otp.VERIFY_PHONE,
            phone=request.user.phone_number,
            language=_language(request.user),
        )
        return Response({"detail": "Code sent by SMS."})


class PhoneVerifyConfirmView(APIView):
    """POST /auth/phone/verify/confirm/ {"code": "123456"}"""

    serializer_class = CodeSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_verify"

    def post(self, request):
        serializer = CodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        otp.check_code(
            purpose=otp.VERIFY_PHONE,
            phone=user.phone_number,
            code=serializer.validated_data["code"],
        )
        user.phone_verified = True
        user.phone_verified_at = timezone.now()
        user.save(update_fields=["phone_verified", "phone_verified_at"])
        return Response(UserSerializer(user).data)


class PasswordResetRequestView(APIView):
    """POST /auth/password/reset/request/ {"phone_number"} — always answers the
    same way, so it can't be used to discover which numbers have accounts."""

    serializer_class = ResetRequestSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp"

    def post(self, request):
        serializer = ResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data["phone_number"].strip()
        user = User.objects.filter(phone_number=phone, is_active=True).first()
        if user is not None:
            try:
                otp.issue_code(purpose=otp.RESET_PASSWORD, phone=phone, language=_language(user))
            except ApplicationError:
                pass  # cooldown / SMS failure: same response as unknown numbers
        return Response({"detail": "If this number has an account, a code was sent by SMS."})


class PasswordResetConfirmView(APIView):
    """POST /auth/password/reset/confirm/ {"phone_number", "code", "new_password"}"""

    serializer_class = ResetConfirmSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_verify"

    @transaction.atomic
    def post(self, request):
        serializer = ResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        phone = data["phone_number"].strip()
        user = User.objects.filter(phone_number=phone, is_active=True).first()
        if user is None:
            raise ApplicationError(_("This code has expired. Request a new one."))
        _check_password_strength(data["new_password"], user)
        otp.check_code(purpose=otp.RESET_PASSWORD, phone=phone, code=data["code"])
        user.set_password(data["new_password"])
        if not user.phone_verified:  # they just proved they hold the phone
            user.phone_verified = True
            user.phone_verified_at = timezone.now()
        user.save(update_fields=["password", "phone_verified", "phone_verified_at"])
        _revoke_sessions(user)
        audit(action="user.password_reset", target=user, request=request)
        return Response({"detail": "Password updated. You can now log in."})
