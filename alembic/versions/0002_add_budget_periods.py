"""add budget period columns

Revision ID: 0002
Revises: 0001
Create Date: 2024-11-17 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("budgets", sa.Column("period_start", sa.Date(), nullable=False, server_default="2024-01-01"))
    op.add_column("budgets", sa.Column("period_end", sa.Date(), nullable=False, server_default="2024-12-31"))
    op.alter_column("budgets", "period_start", server_default=None)
    op.alter_column("budgets", "period_end", server_default=None)


def downgrade() -> None:
    op.drop_column("budgets", "period_end")
    op.drop_column("budgets", "period_start")
