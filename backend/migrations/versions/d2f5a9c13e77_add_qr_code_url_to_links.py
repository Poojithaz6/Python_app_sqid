"""add qr_code_url to links

Revision ID: d2f5a9c13e77
Revises: c81d0f6a4b21
"""
from alembic import op
import sqlalchemy as sa

revision = "d2f5a9c13e77"
down_revision = "c81d0f6a4b21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("links", sa.Column("qr_code_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("links", "qr_code_url")

