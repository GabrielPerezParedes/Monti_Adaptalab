"""Persistence smoke: same SQLite file survives app reconnect; Postgres gated."""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from monti.main import create_app
from monti.storage import storage_backend


def test_health_exposes_storage_and_deployment_mode(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'false')
    db = f'sqlite:///{tmp_path / "persist.sqlite3"}'
    with TestClient(create_app(db)) as client:
        health = client.get('/api/health').json()
        assert health['storage'] == 'sqlite'
        assert health['deployment_mode'] == 'local-prototype'


def test_sqlite_lab_survives_app_reconnect(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'false')
    monkeypatch.setenv('MONTI_DEV_TEACHER_KEY', 'monti-local-teacher')
    db_path = tmp_path / 'persist2.sqlite3'
    url = f'sqlite:///{db_path}'
    teacher = {'X-Teacher-Key': 'monti-local-teacher'}

    with TestClient(create_app(url)) as client:
        created = client.post(
            '/api/teacher/labs',
            headers=teacher,
            json={'course': '4B', 'difficulty': 'medium', 'seed': 42},
        )
        assert created.status_code == 201, created.text
        lab_id = created.json()['id']
        client.post(f'/api/teacher/labs/{lab_id}/publish', headers=teacher)

    with TestClient(create_app(url)) as client:
        listed = client.get('/api/teacher/labs', headers=teacher)
        assert listed.status_code == 200
        assert any(row['id'] == lab_id for row in listed.json())
        public = client.get(f'/api/labs/{lab_id}')
        assert public.status_code == 200
        assert public.json()['published'] is True


@pytest.mark.skipif(
    not os.getenv('MONTI_TEST_DATABASE_URL', '').lower().startswith('postgres'),
    reason='Set MONTI_TEST_DATABASE_URL=postgresql+psycopg://… to run Postgres smoke',
)
def test_postgres_storage_health_when_configured(monkeypatch):
    url = os.environ['MONTI_TEST_DATABASE_URL']
    monkeypatch.setenv('MONTI_DATABASE_URL', url)
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    assert storage_backend(url) == 'postgresql'
    with TestClient(create_app(url)) as client:
        health = client.get('/api/health').json()
        assert health['storage'] == 'postgresql'
        assert health['deployment_mode'] == 'classroom'
