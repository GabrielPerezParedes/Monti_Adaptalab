"""When health may declare rag=true."""
from __future__ import annotations

import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import CorpusFragment, FragmentVersion


def rag_ready(session: Session) -> bool:
    forced = os.getenv('MONTI_RAG_READY', '').strip().lower()
    if forced in {'0', 'false', 'no', 'off'}:
        return False
    active = session.scalar(
        select(func.count()).select_from(CorpusFragment).where(CorpusFragment.active.is_(True))
    )
    if not active:
        return False
    with_version = session.scalar(
        select(func.count())
        .select_from(CorpusFragment)
        .where(
            CorpusFragment.active.is_(True),
            CorpusFragment.current_version_id.is_not(None),
        )
    )
    if not with_version:
        return False
    # At least one version body exists for active fragments
    joined = session.scalar(
        select(func.count())
        .select_from(FragmentVersion)
        .join(CorpusFragment, CorpusFragment.current_version_id == FragmentVersion.id)
        .where(CorpusFragment.active.is_(True))
    )
    if not joined:
        return False
    if forced in {'1', 'true', 'yes', 'on'}:
        return True
    # Default: ready when corpus seeded (lexical retrieval always works without API key)
    return True
