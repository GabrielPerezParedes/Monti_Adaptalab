"""Teacher / student classroom scope helpers."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import Attempt, Enrollment, Lab, TeacherSubjectAssignment, User


def teacher_subject_ids(db: Session, user: User) -> list[str]:
    if user.role == 'admin':
        return []
    rows = db.scalars(
        select(TeacherSubjectAssignment.subject_id).where(
            TeacherSubjectAssignment.teacher_user_id == user.id
        )
    )
    return list(rows)


def resolve_teacher_subject(db: Session, user: User, subject_id: str | None) -> str | None:
    if user.role == 'admin':
        return subject_id
    allowed = teacher_subject_ids(db, user)
    if subject_id:
        if allowed and subject_id not in allowed:
            raise HTTPException(403, 'No tienes acceso a esta asignatura.')
        return subject_id
    return allowed[0] if allowed else None


def require_teacher_subject(db: Session, user: User, subject_id: str | None) -> None:
    if user.role == 'admin':
        return
    allowed = teacher_subject_ids(db, user)
    if not subject_id:
        return
    if allowed and subject_id not in allowed:
        raise HTTPException(403, 'No tienes acceso a esta asignatura.')


def assert_teacher_can_access_lab(db: Session, user: User, lab: Lab) -> None:
    if user.role == 'admin':
        return
    require_teacher_subject(db, user, lab.subject_id)


def attempts_in_teacher_scope(db: Session, user: User, lab: Lab) -> list[Attempt]:
    """Attempts on a lab the teacher may review (lab already in subject scope)."""
    assert_teacher_can_access_lab(db, user, lab)
    rows = list(db.scalars(select(Attempt).where(Attempt.lab_id == lab.id)))
    if user.role == 'admin':
        return rows
    allowed = set(teacher_subject_ids(db, user))
    if not allowed:
        return rows
    filtered: list[Attempt] = []
    for attempt in rows:
        if attempt.enrollment_id:
            enrollment = db.get(Enrollment, attempt.enrollment_id)
            if enrollment and enrollment.subject_id not in allowed:
                continue
        elif lab.subject_id and lab.subject_id not in allowed:
            continue
        filtered.append(attempt)
    return filtered


def student_enrollment_ids(db: Session, user: User) -> list[str]:
    rows = db.scalars(
        select(Enrollment.id).where(
            Enrollment.student_user_id == user.id,
            Enrollment.is_active.is_(True),
        )
    )
    return list(rows)


def build_scope(db: Session, user: User) -> dict:
    if user.role == 'teacher':
        return {'subject_ids': teacher_subject_ids(db, user), 'enrollment_ids': []}
    if user.role == 'student':
        return {'subject_ids': [], 'enrollment_ids': student_enrollment_ids(db, user)}
    return {'subject_ids': [], 'enrollment_ids': []}
