"""Track worker attempts for stale-job recovery.

Revision ID: 0006_job_attempts
Revises: 0005_production_hardening
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_job_attempts"
down_revision = "0005_production_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("download_jobs", sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("download_jobs", "attempt_count")
