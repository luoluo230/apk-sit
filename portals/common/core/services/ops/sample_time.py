"""Ops timestamps are UTC, including old records written without a suffix."""
from datetime import datetime, timezone
from time import time


def utc_timestamp(value):
    try:
        text = str(value or "").strip()
        instant = datetime.fromisoformat(text.removesuffix("Z") + "+00:00" if text.endswith("Z") else text)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        return instant.timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def age_seconds(value):
    stamp = utc_timestamp(value)
    return None if stamp is None else time() - stamp


def elapsed_seconds(value):
    age = age_seconds(value)
    return int(age) if age is not None and age >= 0 else None
