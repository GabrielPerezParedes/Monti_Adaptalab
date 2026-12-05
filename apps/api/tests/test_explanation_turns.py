"""US3: ordered ExplanationTurn; teacher sees; cross-student denied."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.main import create_app
from tests.conftest import auth_header

ADMIN = {'login': 'admin@turns.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "turns.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def _setup(client: TestClient):
    h = auth_header(client.post('/api/auth/login', json=ADMIN).json()['token'])
    grade = client.post('/api/admin/grades', headers=h, json={'name': '4T', 'sort_order': 1}).json()
    subject = client.post('/api/admin/subjects', headers=h, json={'name': 'Fisica-T'}).json()
    s1 = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'stu1@t.test', 'display_name': 'Stu1', 'role': 'student', 'password': 'password-stu-11'},
    ).json()
    s2 = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'stu2@t.test', 'display_name': 'Stu2', 'role': 'student', 'password': 'password-stu-22'},
    ).json()
    e1 = client.post(
        '/api/admin/enrollments',
        headers=h,
        json={'student_user_id': s1['id'], 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    e2 = client.post(
        '/api/admin/enrollments',
        headers=h,
        json={'student_user_id': s2['id'], 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    teacher = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'tea@t.test', 'display_name': 'Tea', 'role': 'teacher', 'password': 'password-tea-11'},
    ).json()
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': teacher['id'], 'subject_id': subject['id']},
    )
    th = auth_header(
        client.post('/api/auth/login', json={'login': 'tea@t.test', 'password': 'password-tea-11'}).json()['token']
    )
    lab = client.post(
        '/api/teacher/labs',
        headers=th,
        json={'difficulty': 'medium', 'seed': 3, 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    client.post(f"/api/teacher/labs/{lab['id']}/publish", headers=th)
    return lab, e1, e2, th


def test_two_turns_ordered_teacher_sees_peer_denied(client):
    lab, e1, e2, th = _setup(client)
    a = client.post('/api/auth/login', json={'login': 'stu1@t.test', 'password': 'password-stu-11'}).json()
    b = client.post('/api/auth/login', json={'login': 'stu2@t.test', 'password': 'password-stu-22'}).json()
    join = client.post(
        f"/api/labs/{lab['id']}/join",
        headers=auth_header(a['token']),
        json={'enrollment_id': e1['id']},
    ).json()
    headers = {**auth_header(a['token']), 'X-Attempt-Token': join['token']}
    base = f"/api/attempts/{join['id']}"
    r1 = client.post(f'{base}/explanations', headers=headers, json={'text': 'Turno uno del estudiante.'})
    r2 = client.post(f'{base}/explanations', headers=headers, json={'text': 'Turno dos del estudiante.'})
    assert r1.status_code == 200 and r1.json()['seq'] == 1
    assert r2.status_code == 200 and r2.json()['seq'] == 2
    report = client.get(f'{base}/report', headers=headers).json()
    assert [t['seq'] for t in report['turns']] == [1, 2]
    assert report['turns'][0]['text'].startswith('Turno uno')
    assert report['turns'][1]['text'].startswith('Turno dos')

    results = client.get(f"/api/teacher/labs/{lab['id']}/results", headers=th)
    assert results.status_code == 200
    mine = next(row for row in results.json() if row['id'] == join['id'])
    assert len(mine['turns']) == 2
    assert mine['turns'][0]['text'].startswith('Turno uno')

    join_b = client.post(
        f"/api/labs/{lab['id']}/join",
        headers=auth_header(b['token']),
        json={'enrollment_id': e2['id']},
    ).json()
    cross = client.get(
        f'{base}/report',
        headers={**auth_header(b['token']), 'X-Attempt-Token': join['token']},
    )
    assert cross.status_code == 403
    # Peer token cannot open A's attempt
    cross2 = client.get(
        f'{base}/report',
        headers={**auth_header(b['token']), 'X-Attempt-Token': join_b['token']},
    )
    # Wrong attempt id with B's own token → 403
    assert cross2.status_code == 403
