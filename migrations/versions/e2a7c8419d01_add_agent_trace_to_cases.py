"""add agent_trace to cases

Revision ID: e2a7c8419d01
Revises: d1d991c3c4b9
Create Date: 2026-12-14 20:15:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e2a7c8419d01'
down_revision = 'd1d991c3c4b9'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.add_column(sa.Column('agent_trace', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.drop_column('agent_trace')
