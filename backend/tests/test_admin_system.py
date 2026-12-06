"""Administrace → Systém (#95): the deployed version and the state of scheduled tasks."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from administration.models import TaskStatus
from banking import tasks as bank_tasks
from config.celery import app
from ledger import tasks as ledger_tasks

URL = "/api/admin/system/"


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def states(admin):
    return {t["key"]: t for t in admin.get(URL).data["tasks"]}


def test_only_a_superadmin_sees_the_system(pilot, admin):
    assert pilot["client"].get(URL).status_code == 404
    assert admin.get(URL).status_code == 200


def test_version_and_commit_link(admin, settings):
    settings.APP_VERSION = ""
    assert admin.get(URL).data["commit_url"] == ""
    settings.APP_VERSION = "abc123"
    data = admin.get(URL).data
    assert data["version"] == "abc123" and data["commit_url"].endswith("/commit/abc123")


def test_tasks_keep_their_celery_names(settings):
    from notifications import tasks as notify_tasks

    names = {
        ledger_tasks.generate_current_month.name,
        notify_tasks.send_reminders.name,
        bank_tasks.fetch_notices.name,
    }
    assert names == {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert names <= set(app.tasks)


def test_a_run_is_recorded_and_states_follow(pilot, admin, monkeypatch, settings):
    settings.BANK_INBOX_DIR = ""
    settings.BANK_IMAP_HOST = ""
    before = states(admin)
    assert {t["state"] for t in before.values()} == {"never"}
    assert before["fetch-bank-notices"]["interval"] == 60
    assert before["generate-monthly-charges"]["interval"] == 3600

    assert ledger_tasks.generate_current_month() >= 0
    charges = states(admin)["generate-monthly-charges"]
    assert charges["state"] == "ok" and charges["last_result"].isdigit()
    assert charges["label"] == "Vystavení předpisů" and charges["failures"] == 0

    # A failing run: the error and the count, and the task still raises.
    def broken():
        raise RuntimeError("IMAP nedostupné")

    monkeypatch.setattr(bank_tasks.inbox, "fetch", broken)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            bank_tasks.fetch_notices()
    notices = states(admin)["fetch-bank-notices"]
    assert notices["state"] == "failing" and notices["failures"] == 2
    assert notices["last_error"] == "RuntimeError: IMAP nedostupné"
    monkeypatch.undo()
    settings.BANK_INBOX_DIR = ""
    settings.BANK_IMAP_HOST = ""
    bank_tasks.fetch_notices()
    notices = states(admin)["fetch-bank-notices"]
    assert notices["state"] == "ok" and notices["failures"] == 0
    assert notices["last_error"] == "RuntimeError: IMAP nedostupné"  # Kept for the record.

    # No success for more than three intervals: the task does not run.
    TaskStatus.objects.filter(task="ledger.tasks.generate_current_month").update(
        last_success_at=timezone.now() - dt.timedelta(hours=4)
    )
    assert states(admin)["generate-monthly-charges"]["state"] == "stale"
