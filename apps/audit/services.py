from __future__ import annotations

import json
import logging

from django.core.serializers.json import DjangoJSONEncoder

from .models import AuditLog

logger = logging.getLogger(__name__)


def _client_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (
        forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    ) or None


def audit(*, action: str, actor=None, target=None, request=None, **data) -> AuditLog | None:
    """Record a sensitive action. Never raises: auditing must not break the
    action itself (failures are logged)."""
    try:
        if actor is None and request is not None and request.user.is_authenticated:
            actor = request.user
        clean = json.loads(json.dumps(data, cls=DjangoJSONEncoder))
        return AuditLog.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            target_type=target._meta.label if target is not None else "",
            target_id=str(target.pk) if target is not None else "",
            target_label=str(target)[:255] if target is not None else "",
            data=clean,
            ip_address=_client_ip(request),
        )
    except Exception:
        logger.exception("Failed to write audit entry %s", action)
        return None
