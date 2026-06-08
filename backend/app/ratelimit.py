"""Shared rate limiter.

Defined in its own module so routes can decorate handlers without importing the
app factory (avoiding an import cycle). Keyed by client IP; suitable for a
single-instance deployment. For multi-instance, point ``storage_uri`` at Redis.
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address, default_limits=[])
