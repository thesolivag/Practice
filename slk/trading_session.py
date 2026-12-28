"""Reversible current-session views; historical paper records remain in the database."""
from datetime import datetime, timezone

KEY = 'trading_session_started_at'


def setting(db, key, default=None):
    getter = getattr(db, 'get_setting', None)
    if getter:
        return getter(key, default)
    return getattr(db, 'get_settings', lambda: {})().get(key, default)


def started_at(db):
    value = setting(db, KEY, '0')
    try:
        return int(value or 0)
    except (ValueError, TypeError):
        return 0


def timestamp(value):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError:
            return 0
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
    return 0


def current(rows, since):
    return rows if not since else [r for r in rows if timestamp(r.get('created_at')) >= since]
