"""add qr metadata and rate limits

Revision ID: e4b7c2d91f03
Revises: d2f5a9c13e77
Create Date: 2026-12-15 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4b7c2d91f03"
down_revision: Union[str, Sequence[str], None] = "d2f5a9c13e77"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add link metadata/QR object keys and the rate_limits table."""
    op.add_column("links", sa.Column("title", sa.String(length=200), nullable=True))
    op.add_column("links", sa.Column("tags", sa.Text(), nullable=True))
    op.add_column("links", sa.Column("qr_object_key", sa.String(length=255), nullable=True))
    op.add_column("links", sa.Column("qr_svg_object_key", sa.String(length=255), nullable=True))
    op.add_column("links", sa.Column("qr_generated_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False, server_default="1"),
        sa.PrimaryKeyConstraint("key", "window_start"),
    )
    op.create_index("ix_rate_limits_window_start", "rate_limits", ["window_start"], unique=False)


def downgrade() -> None:
    """Revert link metadata/QR object keys and drop rate_limits."""
    op.drop_index("ix_rate_limits_window_start", table_name="rate_limits")
    op.drop_table("rate_limits")

    op.drop_column("links", "qr_generated_at")
    op.drop_column("links", "qr_svg_object_key")
    op.drop_column("links", "qr_object_key")
    op.drop_column("links", "tags")
    op.drop_column("links", "title")
