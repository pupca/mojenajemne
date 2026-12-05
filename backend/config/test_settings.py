"""Settings for the automated test suite."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key")

import tempfile  # noqa: E402

from .settings import *  # noqa: E402,F403

MEDIA_ROOT = tempfile.mkdtemp(prefix="mojenajemne-test-media-")
# Tests never touch S3, even when the shell has FILES_S3_BUCKET set.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
