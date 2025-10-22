"""make user name/email nullable

Revision ID: make_nullable_user_fields
Revises: 0c24eb747539
Create Date: 2025-10-19

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers
revision: str = 'make_nullable_user_fields'
down_revision: Union[str, Sequence[str], None] = '9331419e32d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column('users', 'first_name', existing_type=sa.String(length=64), nullable=True)
    op.alter_column('users', 'last_name', existing_type=sa.String(length=64), nullable=True)
    op.alter_column('users', 'email', existing_type=sa.String(length=120), nullable=True)


def downgrade() -> None:
    op.alter_column('users', 'email', existing_type=sa.String(length=120), nullable=False)
    op.alter_column('users', 'last_name', existing_type=sa.String(length=64), nullable=False)
    op.alter_column('users', 'first_name', existing_type=sa.String(length=64), nullable=False)

