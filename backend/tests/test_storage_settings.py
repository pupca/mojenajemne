"""Production stores uploads in S3; the settings must keep Django's file semantics."""

import importlib
import sys


def load_settings(monkeypatch, **env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    sys.modules.pop("config.settings", None)
    try:
        return importlib.import_module("config.settings")
    finally:
        sys.modules.pop("config.settings", None)


def test_uploads_go_to_a_private_s3_bucket_when_configured(monkeypatch):
    settings = load_settings(
        monkeypatch,
        FILES_S3_BUCKET="mojenajemne-files-test",
        FILES_S3_REGION="eu-north-1",
        FILES_S3_ACCESS_KEY_ID="AKIATEST",
        FILES_S3_SECRET_ACCESS_KEY="secret",
    )
    default = settings.STORAGES["default"]
    assert default["BACKEND"] == "storages.backends.s3.S3Storage"
    options = default["OPTIONS"]
    assert options["bucket_name"] == "mojenajemne-files-test"
    assert options["region_name"] == "eu-north-1"
    # A second upload with the same name must not replace the first (e.g. a signed contract).
    assert options["file_overwrite"] is False
    assert options["default_acl"] is None
    assert options["querystring_expire"] <= 60


def test_uploads_stay_on_disk_without_a_bucket(monkeypatch):
    monkeypatch.delenv("FILES_S3_BUCKET", raising=False)
    settings = load_settings(monkeypatch)
    assert settings.STORAGES["default"]["BACKEND"].endswith("FileSystemStorage")
