"""evidence reports and whole-literature gap checks

Gaps record the search of all earlier work and the resulting evidence report; articles found by
that search are marked as background, apart from the month's new publications.

Revision ID: c8d2e3f4a5b6
Revises: b7c1d2e3f4a5
"""
import sqlalchemy as sa
from alembic import op

revision = 'c8d2e3f4a5b6'
down_revision = 'b7c1d2e3f4a5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('gaps') as batch:
        batch.add_column(sa.Column('literature_query', sa.Text(), nullable=False, server_default=''))
        batch.add_column(sa.Column('report', sa.JSON(), nullable=False, server_default='{}'))
    with op.batch_alter_table('articles') as batch:
        batch.add_column(sa.Column('background', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('articles') as batch:
        batch.drop_column('background')
    with op.batch_alter_table('gaps') as batch:
        batch.drop_column('report')
        batch.drop_column('literature_query')
