"""jogo justo: segredo com hash antes, semente da pessoa e nonce na rodada

`segredo_da_vez` guarda o segredo ja prometido (o hash dele esta na tela) para
a proxima rodada de cada pessoa. As rodadas ganham as tres entradas do
sorteio, e a rodada compartilhada do crash ganha o segredo dela.

Tudo nasce nulo nas linhas que ja existem: o sorteio delas nao saiu de um
segredo guardado, e inventar um agora seria fabricar prova.

So acrescenta coluna e tabela: nenhuma tabela e recriada no upgrade.

Revision ID: b8e4d1a90c57
Revises: 9d4b2e7f1c38
"""

import sqlalchemy as sa
from alembic import op

revision = "b8e4d1a90c57"
down_revision = "9d4b2e7f1c38"
branch_labels = None
depends_on = None

RODADAS = ("rodada_mines", "rodada_torre", "rodada_dados")


def upgrade():
    op.create_table(
        "segredo_da_vez",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("jogador_id", sa.Integer(), nullable=False),
        sa.Column("segredo", sa.String(length=64), nullable=False),
        sa.Column("nonce", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["jogador_id"], ["usuario.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("jogador_id"),
    )
    for tabela in RODADAS:
        op.add_column(tabela, sa.Column("segredo", sa.String(length=64)))
        op.add_column(tabela, sa.Column("semente", sa.String(length=64)))
        op.add_column(tabela, sa.Column("nonce", sa.Integer()))
    op.add_column(
        "rodada_crash_compartilhada", sa.Column("segredo", sa.String(length=64))
    )


def downgrade():
    with op.batch_alter_table("rodada_crash_compartilhada") as lote:
        lote.drop_column("segredo")
    for tabela in RODADAS:
        with op.batch_alter_table(tabela) as lote:
            lote.drop_column("nonce")
            lote.drop_column("semente")
            lote.drop_column("segredo")
    op.drop_table("segredo_da_vez")
