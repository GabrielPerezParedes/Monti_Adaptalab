"""US3: students do not receive resolution bodies; teachers do."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.main import create_app
from tests.conftest import auth_header

ADMIN = {'login': 'admin@cacc.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "cacc.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def test_student_omits_resolution_teacher_sees(client):
    h = auth_header(client.post('/api/auth/login', json=ADMIN).json()['token'])
    assert client.post('/api/admin/corpus/seed', headers=h, json={}).status_code == 200
    teacher = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 't@cacc.test', 'display_name': 'Tea', 'role': 'teacher', 'password': 'password-tea-11'},
    ).json()
    student = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 's@cacc.test', 'display_name': 'Stu', 'role': 'student', 'password': 'password-stu-11'},
    ).json()
    assert teacher and student
    th = auth_header(
        client.post('/api/auth/login', json={'login': 't@cacc.test', 'password': 'password-tea-11'}).json()['token']
    )
    sh = auth_header(
        client.post('/api/auth/login', json={'login': 's@cacc.test', 'password': 'password-stu-11'}).json()['token']
    )
    q = {'q': 'guía docente 8.7 justificación componentes', 'limit': 10}
    as_teacher = client.post('/api/corpus/query', headers=th, json=q).json()
    as_student = client.post('/api/corpus/query', headers=sh, json=q).json()
    teacher_types = {r['fragment_type'] for r in as_teacher['results']}
    student_types = {r['fragment_type'] for r in as_student['results']}
    assert 'resolution' in teacher_types
    res = next(r for r in as_teacher['results'] if r['fragment_type'] == 'resolution')
    assert res['body'] and res['work_id'] and res['printed_page']
    assert 'resolution' not in student_types
