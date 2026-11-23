from django.urls import path

from .operator_views import OperatorEarningsView, OperatorPayoutListView

app_name = "payments_operator"

urlpatterns = [
    path("payouts/", OperatorPayoutListView.as_view(), name="payouts"),
    path("earnings/", OperatorEarningsView.as_view(), name="earnings"),
]
