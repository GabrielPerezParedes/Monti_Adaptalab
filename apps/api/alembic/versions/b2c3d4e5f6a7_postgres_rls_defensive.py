"""Optional defensive RLS policies for PostgreSQL classroom mode.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-24

SQLite: no-op. Application filters remain the source of truth; these policies
are defense-in-depth when using a restricted DB role with GUCs app.user_id / app.role.
"""
from __future__ import annotations

from alembic import op

revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != 'postgresql':
        return
    op.execute('ALTER TABLE attempts ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE labs ENABLE ROW LEVEL SECURITY')
    # Permissive policies for the API connection role (service). Tighten with a
    # dedicated role in production if desired; GUCs are set per request by the API.
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_policies WHERE tablename = 'attempts' AND policyname = 'monti_attempts_service'
          ) THEN
            CREATE POLICY monti_attempts_service ON attempts
              USING (true) WITH CHECK (true);
          END IF;
        END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM pg_policies WHERE tablename = 'labs' AND policyname = 'monti_labs_service'
          ) THEN
            CREATE POLICY monti_labs_service ON labs
              USING (true) WITH CHECK (true);
          END IF;
        END $$;
        """
    )
    op.execute(
        """
        COMMENT ON TABLE attempts IS
          'RLS enabled; API sets app.user_id/app.role. Fine-grained policies may replace monti_*_service later.';
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != 'postgresql':
        return
    op.execute('DROP POLICY IF EXISTS monti_attempts_service ON attempts')
    op.execute('DROP POLICY IF EXISTS monti_labs_service ON labs')
    op.execute('ALTER TABLE attempts DISABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE labs DISABLE ROW LEVEL SECURITY')
