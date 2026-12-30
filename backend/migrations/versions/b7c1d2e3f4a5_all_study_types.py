"""all study types and data sources

Study type becomes free text (a key of app.studies.STUDY_TYPES) instead of a two-value enum,
and ideas record where their data comes from and what the researcher must provide.

Revision ID: b7c1d2e3f4a5
Revises: 36d6b37d33e6
"""
import sqlalchemy as sa
from alembic import op

revision = 'b7c1d2e3f4a5'
down_revision = '36d6b37d33e6'
branch_labels = None
depends_on = None

OLD = sa.Enum('original_article', 'meta_analysis', name='studytype')


def upgrade() -> None:
    for table in ('ideas', 'projects'):
        with op.batch_alter_table(table) as batch:
            batch.alter_column('study_type', existing_type=OLD, type_=sa.String(length=40), existing_nullable=False,
                               postgresql_using='study_type::text')
        # "Original article" was a catch-all; the design is now named, so old rows become "other".
        op.execute(f"UPDATE {table} SET study_type = 'other' WHERE study_type = 'original_article'")
    with op.batch_alter_table('ideas') as batch:
        batch.add_column(sa.Column('data_source', sa.String(length=30), nullable=False, server_default=''))
        batch.add_column(sa.Column('data_requirements', sa.Text(), nullable=False, server_default=''))
    OLD.drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    with op.batch_alter_table('ideas') as batch:
        batch.drop_column('data_requirements')
        batch.drop_column('data_source')
    OLD.create(op.get_bind(), checkfirst=True)
    for table in ('ideas', 'projects'):
        op.execute(f"UPDATE {table} SET study_type = 'original_article' WHERE study_type <> 'meta_analysis'")
        with op.batch_alter_table(table) as batch:
            batch.alter_column('study_type', existing_type=sa.String(length=40), type_=OLD, existing_nullable=False,
                               postgresql_using='study_type::studytype')
