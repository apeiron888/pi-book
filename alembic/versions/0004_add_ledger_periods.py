"""add ledger period columns

Revision ID: 0004
Revises: 0003
Create Date: 2024-11-18 09:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("ledger_entries", sa.Column("period_id", sa.Integer(), nullable=True))
    op.add_column("ledger_periods", sa.Column("is_closed", sa.Boolean(), default=False))
    op.add_column("ledger_periods", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("ledger_periods", "closed_at")
    op.drop_column("ledger_periods", "is_closed")
    op.drop_column("ledger_entries", "period_id")
