"""Enqueue a task after the current DB transaction commits.

In tests (CELERY_TASK_ALWAYS_EAGER) it runs inline immediately, so behaviour
and assertions stay synchronous; in production it defers to a worker on commit.

Callers must persist whatever the task needs *before* enqueueing (e.g. a
PENDING Payout row), because a broker outage only logs here: the periodic
reconciliation jobs pick the work up later instead of the request failing
after its data was already committed.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

logger = logging.getLogger(__name__)


def _send(task, args, kwargs) -> None:
    try:
        task.delay(*args, **kwargs)
    except Exception:
        logger.exception("Could not enqueue %s; reconciliation will retry it.", task.name)


def enqueue(task, *args, **kwargs) -> None:
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        task(*args, **kwargs)  # run the task's function now
    else:
        transaction.on_commit(lambda: _send(task, args, kwargs))
