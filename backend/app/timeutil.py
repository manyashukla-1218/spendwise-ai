"""UTC clock helper.

The database columns are plain `DateTime` (no timezone) and, by convention, hold UTC. `datetime.utcnow()` is deprecated,
and a timezone-aware value must NOT be written to or compared with those naive columns (PostgreSQL would convert it
using the session time zone, and comparing aware with naive raises TypeError). This helper therefore returns the
current UTC time as a *naive* datetime, i.e. exactly what `datetime.utcnow()` returned, without the deprecation.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
