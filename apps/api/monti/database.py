"""MONTI persistence models (labs + school identity)."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    # Naive UTC: SQLite drops tzinfo on round-trip; keep comparisons consistent.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Lab(Base):
    __tablename__ = 'labs'
    id: Mapped[str] = mapped_column(String(12), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    grade_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('grades.id'), nullable=True)
    subject_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('subjects.id'), nullable=True)


class Attempt(Base):
    __tablename__ = 'attempts'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    lab_id: Mapped[str] = mapped_column(ForeignKey('labs.id'))
    alias: Mapped[str] = mapped_column(String(40))
    token_hash: Mapped[str] = mapped_column(String(64))
    phase: Mapped[str] = mapped_column(String(20), default='exploration')
    explanations: Mapped[list] = mapped_column(JSON, default=list)
    reviews: Mapped[list] = mapped_column(JSON, default=list)
    final_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    score_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # scored | pending
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)
    enrollment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('enrollments.id'), nullable=True)


class Run(Base):
    __tablename__ = 'runs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'))
    initial: Mapped[dict] = mapped_column(JSON)
    landed: Mapped[bool] = mapped_column(Boolean, default=False)
    invalid: Mapped[bool] = mapped_column(Boolean, default=False)
    abandoned: Mapped[bool] = mapped_column(Boolean, default=False)
    penalized: Mapped[bool] = mapped_column(Boolean, default=False)
    checked: Mapped[bool] = mapped_column(Boolean, default=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    phase: Mapped[str] = mapped_column(String(20))


class RecordedEvent(Base):
    __tablename__ = 'events'
    __table_args__ = (UniqueConstraint('attempt_id', 'event_id'),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'))
    event_id: Mapped[str] = mapped_column(String(36))
    data: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ExplanationTurn(Base):
    __tablename__ = 'explanation_turns'
    __table_args__ = (UniqueConstraint('attempt_id', 'seq'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(20))  # student | system
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ScoreSnapshot(Base):
    __tablename__ = 'score_snapshots'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'), index=True)
    procedure: Mapped[float | None] = mapped_column(Float, nullable=True)
    comprehension: Mapped[float | None] = mapped_column(Float, nullable=True)
    physical: Mapped[float | None] = mapped_column(Float, nullable=True)
    learning_evidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    total: Mapped[float | None] = mapped_column(Float, nullable=True)
    rubric_version: Mapped[str] = mapped_column(String(40))
    attempt_policy_version: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(20))  # monti_emit | recompute
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReviewRecord(Base):
    __tablename__ = 'review_records'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(ForeignKey('attempts.id', ondelete='CASCADE'), index=True)
    reviewer_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)
    reason: Mapped[str] = mapped_column(Text)
    scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evidence_refs: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    login: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))  # admin | teacher | student
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)
    google_sub: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)
    auth_provider: Mapped[str] = mapped_column(String(20), default='local')  # local | google
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PilotRoster(Base):
    """Allowlist for Google Workspace pilot (no passwords)."""

    __tablename__ = 'pilot_roster'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20))  # admin | teacher | student
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    grade_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('grades.id'), nullable=True)
    subject_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('subjects.id'), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuthSession(Base):
    __tablename__ = 'auth_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_hint: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AuthEvent(Base):
    __tablename__ = 'auth_events'
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)
    login_attempted: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_type: Mapped[str] = mapped_column(String(40))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class LoginThrottle(Base):
    __tablename__ = 'login_throttles'
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Grade(Base):
    __tablename__ = 'grades'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Subject(Base):
    __tablename__ = 'subjects'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class TeacherSubjectAssignment(Base):
    __tablename__ = 'teacher_subject_assignments'
    __table_args__ = (UniqueConstraint('teacher_user_id', 'subject_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    teacher_user_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    subject_id: Mapped[str] = mapped_column(String(36), ForeignKey('subjects.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Enrollment(Base):
    __tablename__ = 'enrollments'
    __table_args__ = (UniqueConstraint('student_user_id', 'grade_id', 'subject_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_user_id: Mapped[str] = mapped_column(String(36), ForeignKey('users.id'))
    grade_id: Mapped[str] = mapped_column(String(36), ForeignKey('grades.id'))
    subject_id: Mapped[str] = mapped_column(String(36), ForeignKey('subjects.id'))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Work(Base):
    """Bibliographic work (e.g. RACSO 2009 ch. 8)."""

    __tablename__ = 'works'
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    citation: Mapped[str] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CorpusFragment(Base):
    __tablename__ = 'corpus_fragments'
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    work_id: Mapped[str] = mapped_column(String(64), ForeignKey('works.id'), index=True)
    section: Mapped[str] = mapped_column(String(80))
    fragment_type: Mapped[str] = mapped_column(String(20))  # theory | problem | resolution
    current_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class FragmentVersion(Base):
    __tablename__ = 'fragment_versions'
    __table_args__ = (UniqueConstraint('fragment_id', 'version'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    fragment_id: Mapped[str] = mapped_column(String(80), ForeignKey('corpus_fragments.id', ondelete='CASCADE'), index=True)
    version: Mapped[str] = mapped_column(String(40))
    printed_page: Mapped[str] = mapped_column(String(20))
    pdf_page: Mapped[str] = mapped_column(String(20))
    body: Mapped[str] = mapped_column(Text)
    ocr_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey('users.id'), nullable=True)


class FragmentEmbedding(Base):
    __tablename__ = 'fragment_embeddings'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    version_id: Mapped[str] = mapped_column(String(36), ForeignKey('fragment_versions.id', ondelete='CASCADE'), index=True)
    model: Mapped[str] = mapped_column(String(80))
    dims: Mapped[int] = mapped_column(Integer)
    vector: Mapped[list] = mapped_column(JSON)  # float[]; pgvector optional later
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


def connect(url=None, *, verify: bool = True):
    from .storage import database_url, is_postgresql

    url = database_url(url)
    options = {'connect_args': {'check_same_thread': False}} if url.startswith('sqlite') else {}
    engine = create_engine(url, **options)
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def sqlite_pragmas(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    if verify and is_postgresql(url):
        try:
            from sqlalchemy import text

            with engine.connect() as conn:
                conn.execute(text('SELECT 1'))
        except Exception as exc:  # noqa: BLE001 — surface any driver/network failure
            raise RuntimeError(
                'No se pudo conectar a PostgreSQL (MONTI_DATABASE_URL). '
                'Revisa la URL, red y credenciales; el API no arranca en silencio sin base de aula.'
            ) from exc
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
