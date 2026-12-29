"""Persist selectable post captions.

Revision ID: 0002_inspection_captions
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_inspection_captions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inspections", sa.Column("caption", sa.Text(), server_default="", nullable=False))


def downgrade() -> None:
    op.drop_column("inspections", "caption")
