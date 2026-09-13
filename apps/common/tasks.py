"""Enqueue a task after the current DB transaction commits.

In tests (CELERY_TASK_ALWAYS_EAGER) it runs inline immediately, so behaviour
and assertions stay synchronous; in production it defers to a worker on commit.
"""

from __future__ import annotations

from django.conf import settings
from django.db import transaction


def enqueue(task, *args, **kwargs) -> None:
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        task(*args, **kwargs)  # run the task's function now
    else:
        transaction.on_commit(lambda: task.delay(*args, **kwargs))
