"""Teacher scope isolation across subjects; admin roster intact."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.main import create_app
from tests.conftest import auth_header


ADMIN = {'login': 'admin@tea.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "iso_teacher.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def admin_headers(client: TestClient) -> dict:
    r = client.post('/api/auth/login', json=ADMIN)
    assert r.status_code == 200
    return auth_header(r.json()['token'])


def test_teachers_do_not_see_other_subject_labs(client):
    h = admin_headers(client)
    g = client.post('/api/admin/grades', headers=h, json={'name': '4B', 'sort_order': 1}).json()
    fisica = client.post('/api/admin/subjects', headers=h, json={'name': 'Fisica'}).json()
    quimica = client.post('/api/admin/subjects', headers=h, json={'name': 'Quimica'}).json()
    t_fis = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'fis@school.test', 'display_name': 'Fis', 'role': 'teacher', 'password': 'password-tea-fis'},
    ).json()
    t_qui = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'qui@school.test', 'display_name': 'Qui', 'role': 'teacher', 'password': 'password-tea-qui'},
    ).json()
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': t_fis['id'], 'subject_id': fisica['id']},
    )
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': t_qui['id'], 'subject_id': quimica['id']},
    )
    hf = auth_header(
        client.post('/api/auth/login', json={'login': 'fis@school.test', 'password': 'password-tea-fis'}).json()['token']
    )
    hq = auth_header(
        client.post('/api/auth/login', json={'login': 'qui@school.test', 'password': 'password-tea-qui'}).json()['token']
    )
    lab_f = client.post(
        '/api/teacher/labs',
        headers=hf,
        json={'course': '4B', 'difficulty': 'medium', 'seed': 3, 'grade_id': g['id'], 'subject_id': fisica['id']},
    )
    assert lab_f.status_code == 201, lab_f.text
    lab_q = client.post(
        '/api/teacher/labs',
        headers=hq,
        json={'course': '4B', 'difficulty': 'medium', 'seed': 4, 'grade_id': g['id'], 'subject_id': quimica['id']},
    )
    assert lab_q.status_code == 201, lab_q.text

    list_f = client.get('/api/teacher/labs', headers=hf).json()
    list_q = client.get('/api/teacher/labs', headers=hq).json()
    ids_f = {row['id'] for row in list_f}
    ids_q = {row['id'] for row in list_q}
    assert lab_f.json()['id'] in ids_f
    assert lab_q.json()['id'] not in ids_f
    assert lab_q.json()['id'] in ids_q
    assert lab_f.json()['id'] not in ids_q

    # Teacher F cannot publish Q's lab
    deny = client.post(f"/api/teacher/labs/{lab_q.json()['id']}/publish", headers=hf)
    assert deny.status_code == 403


def test_admin_roster_still_works(client):
    h = admin_headers(client)
    row = client.post(
        '/api/admin/roster',
        headers=h,
        json={'email': 'piloto@montessorisucre.edu.bo', 'role': 'student', 'active': True},
    )
    assert row.status_code == 201, row.text
    listed = client.get('/api/admin/roster', headers=h)
    assert listed.status_code == 200
    assert any(r['email'] == 'piloto@montessorisucre.edu.bo' for r in listed.json())
