from django.urls import path

from .operator_views import OperatorCancellationPolicyView

app_name = "refunds_operator"

urlpatterns = [
    path(
        "cancellation-policy/",
        OperatorCancellationPolicyView.as_view(),
        name="cancellation-policy",
    ),
]
