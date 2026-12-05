"""Load curated JSON into Work / CorpusFragment / FragmentVersion."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import CorpusFragment, FragmentVersion, Work, now

REQUIRED_FRAGMENT_FIELDS = ('id', 'work_id', 'section', 'fragment_type', 'version', 'printed_page', 'pdf_page', 'body')
ALLOWED_TYPES = {'theory', 'problem', 'resolution'}


def corpus_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / 'corpus_data'


def _load_json(path: Path):
    with path.open(encoding='utf-8') as fh:
        return json.load(fh)


def seed_corpus(session: Session, *, replace_active: bool = False) -> dict:
    root = corpus_data_dir()
    works_path = root / 'works.json'
    fragments_dir = root / 'fragments'
    if not works_path.is_file():
        raise ValueError(f'Falta {works_path}')
    works = _load_json(works_path)
    if not isinstance(works, list) or not works:
        raise ValueError('works.json debe ser una lista no vacía')

    for w in works:
        if not w.get('id') or not w.get('title') or not w.get('citation'):
            raise ValueError('Cada obra requiere id, title y citation')
        row = session.get(Work, w['id'])
        if row:
            row.title = w['title']
            row.citation = w['citation']
            row.notes = w.get('notes')
        else:
            session.add(
                Work(id=w['id'], title=w['title'], citation=w['citation'], notes=w.get('notes'))
            )

    fragment_files = sorted(fragments_dir.glob('*.json')) if fragments_dir.is_dir() else []
    if not fragment_files:
        raise ValueError(f'No hay fragmentos en {fragments_dir}')

    n_frag = n_ver = 0
    for path in fragment_files:
        data = _load_json(path)
        items = data if isinstance(data, list) else [data]
        for item in items:
            missing = [f for f in REQUIRED_FRAGMENT_FIELDS if not str(item.get(f) or '').strip()]
            if missing:
                raise ValueError(
                    f'Fragmento incompleto en {path.name}: faltan {", ".join(missing)} '
                    '(work_id, pages, section, type, version, body son obligatorios)'
                )
            ftype = item['fragment_type']
            if ftype not in ALLOWED_TYPES:
                raise ValueError(f'fragment_type inválido: {ftype}')
            body = str(item['body']).strip()
            if not body or len(body) > 8000:
                raise ValueError(f'body debe tener 1…8000 caracteres ({path.name})')

            frag = session.get(CorpusFragment, item['id'])
            if not frag:
                frag = CorpusFragment(
                    id=item['id'],
                    work_id=item['work_id'],
                    section=item['section'],
                    fragment_type=ftype,
                    active=True,
                )
                session.add(frag)
                session.flush()
                n_frag += 1
            else:
                frag.work_id = item['work_id']
                frag.section = item['section']
                frag.fragment_type = ftype
                frag.active = True
                frag.updated_at = now()
                n_frag += 1

            existing = session.scalar(
                select(FragmentVersion).where(
                    FragmentVersion.fragment_id == frag.id,
                    FragmentVersion.version == item['version'],
                )
            )
            if existing:
                if replace_active:
                    # Do not delete history; only refresh current pointer if needed
                    frag.current_version_id = existing.id
                else:
                    frag.current_version_id = existing.id
            else:
                ver = FragmentVersion(
                    id=str(uuid4()),
                    fragment_id=frag.id,
                    version=str(item['version']),
                    printed_page=str(item['printed_page']),
                    pdf_page=str(item['pdf_page']),
                    body=body,
                    ocr_notes=item.get('ocr_notes'),
                )
                session.add(ver)
                session.flush()
                frag.current_version_id = ver.id
                n_ver += 1

    session.commit()
    return {
        'works': len(works),
        'fragments': n_frag,
        'versions': n_ver,
        'embeddings': 0,
    }
