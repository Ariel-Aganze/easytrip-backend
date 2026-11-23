from django.urls import path

from .admin_views import (
    AdminLedgerListView,
    AdminPaymentListView,
    AdminPayoutListView,
    AdminPayoutRetryView,
    AdminReconciliationView,
)

app_name = "payments_admin"

urlpatterns = [
    path("payments/", AdminPaymentListView.as_view(), name="payments"),
    path("payouts/", AdminPayoutListView.as_view(), name="payouts"),
    path("payouts/<uuid:pk>/retry/", AdminPayoutRetryView.as_view(), name="payout-retry"),
    path("ledger/", AdminLedgerListView.as_view(), name="ledger"),
    path("reconciliation/", AdminReconciliationView.as_view(), name="reconciliation"),
]
