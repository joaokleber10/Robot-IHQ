"""versão da sessão do usuário (sair do painel invalida o cookie)

Revision ID: c4d2e1b3a5f6
Revises: b3c1f0a2d9e4
Create Date: 2026-12-21 14:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c4d2e1b3a5f6'
down_revision: Union[str, Sequence[str], None] = 'b3c1f0a2d9e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('usuario') as t:
        t.add_column(sa.Column('sessao_versao', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    with op.batch_alter_table('usuario') as t:
        t.drop_column('sessao_versao')
