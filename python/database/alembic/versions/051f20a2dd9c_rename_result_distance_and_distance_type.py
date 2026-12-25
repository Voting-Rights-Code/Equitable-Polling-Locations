"""rename results.distance_m to distance, and source to distance_type in the four result tables

Revision ID: 051f20a2dd9c
Revises: d1f2a3b4c5d6
Create Date: 2026-12-25 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '051f20a2dd9c'
down_revision: Union[str, None] = 'd1f2a3b4c5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    config = op.get_context().config
    db_dataset = config.get_main_option('DB_DATASET')

    # One statement per column: migration_schema_validator reads only the
    # first RENAME COLUMN in each op.execute call.
    op.execute(
        f'ALTER TABLE `{db_dataset}.results` '
        f'RENAME COLUMN `distance_m` TO `distance`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.results` '
        f'RENAME COLUMN `source` TO `distance_type`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.edes` '
        f'RENAME COLUMN `source` TO `distance_type`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.precinct_distances` '
        f'RENAME COLUMN `source` TO `distance_type`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.residence_distances` '
        f'RENAME COLUMN `source` TO `distance_type`'
    )


def downgrade() -> None:
    config = op.get_context().config
    db_dataset = config.get_main_option('DB_DATASET')

    op.execute(
        f'ALTER TABLE `{db_dataset}.residence_distances` '
        f'RENAME COLUMN `distance_type` TO `source`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.precinct_distances` '
        f'RENAME COLUMN `distance_type` TO `source`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.edes` '
        f'RENAME COLUMN `distance_type` TO `source`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.results` '
        f'RENAME COLUMN `distance_type` TO `source`'
    )
    op.execute(
        f'ALTER TABLE `{db_dataset}.results` '
        f'RENAME COLUMN `distance` TO `distance_m`'
    )
