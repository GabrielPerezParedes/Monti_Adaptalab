"""corpus works, fragments, versions, embeddings

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-05

SQLite: JSON vectors. PostgreSQL: same schema; pgvector extension best-effort.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, Sequence[str], None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        op.execute('CREATE EXTENSION IF NOT EXISTS vector')

    op.create_table(
        'works',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('citation', sa.String(length=500), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'corpus_fragments',
        sa.Column('id', sa.String(length=80), nullable=False),
        sa.Column('work_id', sa.String(length=64), nullable=False),
        sa.Column('section', sa.String(length=80), nullable=False),
        sa.Column('fragment_type', sa.String(length=20), nullable=False),
        sa.Column('current_version_id', sa.String(length=36), nullable=True),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['work_id'], ['works.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_corpus_fragments_work_id', 'corpus_fragments', ['work_id'])
    op.create_table(
        'fragment_versions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('fragment_id', sa.String(length=80), nullable=False),
        sa.Column('version', sa.String(length=40), nullable=False),
        sa.Column('printed_page', sa.String(length=20), nullable=False),
        sa.Column('pdf_page', sa.String(length=20), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('ocr_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by_user_id', sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(['fragment_id'], ['corpus_fragments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('fragment_id', 'version'),
    )
    op.create_index('ix_fragment_versions_fragment_id', 'fragment_versions', ['fragment_id'])
    op.create_table(
        'fragment_embeddings',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('version_id', sa.String(length=36), nullable=False),
        sa.Column('model', sa.String(length=80), nullable=False),
        sa.Column('dims', sa.Integer(), nullable=False),
        sa.Column('vector', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['version_id'], ['fragment_versions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_fragment_embeddings_version_id', 'fragment_embeddings', ['version_id'])


def downgrade() -> None:
    op.drop_index('ix_fragment_embeddings_version_id', table_name='fragment_embeddings')
    op.drop_table('fragment_embeddings')
    op.drop_index('ix_fragment_versions_fragment_id', table_name='fragment_versions')
    op.drop_table('fragment_versions')
    op.drop_index('ix_corpus_fragments_work_id', table_name='corpus_fragments')
    op.drop_table('corpus_fragments')
    op.drop_table('works')
