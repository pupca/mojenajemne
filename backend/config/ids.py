"""Primary keys of the app's own tables: UUIDv7 (RFC 9562).

IDs appear in URLs and the API, so they must not be guessable or reveal how many records exist.
Version 7 has 74 random bits and starts with the creation time in milliseconds, so ordering by
`id` (or `pk`) still means "in the order created", which lists and tiebreakers rely on. Within
one millisecond a counter in the random bits keeps the IDs of one process increasing.
Python 3.14 has uuid.uuid7; until the app moves to it, this does the same.
"""

import os
import threading
import time
import uuid

from django.db import models

_lock = threading.Lock()
_last_ms = 0
_counter = 0  # 12 bits (rand_a), restarted at a random value below half each millisecond


def uuid7() -> uuid.UUID:
    global _last_ms, _counter
    with _lock:
        ms = time.time_ns() // 1_000_000
        if ms > _last_ms:
            _last_ms, _counter = ms, int.from_bytes(os.urandom(2)) & 0x7FF
        else:  # same millisecond (or the clock went back): continue after the last ID
            _counter += 1
            if _counter > 0xFFF:
                _last_ms, _counter = _last_ms + 1, 0
            ms = _last_ms
    rand_b = int.from_bytes(os.urandom(8)) & ((1 << 62) - 1)
    value = (ms & ((1 << 48) - 1)) << 80 | 0x7 << 76 | _counter << 64 | 0b10 << 62 | rand_b
    return uuid.UUID(int=value)


def uuid_pk():
    return models.UUIDField(primary_key=True, default=uuid7, editable=False)


def parse_id(value) -> uuid.UUID | None:
    """An ID sent by the client, or None when it is not a valid UUID (filtering a UUID column
    by such a value would fail with an error instead of finding nothing)."""
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None
