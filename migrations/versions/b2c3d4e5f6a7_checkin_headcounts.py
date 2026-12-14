"""Headcounts from Planning Center Check-Ins.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pco_headcounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_time_id", sa.String(30), nullable=False, unique=True),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("synced_at", sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table("pco_headcounts")
