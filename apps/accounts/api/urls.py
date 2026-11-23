from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView, TokenVerifyView

from .self_service_views import (
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    PhoneVerifyConfirmView,
    PhoneVerifyRequestView,
)
from .views import LoginView, LogoutView, MeView, RegisterView

app_name = "accounts"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("token/verify/", TokenVerifyView.as_view(), name="token-verify"),
    path("me/", MeView.as_view(), name="me"),
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("password/reset/request/", PasswordResetRequestView.as_view(), name="reset-request"),
    path("password/reset/confirm/", PasswordResetConfirmView.as_view(), name="reset-confirm"),
    path("phone/verify/request/", PhoneVerifyRequestView.as_view(), name="verify-request"),
    path("phone/verify/confirm/", PhoneVerifyConfirmView.as_view(), name="verify-confirm"),
]
