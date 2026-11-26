"""brief_versions

Revision ID: s0004
Revises: s0003
Create Date: 2026-11-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "s0004"
down_revision = "s0003"
branch_labels = None
depends_on = None

S = "app"


def upgrade() -> None:
    op.create_table(
        "brief_versions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("brand_id", UUID(as_uuid=True), sa.ForeignKey(f"{S}.brands.id"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("fields", JSONB, nullable=False),
        sa.Column("source", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("brand_id", "version", name="uq_brief_versions_brand_version"),
        schema=S,
    )


def downgrade() -> None:
    op.drop_table("brief_versions", schema=S)
