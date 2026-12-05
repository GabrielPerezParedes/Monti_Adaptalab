"""US4: admin DELETE attempt cascade → subsequent get 404/403."""
from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.generation import generate
from monti.main import create_app
from monti.physics import solve
from monti.schemas import LabRequest, LaunchState
from tests.conftest import auth_header

ADMIN = {'login': 'admin@del.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "delete.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def test_admin_delete_attempt_not_recoverable(client):
    h = auth_header(client.post('/api/auth/login', json=ADMIN).json()['token'])
    grade = client.post('/api/admin/grades', headers=h, json={'name': '4D', 'sort_order': 1}).json()
    subject = client.post('/api/admin/subjects', headers=h, json={'name': 'Fisica-D'}).json()
    student = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'del@s.test', 'display_name': 'Del', 'role': 'student', 'password': 'password-stu-11'},
    ).json()
    enr = client.post(
        '/api/admin/enrollments',
        headers=h,
        json={'student_user_id': student['id'], 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    teacher = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'tdel@s.test', 'display_name': 'TDel', 'role': 'teacher', 'password': 'password-tea-11'},
    ).json()
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': teacher['id'], 'subject_id': subject['id']},
    )
    th = auth_header(
        client.post('/api/auth/login', json={'login': 'tdel@s.test', 'password': 'password-tea-11'}).json()['token']
    )
    lab = client.post(
        '/api/teacher/labs',
        headers=th,
        json={'difficulty': 'basic', 'seed': 42, 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    client.post(f"/api/teacher/labs/{lab['id']}/publish", headers=th)
    st = client.post('/api/auth/login', json={'login': 'del@s.test', 'password': 'password-stu-11'}).json()
    join = client.post(
        f"/api/labs/{lab['id']}/join",
        headers=auth_header(st['token']),
        json={'enrollment_id': enr['id']},
    ).json()
    headers = {**auth_header(st['token']), 'X-Attempt-Token': join['token']}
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
                {'id': str(uuid4()), 'kind': 'launch', 'run_id': run, 'state': witness},
                {'id': str(uuid4()), 'kind': 'landed', 'run_id': run, 'observed_range_m': expected['range_m']},
            ]
        },
    )
    client.post(f'{base}/explanations', headers=headers, json={'text': 'Explicación de prueba a borrar.'})
    client.post(f'{base}/submit', headers=headers, json={'run_id': run})
    assert client.get(f'{base}/report', headers=headers).status_code == 200

    deleted = client.delete(f"/api/admin/attempts/{join['id']}", headers=h)
    assert deleted.status_code == 204
    assert client.get(f'{base}/report', headers=headers).status_code == 403
    assert client.delete(f"/api/admin/attempts/{join['id']}", headers=h).status_code == 404
    # Lab remains
    assert client.get(f"/api/labs/{lab['id']}").status_code == 200
