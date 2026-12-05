"""US2: seed validation, version history, student denied admin detail."""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.corpus import seed as seed_mod
from sqlalchemy import select

from monti.database import CorpusFragment, FragmentVersion, connect
from monti.main import create_app
from tests.conftest import auth_header

ADMIN = {'login': 'admin@cver.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "cver.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        c._db_url = url  # type: ignore[attr-defined]
        yield c


def test_incomplete_seed_fails(client, tmp_path, monkeypatch):
    bad = tmp_path / 'fragments'
    bad.mkdir()
    (bad / 'bad.json').write_text('{"id": "x", "work_id": "racso-2009-ch8"}', encoding='utf-8')
    monkeypatch.setattr(seed_mod, 'corpus_data_dir', lambda: tmp_path)
    (tmp_path / 'works.json').write_text(
        '[{"id":"racso-2009-ch8","title":"T","citation":"C"}]',
        encoding='utf-8',
    )
    factory = connect(client._db_url)  # type: ignore[attr-defined]
    with factory() as session:
        with pytest.raises(ValueError, match='incompleto|faltan'):
            seed_mod.seed_corpus(session)


def test_new_version_keeps_prior_and_student_forbidden(client):
    h = auth_header(client.post('/api/auth/login', json=ADMIN).json()['token'])
    assert client.post('/api/admin/corpus/seed', headers=h, json={}).status_code == 200
    factory = connect(client._db_url)  # type: ignore[attr-defined]
    with factory() as session:
        frag = session.get(CorpusFragment, 'racso-2009-ch8-8.7-problem')
        assert frag and frag.current_version_id
        session.add(
            FragmentVersion(
                id=str(uuid4()),
                fragment_id=frag.id,
                version='1.1-edit',
                printed_page='62',
                pdf_page='63',
                body='Versión corregida de orientación 8.7 para historial.',
            )
        )
        session.flush()
        # keep current as latest
        latest = session.scalar(
            select(FragmentVersion).where(
                FragmentVersion.fragment_id == frag.id,
                FragmentVersion.version == '1.1-edit',
            )
        )
        assert latest
        frag.current_version_id = latest.id
        session.commit()

    detail = client.get('/api/admin/corpus/fragments/racso-2009-ch8-8.7-problem', headers=h)
    assert detail.status_code == 200
    versions = {v['version'] for v in detail.json()['versions']}
    assert '1.0' in versions and '1.1-edit' in versions

    # student user
    stu = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'stu@cver.test', 'display_name': 'Stu', 'role': 'student', 'password': 'password-stu-11'},
    )
    assert stu.status_code == 201
    st = client.post('/api/auth/login', json={'login': 'stu@cver.test', 'password': 'password-stu-11'}).json()
    denied = client.get(
        '/api/admin/corpus/fragments/racso-2009-ch8-8.7-problem',
        headers=auth_header(st['token']),
    )
    assert denied.status_code == 403
