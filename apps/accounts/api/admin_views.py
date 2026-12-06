"""Admin user management (SRS §22 Utilisateurs: clients, transporteurs,
agents, administrateurs)."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView, get_object_or_404
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit.services import audit
from apps.common.exceptions import ApplicationError
from apps.common.permissions import IsAdministrator

from ..models import phone_validator

User = get_user_model()


class AdminUserSerializer(serializers.ModelSerializer):
    has_usable_password = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "phone_number",
            "email",
            "full_name",
            "role",
            "is_active",
            "phone_verified",
            "has_usable_password",
            "date_joined",
            "last_login",
        ]
        read_only_fields = [
            "id",
            "phone_number",
            "role",
            "is_active",
            "phone_verified",
            "has_usable_password",
            "date_joined",
            "last_login",
        ]

    def get_has_usable_password(self, obj) -> bool:
        return obj.has_usable_password()

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError(_("A user with this email already exists."))
        return value or None


class AdminUserCreateSerializer(serializers.Serializer):
    """Agents and administrators are provisioned by an admin, never by public
    sign-up. Without a password the account can't log in until the person
    sets one through password reset (SMS code to their phone)."""

    phone_number = serializers.CharField(max_length=16, validators=[phone_validator])
    full_name = serializers.CharField(max_length=255)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    role = serializers.ChoiceField(choices=[User.Role.AGENT, User.Role.ADMIN])
    password = serializers.CharField(required=False, allow_blank=True, write_only=True)

    def validate_phone_number(self, value):
        if User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError(_("A user with this phone number already exists."))
        return value

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(_("A user with this email already exists."))
        return value or None

    def validate_password(self, value):
        if value:
            from django.contrib.auth.password_validation import validate_password

            validate_password(value)
        return value


class AdminUserListView(ListAPIView):
    """GET /admin/users/?role=&is_active=&q=   POST /admin/users/ (agents, admins)."""

    permission_classes = [IsAdministrator]
    serializer_class = AdminUserSerializer

    def get_queryset(self):
        qs = User.objects.all().order_by("-date_joined")
        params = self.request.query_params
        if role := params.get("role"):
            if role not in User.Role.values:
                raise ValidationError(
                    {"role": _("Must be one of %(values)s.") % {"values": User.Role.values}}
                )
            qs = qs.filter(role=role)
        if (active := params.get("is_active")) in ("true", "false"):
            qs = qs.filter(is_active=active == "true")
        if q := params.get("q", "").strip():
            qs = qs.filter(
                Q(phone_number__icontains=q) | Q(full_name__icontains=q) | Q(email__icontains=q)
            )
        return qs

    def post(self, request):
        serializer = AdminUserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = User.objects.create_user(
            phone_number=data["phone_number"],
            full_name=data["full_name"],
            email=data.get("email") or None,
            role=data["role"],
            password=data.get("password") or None,  # None -> unusable password
        )
        audit(action="user.create", target=user, request=request, role=user.role)
        return Response(AdminUserSerializer(user).data, status=status.HTTP_201_CREATED)


class AdminUserDetailView(RetrieveUpdateAPIView):
    """GET/PATCH /admin/users/{id}/ (name, email)."""

    permission_classes = [IsAdministrator]
    serializer_class = AdminUserSerializer
    queryset = User.objects.all()
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        before = {k: getattr(serializer.instance, k) for k in ("full_name", "email")}
        user = serializer.save()
        audit(action="user.update", target=user, request=self.request, before=before)


def _revoke_sessions(user) -> None:
    """Blacklist every outstanding refresh token so a suspended user is logged
    out within one access-token lifetime (30 min)."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class AdminUserSuspendView(APIView):
    serializer_class = AdminUserSerializer  # request body: none (suspend: optional reason)
    permission_classes = [IsAdministrator]

    @transaction.atomic
    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user.pk == request.user.pk:
            raise ApplicationError(_("You cannot suspend your own account."))
        if user.is_superuser and not request.user.is_superuser:
            raise ApplicationError(_("Only a superuser can suspend a superuser."))
        user.is_active = False
        user.save(update_fields=["is_active"])
        _revoke_sessions(user)
        audit(
            action="user.suspend",
            target=user,
            request=request,
            reason=request.data.get("reason", ""),
        )
        return Response(AdminUserSerializer(user).data)


class AdminUserActivateView(APIView):
    serializer_class = AdminUserSerializer  # request body: none (suspend: optional reason)
    permission_classes = [IsAdministrator]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        user.is_active = True
        user.save(update_fields=["is_active"])
        audit(action="user.activate", target=user, request=request)
        return Response(AdminUserSerializer(user).data)
