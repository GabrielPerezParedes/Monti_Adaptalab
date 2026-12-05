"""Lexical retrieval with full attribution (embeddings optional later)."""
from __future__ import annotations

import math
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import CorpusFragment, FragmentVersion, Work


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r'[a-záéíóúñ0-9.]+', text.lower()) if len(t) > 1}


def _lexical_score(query: str, body: str, section: str, fragment_id: str) -> float:
    q = _tokenize(query)
    if not q:
        return 0.0
    doc = _tokenize(f'{body} {section} {fragment_id}')
    if not doc:
        return 0.0
    shared = q & doc
    overlap = len(shared)
    if overlap == 0:
        return 0.0
    # Weak single-token matches (e.g. only "física") should not count as hits
    if overlap < 2 and not any(t.startswith('8.') for t in shared):
        return 0.0
    score = overlap / math.sqrt(len(q) * max(len(doc), 1))
    # Section / exercise id boosts (8.7, 8.8, …)
    q_compact = query.lower().replace(' ', '')
    if section.lower() in q_compact or section.lower() in query.lower():
        score = max(score, 0.65)
    for key in ('parabólico', 'parabolico', 'alcance', 'proyección', 'proyeccion', 'gravedad', 'componente'):
        if key in query.lower() and key in body.lower():
            score = max(score, 0.35)
    return score


def retrieve(session: Session, query: str, *, limit: int = 5, min_score: float = 0.12) -> list[dict[str, Any]]:
    rows = list(
        session.execute(
            select(CorpusFragment, FragmentVersion, Work)
            .join(FragmentVersion, CorpusFragment.current_version_id == FragmentVersion.id)
            .join(Work, Work.id == CorpusFragment.work_id)
            .where(CorpusFragment.active.is_(True))
        ).all()
    )
    scored: list[tuple[float, dict[str, Any]]] = []
    for frag, ver, work in rows:
        score = _lexical_score(query, ver.body, frag.section, frag.id)
        hit = {
            'fragment_id': frag.id,
            'work_id': work.id,
            'section': frag.section,
            'fragment_type': frag.fragment_type,
            'version': ver.version,
            'printed_page': str(ver.printed_page),
            'pdf_page': str(ver.pdf_page),
            'body': ver.body,
            'score': round(score, 4),
            'ocr_notes': ver.ocr_notes,
        }
        scored.append((score, hit))

    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[dict[str, Any]] = []
    for score, hit in scored:
        if score < min_score:
            continue
        out.append(hit)
        if len(out) >= limit:
            break
    return out
