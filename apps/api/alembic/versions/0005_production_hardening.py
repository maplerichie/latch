"""Add production job and signup safeguards.

Revision ID: 0005_production_hardening
Revises: 0004_admin_operations
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_production_hardening"
down_revision = "0004_admin_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("download_jobs", sa.Column("estimated_bytes", sa.BigInteger(), server_default="0", nullable=False))
    op.add_column("download_jobs", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.add_column("download_jobs", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "captcha_solutions",
        sa.Column("payload_hash", sa.String(length=64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("captcha_solutions")
    op.drop_column("download_jobs", "heartbeat_at")
    op.drop_column("download_jobs", "duration_seconds")
    op.drop_column("download_jobs", "estimated_bytes")
