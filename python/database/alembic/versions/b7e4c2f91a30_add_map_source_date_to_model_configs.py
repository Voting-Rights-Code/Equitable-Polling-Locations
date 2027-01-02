"""add map_source_date to model_configs

Revision ID: b7e4c2f91a30
Revises: 051f20a2dd9c
Create Date: 2026-12-28 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7e4c2f91a30'
down_revision: Union[str, None] = '051f20a2dd9c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('model_configs', sa.Column('map_source_date', sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column('model_configs', 'map_source_date')
