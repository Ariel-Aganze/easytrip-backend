from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

# Maps a non-global scope to the field that must be set for it.
SCOPE_FIELD = {
    "COUNTRY": "country",
    "VEHICLE_TYPE": "vehicle_type",
    "OPERATOR": "operator",
    "ROUTE": "route",
}


class CommissionRule(BaseModel):
    """One commission percentage, scoped to a dimension.

    Exactly one target field is set for a non-global rule; a GLOBAL rule
    targets nothing and is the base fallback. Resolution precedence (most
    specific first): ROUTE > OPERATOR > VEHICLE_TYPE > COUNTRY > GLOBAL.
    """

    class Scope(models.TextChoices):
        GLOBAL = "GLOBAL", _("Global default")
        COUNTRY = "COUNTRY", _("By country")
        VEHICLE_TYPE = "VEHICLE_TYPE", _("By vehicle type")
        OPERATOR = "OPERATOR", _("By operator")
        ROUTE = "ROUTE", _("By route")

    scope_type = models.CharField(max_length=16, choices=Scope.choices)
    country = models.ForeignKey(
        "geo.Country",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="commission_rules",
    )
    vehicle_type = models.ForeignKey(
        "fleet.VehicleType",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="commission_rules",
    )
    operator = models.ForeignKey(
        "operators.Operator",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="commission_rules",
    )
    route = models.ForeignKey(
        "routing.Route",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="commission_rules",
    )

    percentage = models.DecimalField(max_digits=5, decimal_places=2, help_text=_("0–100"))
    is_active = models.BooleanField(default=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["scope_type"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(percentage__gte=0) & models.Q(percentage__lte=100),
                name="ck_commission_percentage_0_100",
            ),
            models.UniqueConstraint(
                fields=["scope_type"],
                condition=models.Q(scope_type="GLOBAL", is_active=True),
                name="uq_active_global_commission",
            ),
            models.UniqueConstraint(
                fields=["country"],
                condition=models.Q(scope_type="COUNTRY", is_active=True),
                name="uq_active_country_commission",
            ),
            models.UniqueConstraint(
                fields=["vehicle_type"],
                condition=models.Q(scope_type="VEHICLE_TYPE", is_active=True),
                name="uq_active_vehicle_type_commission",
            ),
            models.UniqueConstraint(
                fields=["operator"],
                condition=models.Q(scope_type="OPERATOR", is_active=True),
                name="uq_active_operator_commission",
            ),
            models.UniqueConstraint(
                fields=["route"],
                condition=models.Q(scope_type="ROUTE", is_active=True),
                name="uq_active_route_commission",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.scope_type} {self.percentage}%"

    def clean(self):
        targets = {
            "country": self.country,
            "vehicle_type": self.vehicle_type,
            "operator": self.operator,
            "route": self.route,
        }
        if self.scope_type == self.Scope.GLOBAL:
            if any(targets.values()):
                raise ValidationError(
                    _("A global rule must not target a country, operator, vehicle type or route.")
                )
            return
        expected = SCOPE_FIELD[self.scope_type]
        if targets[expected] is None:
            raise ValidationError(
                _("A %(scope_type)s rule requires a %(expected)s.")
                % {"scope_type": self.scope_type, "expected": expected}
            )
        for name, value in targets.items():
            if name != expected and value is not None:
                raise ValidationError(
                    _("A %(scope_type)s rule must only set %(expected)s.")
                    % {"scope_type": self.scope_type, "expected": expected}
                )
