from django.urls import path

from .admin_views import (
    AdminUserActivateView,
    AdminUserDetailView,
    AdminUserListView,
    AdminUserSuspendView,
)

app_name = "accounts_admin"

urlpatterns = [
    path("", AdminUserListView.as_view(), name="list"),
    path("<int:pk>/", AdminUserDetailView.as_view(), name="detail"),
    path("<int:pk>/suspend/", AdminUserSuspendView.as_view(), name="suspend"),
    path("<int:pk>/activate/", AdminUserActivateView.as_view(), name="activate"),
]
