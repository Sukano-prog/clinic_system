"""add paid_at to invoices

Revision ID: 1e2261d0c0bc
Revises: 
Create Date: 2026-12-07 17:29:35.184650

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '1e2261d0c0bc'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add paid_at column to invoices."""
    op.add_column('invoices', sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Remove paid_at column from invoices."""
    op.drop_column('invoices', 'paid_at')
