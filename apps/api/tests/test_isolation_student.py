"""Student isolation: no cross-attempt access; teacher APIs forbidden."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from monti.auth.seed import seed_admin
from monti.main import create_app
from tests.conftest import auth_header


ADMIN = {'login': 'admin@iso.local', 'password': 'password-admin-1'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('MONTI_FEATURE_SCHOOL_AUTH', 'true')
    monkeypatch.setenv('MONTI_ADMIN_LOGIN', ADMIN['login'])
    monkeypatch.setenv('MONTI_ADMIN_PASSWORD', ADMIN['password'])
    url = f'sqlite:///{tmp_path / "iso_student.sqlite3"}'
    assert seed_admin(url) == 0
    with TestClient(create_app(url)) as c:
        yield c


def admin_token(client: TestClient) -> str:
    r = client.post('/api/auth/login', json=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()['token']


def setup_lab_with_two_students(client: TestClient):
    h = auth_header(admin_token(client))
    grade = client.post('/api/admin/grades', headers=h, json={'name': '4B', 'sort_order': 1}).json()
    subject = client.post('/api/admin/subjects', headers=h, json={'name': 'Fisica'}).json()
    s1 = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'a@school.test', 'display_name': 'Alumno A', 'role': 'student', 'password': 'password-stu-aa'},
    ).json()
    s2 = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'b@school.test', 'display_name': 'Alumno B', 'role': 'student', 'password': 'password-stu-bb'},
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
        json={'login': 't@school.test', 'display_name': 'Docente', 'role': 'teacher', 'password': 'password-tea-11'},
    ).json()
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': teacher['id'], 'subject_id': subject['id']},
    )
    t_login = client.post('/api/auth/login', json={'login': 't@school.test', 'password': 'password-tea-11'})
    th = auth_header(t_login.json()['token'])
    lab = client.post(
        '/api/teacher/labs',
        headers=th,
        json={'course': '4B', 'difficulty': 'medium', 'seed': 7, 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    client.post(f"/api/teacher/labs/{lab['id']}/publish", headers=th)
    return lab, e1, e2


def test_student_cannot_call_teacher_labs(client):
    setup_lab_with_two_students(client)
    login = client.post('/api/auth/login', json={'login': 'a@school.test', 'password': 'password-stu-aa'})
    assert login.status_code == 200
    r = client.get('/api/teacher/labs', headers=auth_header(login.json()['token']))
    assert r.status_code == 403


def test_students_cannot_cross_read_attempts(client):
    lab, e1, e2 = setup_lab_with_two_students(client)
    a = client.post('/api/auth/login', json={'login': 'a@school.test', 'password': 'password-stu-aa'}).json()
    b = client.post('/api/auth/login', json={'login': 'b@school.test', 'password': 'password-stu-bb'}).json()
    join_a = client.post(
        f"/api/labs/{lab['id']}/join",
        headers=auth_header(a['token']),
        json={'enrollment_id': e1['id']},
    )
    assert join_a.status_code == 201, join_a.text
    attempt_a = join_a.json()
    join_b = client.post(
        f"/api/labs/{lab['id']}/join",
        headers=auth_header(b['token']),
        json={'enrollment_id': e2['id']},
    )
    assert join_b.status_code == 201, join_b.text

    # B's bearer + A's attempt token → denied
    cross = client.get(
        f"/api/attempts/{attempt_a['id']}/report",
        headers={
            **auth_header(b['token']),
            'X-Attempt-Token': attempt_a['token'],
        },
    )
    assert cross.status_code == 403

    # Wrong attempt token alone → denied
    bad = client.get(
        f"/api/attempts/{attempt_a['id']}/report",
        headers={'X-Attempt-Token': join_b.json()['token']},
    )
    assert bad.status_code == 403

    ok = client.get(
        f"/api/attempts/{attempt_a['id']}/report",
        headers={**auth_header(a['token']), 'X-Attempt-Token': attempt_a['token']},
    )
    assert ok.status_code == 200


def test_unpublished_lab_denied_for_join(client):
    h = auth_header(admin_token(client))
    grade = client.post('/api/admin/grades', headers=h, json={'name': '4C', 'sort_order': 2}).json()
    subject = client.post('/api/admin/subjects', headers=h, json={'name': 'Fisica2'}).json()
    stu = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 'c@school.test', 'display_name': 'C', 'role': 'student', 'password': 'password-stu-cc'},
    ).json()
    enr = client.post(
        '/api/admin/enrollments',
        headers=h,
        json={'student_user_id': stu['id'], 'grade_id': grade['id'], 'subject_id': subject['id']},
    ).json()
    teacher = client.post(
        '/api/admin/users',
        headers=h,
        json={'login': 't2@school.test', 'display_name': 'T2', 'role': 'teacher', 'password': 'password-tea-22'},
    ).json()
    client.post(
        '/api/admin/teacher-assignments',
        headers=h,
        json={'teacher_user_id': teacher['id'], 'subject_id': subject['id']},
    )
    th = auth_header(
        client.post('/api/auth/login', json={'login': 't2@school.test', 'password': 'password-tea-22'}).json()['token']
    )
    lab_resp = client.post(
        '/api/teacher/labs',
        headers=th,
        json={'course': '4C', 'difficulty': 'medium', 'seed': 1, 'grade_id': grade['id'], 'subject_id': subject['id']},
    )
    assert lab_resp.status_code == 201, lab_resp.text
    lab = lab_resp.json()
    # not published
    st = auth_header(
        client.post('/api/auth/login', json={'login': 'c@school.test', 'password': 'password-stu-cc'}).json()['token']
    )
    join = client.post(f"/api/labs/{lab['id']}/join", headers=st, json={'enrollment_id': enr['id']})
    assert join.status_code == 409
