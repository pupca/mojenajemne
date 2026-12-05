"""Settings for the automated test suite."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key")

import tempfile  # noqa: E402

from .settings import *  # noqa: E402,F403

MEDIA_ROOT = tempfile.mkdtemp(prefix="mojenajemne-test-media-")
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
