"""transferencia confirmada: um token por confirmacao, unico no banco

A transferencia pendente mora no cookie de sessao. Tirar ela de la depois de
efetivar so barra o clique SEGUINTE: dois toques rapidos em Confirmar saem com
o mesmo cookie e cada um transferia. Esta tabela guarda o token da tela de
confirmacao, gravado na mesma transacao do mover(); o segundo envio bate no
indice unico e nao move nada.

Revision ID: 9d4b2e7f1c38
Revises: a7c3e94d2f61
"""

import sqlalchemy as sa
from alembic import op

revision = "9d4b2e7f1c38"
down_revision = "a7c3e94d2f61"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "transferencia_confirmada",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("transacao_id", sa.Integer(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["transacao_id"], ["transacao.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token"),
    )
    with op.batch_alter_table("transferencia_confirmada") as lote:
        lote.create_index("ix_transferencia_confirmada_usuario_id", ["usuario_id"])


def downgrade():
    op.drop_table("transferencia_confirmada")
