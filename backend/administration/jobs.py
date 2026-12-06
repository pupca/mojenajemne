"""Stav plánovaných úloh (#95): every scheduled task records its last run.

Wrap the task function: `@shared_task` above `@tracked`. The record is written outside the
task's own work, so a failing task still leaves its error, and a broken record never breaks
the task itself.
"""

import functools
import logging

from django.db.models import F
from django.utils import timezone

log = logging.getLogger(__name__)


def task_name(func) -> str:
    return f"{func.__module__}.{func.__name__}"


def tracked(func):
    name = task_name(func)

    @functools.wraps(func)
    def run(*args, **kwargs):
        from .models import TaskStatus

        def save(**fields):
            try:
                TaskStatus.objects.get_or_create(task=name)
                TaskStatus.objects.filter(task=name).update(**fields)
            except Exception:  # noqa: BLE001 - the record must not break the task
                log.exception("Task status of %s not saved", name)

        save(last_started_at=timezone.now())
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            now = timezone.now()
            save(
                last_finished_at=now,
                last_ok=False,
                last_error_at=now,
                last_error=f"{type(exc).__name__}: {exc}"[:500],
                failures=F("failures") + 1,
            )
            raise
        now = timezone.now()
        save(
            last_finished_at=now,
            last_ok=True,
            last_success_at=now,
            last_result=str(result)[:300],
            failures=0,
        )
        return result

    return run
