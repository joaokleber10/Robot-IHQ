"""login do apLIS no painel e na execução

Revision ID: b3c1f0a2d9e4
Revises: 79b2a09968b8
Create Date: 2026-12-18 17:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b3c1f0a2d9e4'
down_revision: Union[str, Sequence[str], None] = '79b2a09968b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('execucao') as t:
        t.add_column(sa.Column('aplis_usuario', sa.String(), nullable=True))
        t.add_column(sa.Column('aplis_credencial', sa.String(), nullable=True))
    with op.batch_alter_table('usuario') as t:
        t.add_column(sa.Column('origem', sa.String(), nullable=False, server_default='local'))


def downgrade() -> None:
    with op.batch_alter_table('usuario') as t:
        t.drop_column('origem')
    with op.batch_alter_table('execucao') as t:
        t.drop_column('aplis_credencial')
        t.drop_column('aplis_usuario')
