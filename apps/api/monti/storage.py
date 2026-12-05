"""Storage backend detection for SQLite demos vs PostgreSQL classroom."""
from __future__ import annotations

import os


def database_url(explicit: str | None = None) -> str:
    return (explicit or os.getenv('MONTI_DATABASE_URL') or 'sqlite:///./monti.sqlite3').strip()


def storage_backend(url: str | None = None) -> str:
    raw = database_url(url).lower()
    if raw.startswith('postgres'):
        return 'postgresql'
    if raw.startswith('sqlite'):
        return 'sqlite'
    return 'other'


def deployment_mode(*, url: str | None = None, school_auth: bool | None = None) -> str:
    """classroom = shared Postgres + school auth; else local-prototype."""
    if school_auth is None:
        school_auth = os.getenv('MONTI_FEATURE_SCHOOL_AUTH', 'false').strip().lower() in {
            '1',
            'true',
            'yes',
            'on',
        }
    forced = os.getenv('MONTI_DEPLOYMENT_MODE', '').strip().lower()
    if forced in {'classroom', 'local-prototype'}:
        return forced
    if storage_backend(url) == 'postgresql' and school_auth:
        return 'classroom'
    return 'local-prototype'


def is_postgresql(url: str | None = None) -> bool:
    return storage_backend(url) == 'postgresql'
