"""add approval chain columns

Revision ID: 0003
Revises: 0002
Create Date: 2024-11-17 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("approvers", sa.Column("next_approver_id", UUID(as_uuid=True), sa.ForeignKey("approvers.id", ondelete="SET NULL"), nullable=True))
    op.add_column("approvers", sa.Column("priority", sa.Integer(), nullable=False, server_default="1"))


def downgrade() -> None:
    op.drop_column("approvers", "priority")
    op.drop_column("approvers", "next_approver_id")
