"""explanation turns, score snapshots, review records + attempt score_status

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-05

Backfill best-effort from attempts.explanations / attempts.reviews JSON.
Compatible with SQLite and PostgreSQL.
"""
from __future__ import annotations

import json
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'explanation_turns',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('attempt_id', sa.String(length=36), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('attempt_id', 'seq'),
    )
    op.create_index('ix_explanation_turns_attempt_id', 'explanation_turns', ['attempt_id'])

    op.create_table(
        'score_snapshots',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('attempt_id', sa.String(length=36), nullable=False),
        sa.Column('procedure', sa.Float(), nullable=True),
        sa.Column('comprehension', sa.Float(), nullable=True),
        sa.Column('physical', sa.Float(), nullable=True),
        sa.Column('learning_evidence', sa.Float(), nullable=True),
        sa.Column('total', sa.Float(), nullable=True),
        sa.Column('rubric_version', sa.String(length=40), nullable=False),
        sa.Column('attempt_policy_version', sa.String(length=40), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_score_snapshots_attempt_id', 'score_snapshots', ['attempt_id'])

    op.create_table(
        'review_records',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('attempt_id', sa.String(length=36), nullable=False),
        sa.Column('reviewer_user_id', sa.String(length=36), nullable=True),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('scores', sa.JSON(), nullable=True),
        sa.Column('evidence_refs', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reviewer_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_review_records_attempt_id', 'review_records', ['attempt_id'])

    with op.batch_alter_table('attempts') as batch:
        batch.add_column(sa.Column('score_status', sa.String(length=20), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text('SELECT id, explanations, reviews FROM attempts')).fetchall()
    for row in rows:
        attempt_id = row[0]
        explanations = row[1]
        reviews = row[2]
        if isinstance(explanations, str):
            try:
                explanations = json.loads(explanations)
            except json.JSONDecodeError:
                explanations = []
        if isinstance(reviews, str):
            try:
                reviews = json.loads(reviews)
            except json.JSONDecodeError:
                reviews = []
        explanations = explanations or []
        reviews = reviews or []
        for seq, item in enumerate(explanations, start=1):
            if not isinstance(item, dict):
                continue
            text = str(item.get('text') or '').strip()
            if not text:
                continue
            created = item.get('received_at')
            conn.execute(
                sa.text(
                    'INSERT INTO explanation_turns (id, attempt_id, seq, role, text, created_at) '
                    'VALUES (:id, :attempt_id, :seq, :role, :text, COALESCE(:created_at, CURRENT_TIMESTAMP))'
                ),
                {
                    'id': str(uuid4()),
                    'attempt_id': attempt_id,
                    'seq': seq,
                    'role': 'student',
                    'text': text[:4000],
                    'created_at': created,
                },
            )
        for item in reviews:
            if not isinstance(item, dict):
                continue
            reason = str(item.get('reason') or '').strip()
            if not reason:
                continue
            created = item.get('reviewed_at')
            conn.execute(
                sa.text(
                    'INSERT INTO review_records '
                    '(id, attempt_id, reviewer_user_id, reason, scores, evidence_refs, created_at) '
                    'VALUES (:id, :attempt_id, NULL, :reason, NULL, NULL, '
                    'COALESCE(:created_at, CURRENT_TIMESTAMP))'
                ),
                {
                    'id': str(uuid4()),
                    'attempt_id': attempt_id,
                    'reason': reason[:1000],
                    'created_at': created,
                },
            )


def downgrade() -> None:
    with op.batch_alter_table('attempts') as batch:
        batch.drop_column('score_status')
    op.drop_index('ix_review_records_attempt_id', table_name='review_records')
    op.drop_table('review_records')
    op.drop_index('ix_score_snapshots_attempt_id', table_name='score_snapshots')
    op.drop_table('score_snapshots')
    op.drop_index('ix_explanation_turns_attempt_id', table_name='explanation_turns')
    op.drop_table('explanation_turns')
