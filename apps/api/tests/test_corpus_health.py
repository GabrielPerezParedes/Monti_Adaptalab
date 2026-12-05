"""US4: rag flag gated; generative flags false; labs still work."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.main import create_app
from tests.conftest import auth_header

ADMIN = {'login': 'admin@chealth.local', 'password': 'password-admin-1'}
TEACHER = {'X-Teacher-Key': 'monti-local-teacher'}


@pytest.fixture
def school_client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "chealth.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


@pytest.fixture
def legacy_client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'false')
    monkeypatch.setenv('MONTI_DEV_TEACHER_KEY', TEACHER['X-Teacher-Key'])
    with TestClient(create_app(f'sqlite:///{tmp_path / "legacy_h.sqlite3"}')) as c:
        yield c


def test_rag_false_until_seed_then_true(school_client):
    health = school_client.get('/api/health').json()
    assert health['rag'] is False
    assert health['generative_tutor'] is False
    assert health['generative_voice'] is False
    h = auth_header(school_client.post('/api/auth/login', json=ADMIN).json()['token'])
    assert school_client.post('/api/admin/corpus/seed', headers=h, json={}).status_code == 200
    after = school_client.get('/api/health').json()
    assert after['rag'] is True
    assert after['generative_tutor'] is False
    assert after['generative_voice'] is False


def test_parametric_lab_still_works(legacy_client):
    lab = legacy_client.post('/api/teacher/labs', headers=TEACHER, json={'seed': 1, 'difficulty': 'basic'})
    assert lab.status_code == 201
    assert lab.json()['rubric_version'] == '45-v1'
