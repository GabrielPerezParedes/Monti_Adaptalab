"""US1: reload recovers phase and evidence/turn counts from server."""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from monti.generation import generate
from monti.main import create_app
from monti.physics import solve
from monti.schemas import LabRequest, LaunchState

TEACHER = {'X-Teacher-Key': 'monti-local-teacher'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'false')
    monkeypatch.setenv('MONTI_DEV_TEACHER_KEY', TEACHER['X-Teacher-Key'])
    url = f'sqlite:///{tmp_path / "reload.sqlite3"}'
    with TestClient(create_app(url)) as c:
        yield c, url


def _event(kind, **kwargs):
    return {'id': str(uuid4()), 'kind': kind, **kwargs}


def test_reload_preserves_phase_and_counts(client):
    client_a, url = client
    lab = client_a.post('/api/teacher/labs', headers=TEACHER, json={'seed': 42, 'difficulty': 'basic'}).json()
    assert lab['schema_version']
    assert lab['rubric_version'] == '45-v1'
    assert lab['attempt_policy_version'] == '1.0'
    client_a.post(f"/api/teacher/labs/{lab['id']}/publish", headers=TEACHER)
    join = client_a.post(f"/api/labs/{lab['id']}/join", json={'alias': 'Reload'}).json()
    headers = {'X-Attempt-Token': join['token']}
    base = f"/api/attempts/{join['id']}"
    client_a.post(f'{base}/evaluate', headers=headers)
    witness = generate(LabRequest(seed=42, difficulty='basic'))['private']['witness']
    run = str(uuid4())
    expected = solve(LaunchState(**witness))
    r = client_a.post(
        f'{base}/events',
        headers=headers,
        json={
            'events': [
                _event('launch', run_id=run, state=witness),
                _event('landed', run_id=run, observed_range_m=expected['range_m']),
            ]
        },
    )
    assert r.status_code == 200, r.text
    exp = client_a.post(f'{base}/explanations', headers=headers, json={'text': 'Primera explicación confirmada.'})
    assert exp.status_code == 200
    assert exp.json()['seq'] == 1
    before = client_a.get(f'{base}/report', headers=headers).json()
    assert before['phase'] == 'evaluation'
    assert before['event_count'] >= 2
    assert len(before['explanations']) == 1
    assert before['rubric_version'] == '45-v1'

    # New client session against same DB ("nueva sesión")
    with TestClient(create_app(url)) as client_b:
        after = client_b.get(f'{base}/report', headers=headers).json()
    assert after['phase'] == before['phase']
    assert after['event_count'] == before['event_count']
    assert len(after['explanations']) == len(before['explanations'])
    assert after['explanations'][0]['text'] == before['explanations'][0]['text']
