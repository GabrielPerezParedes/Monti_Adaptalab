"""US2: ScoreSnapshot on emit; ReviewRecord requires reason; history intact."""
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
    with TestClient(create_app(f'sqlite:///{tmp_path / "audit.sqlite3"}')) as c:
        yield c


def _event(kind, **kwargs):
    return {'id': str(uuid4()), 'kind': kind, **kwargs}


def _submit_scored(client: TestClient):
    lab = client.post('/api/teacher/labs', headers=TEACHER, json={'seed': 42, 'difficulty': 'basic'}).json()
    client.post(f"/api/teacher/labs/{lab['id']}/publish", headers=TEACHER)
    join = client.post(f"/api/labs/{lab['id']}/join", json={'alias': 'Audit'}).json()
    headers = {'X-Attempt-Token': join['token']}
    base = f"/api/attempts/{join['id']}"
    client.post(f'{base}/evaluate', headers=headers)
    witness = generate(LabRequest(seed=42, difficulty='basic'))['private']['witness']
    run = str(uuid4())
    expected = solve(LaunchState(**witness))
    client.post(
        f'{base}/events',
        headers=headers,
        json={
            'events': [
                _event('control', control='angle_deg', value=45),
                _event('launch', run_id=run, state=witness),
                _event('landed', run_id=run, observed_range_m=expected['range_m']),
            ]
        },
    )
    client.post(
        f'{base}/explanations',
        headers=headers,
        json={
            'text': (
                'Ajusté el ángulo cerca de 45° porque el alcance horizontal depende '
                'de la rapidez y del tiempo de vuelo con g = 10.'
            )
        },
    )
    scored = client.post(f'{base}/submit', headers=headers, json={'run_id': run})
    assert scored.status_code == 200, scored.text
    return lab, join, headers, scored.json()


def test_review_requires_reason_and_keeps_history(client):
    _, join, headers, scored = _submit_scored(client)
    assert scored['status'] == 'scored'
    assert len(scored['score_history']) == 1
    assert scored['score_history'][0]['source'] == 'monti_emit'

    missing = client.post(
        f"/api/teacher/attempts/{join['id']}/review",
        headers=TEACHER,
        json={'procedure': 18, 'comprehension': 14},
    )
    assert missing.status_code == 422

    empty = client.post(
        f"/api/teacher/attempts/{join['id']}/review",
        headers=TEACHER,
        json={'procedure': 18, 'comprehension': 14, 'reason': ''},
    )
    assert empty.status_code == 422

    ok = client.post(
        f"/api/teacher/attempts/{join['id']}/review",
        headers=TEACHER,
        json={'procedure': 17, 'comprehension': 13, 'reason': 'Buen razonamiento con evidencia.'},
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert len(body['review_history']) == 1
    assert body['review_history'][0]['reason'] == 'Buen razonamiento con evidencia.'
    assert len(body['score_history']) == 1  # prior emit intact

    # New evidence after score → pending; history preserved
    client.post(
        f"/api/attempts/{join['id']}/explanations",
        headers=headers,
        json={'text': 'Añado otra explicación tras la entrega.'},
    )
    after = client.get(f"/api/attempts/{join['id']}/report", headers=headers).json()
    assert after['status'] == 'pending'
    assert len(after['score_history']) == 1
    assert len(after['review_history']) == 1
