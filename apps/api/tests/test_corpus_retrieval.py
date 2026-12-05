"""US1: attributed retrieval, empty out-of-scope, OCR 8.8, eval bank."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.corpus.seed import corpus_data_dir, seed_corpus
from monti.main import create_app
from tests.conftest import auth_header

ADMIN = {'login': 'admin@corpus.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "corpus.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def _admin_headers(client: TestClient) -> dict[str, str]:
    token = client.post('/api/auth/login', json=ADMIN).json()['token']
    return auth_header(token)


def test_query_returns_attribution_and_ocr_case(client):
    h = _admin_headers(client)
    seeded = client.post('/api/admin/corpus/seed', headers=h, json={})
    assert seeded.status_code == 200, seeded.text
    assert seeded.json()['rag_ready'] is True

    r = client.post(
        '/api/corpus/query',
        headers=h,
        json={'q': 'caso 8.8 velocidad km/h OCR', 'limit': 5},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['rag_ready'] is True
    assert body['results']
    hit = body['results'][0]
    for key in ('work_id', 'printed_page', 'pdf_page', 'section', 'fragment_type', 'version'):
        assert hit.get(key), key
    assert hit['work_id'] == 'racso-2009-ch8'
    assert '120' in hit['body']
    assert '720' not in hit['body'] or (hit.get('ocr_notes') and '720' in (hit.get('ocr_notes') or ''))
    assert hit.get('ocr_notes')

    empty = client.post(
        '/api/corpus/query',
        headers=h,
        json={'q': 'receta de cocina sin física orbital', 'limit': 5},
    )
    assert empty.status_code == 200
    assert empty.json()['results'] == []


def test_eval_bank_hit_rate(client):
    h = _admin_headers(client)
    assert client.post('/api/admin/corpus/seed', headers=h, json={}).status_code == 200
    bank = json.loads((corpus_data_dir() / 'eval_queries.json').read_text(encoding='utf-8'))
    expected = [q for q in bank if q.get('expect_fragment_ids')]
    assert len(expected) >= 10
    hits_ok = 0
    for q in expected:
        resp = client.post('/api/corpus/query', headers=h, json={'q': q['query_text'], 'limit': 5})
        assert resp.status_code == 200
        ids = {row['fragment_id'] for row in resp.json()['results']}
        if ids & set(q['expect_fragment_ids']):
            hits_ok += 1
    assert hits_ok / len(expected) >= 0.8
