from django.urls import path

from .views import (
    OperatorCreateView,
    OperatorDocumentsView,
    OperatorMeView,
    OperatorSubmitView,
    PayoutAccountsView,
)

app_name = "operators"

urlpatterns = [
    path("", OperatorCreateView.as_view(), name="create"),
    path("me/", OperatorMeView.as_view(), name="me"),
    path("me/submit/", OperatorSubmitView.as_view(), name="submit"),
    path("me/documents/", OperatorDocumentsView.as_view(), name="documents"),
    path("me/payout-accounts/", PayoutAccountsView.as_view(), name="payout-accounts"),
]
