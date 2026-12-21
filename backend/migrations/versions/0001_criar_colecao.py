"""Cria a coleção compartilhada do MVP."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    colecao = op.create_table(
        "colecao",
        sa.Column("id", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("nome", sa.Text, nullable=False),
        sa.Column("preferencias", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_colecao_unica"),
        sa.CheckConstraint("nome ~ '[^[:space:]]'", name="ck_colecao_nome_preenchido"),
    )
    op.bulk_insert(colecao, [{"id": 1, "nome": "Minha coleção"}])


def downgrade() -> None:
    op.drop_table("colecao")
