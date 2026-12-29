"""Add administrator roles and credit adjustment notes.

Revision ID: 0003_admin_dashboard
Revises: 0002_inspection_captions
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_admin_dashboard"
down_revision = "0002_inspection_captions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_superuser", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("credit_ledger", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("credit_ledger", "note")
    op.drop_column("users", "is_superuser")
