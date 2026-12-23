"""criar catalogo piloto

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22 16:30:14.554785

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "serie",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("nome_en", sa.Text()),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("nome ~ '[^[:space:]]'", name="ck_serie_nome_preenchido"),
    )

    op.create_table(
        "expansao",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("serie_id", sa.BigInteger(), sa.ForeignKey("serie.id")),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("nome_en", sa.Text()),
        sa.Column("codigo", sa.Text()),
        sa.Column("lancamento", sa.Date()),
        sa.Column("total_regular_declarado", sa.Integer()),
        sa.Column("total_declarado", sa.Integer()),
        sa.Column("total_esperado_validado", sa.Integer()),
        sa.Column("cobertura", sa.Text(), nullable=False, server_default="DESCONHECIDA"),
        sa.Column("logo_url", sa.Text()),
        sa.Column("simbolo_url", sa.Text()),
        sa.Column("proveniencia", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("ativa", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("nome ~ '[^[:space:]]'", name="ck_expansao_nome_preenchido"),
        sa.CheckConstraint("total_regular_declarado >= 0", name="ck_expansao_total_regular"),
        sa.CheckConstraint("total_declarado >= 0", name="ck_expansao_total_declarado"),
        sa.CheckConstraint("total_esperado_validado >= 0", name="ck_expansao_total_validado"),
        sa.CheckConstraint(
            "cobertura IN ('DESCONHECIDA', 'PARCIAL', 'VERIFICADA')",
            name="ck_expansao_cobertura",
        ),
    )

    op.create_table(
        "carta",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("expansao_id", sa.BigInteger(), sa.ForeignKey("expansao.id"), nullable=False),
        sa.Column("numero_chave", sa.Text(), nullable=False),
        sa.Column("elegibilidade", sa.Text(), nullable=False, server_default="PENDENTE"),
        sa.Column("ativa", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("numero_chave ~ '[^[:space:]]'", name="ck_carta_numero_preenchido"),
        sa.CheckConstraint(
            "elegibilidade IN ('ELEGIVEL', 'EXCLUIDA', 'PENDENTE')",
            name="ck_carta_elegibilidade",
        ),
        sa.UniqueConstraint("expansao_id", "numero_chave", name="uq_carta_expansao_numero"),
    )
    
    op.create_table(
        "impressao",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("carta_id", sa.BigInteger(), sa.ForeignKey("carta.id"), nullable=False),
        sa.Column("idioma", sa.Text(), nullable=False),
        sa.Column("discriminador", sa.Text(), nullable=False),
        sa.Column("numero_impresso", sa.Text(), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("nome_en", sa.Text()),
        sa.Column("categoria", sa.Text()),
        sa.Column("subcategoria", sa.Text()),
        sa.Column("raridade", sa.Text()),
        sa.Column("artistas", sa.ARRAY(sa.Text())),
        sa.Column("marca_regulacao", sa.Text()),
        sa.Column("lancamento", sa.Date()),
        sa.Column("imagem_url", sa.Text()),
        sa.Column("proveniencia", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("ativa", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "idioma IN ('pt', 'en', 'es', 'es-419', 'fr', 'de', 'it', 'ja', "
            "'ko', 'zh-hans', 'zh-hant', 'id', 'th', 'nl', 'ru', 'pl')",
            name="ck_impressao_idioma",
        ),
        sa.CheckConstraint(
            "categoria IN ('POKEMON', 'TREINADOR', 'ENERGIA')",
            name="ck_impressao_categoria",
        ),
        sa.CheckConstraint(
            "discriminador ~ '[^[:space:]]'",
            name="ck_impressao_discriminador_preenchido",
        ),
        sa.CheckConstraint(
            "numero_impresso ~ '[^[:space:]]'",
            name="ck_impressao_numero_preenchido",
        ),
        sa.CheckConstraint("nome ~ '[^[:space:]]'", name="ck_impressao_nome_preenchido"),
        sa.CheckConstraint(
            "array_position(artistas, NULL) IS NULL",
            name="ck_impressao_artistas_sem_elementos_nulos",
        ),
        sa.UniqueConstraint(
            "carta_id", "idioma", "discriminador",
            name="uq_impressao_carta_idioma_discriminador",
        ),
        op.execute("""
        CREATE FUNCTION public.extras_fabrica_canonicos(codigos text[])
        RETURNS text[]
        LANGUAGE sql
        IMMUTABLE
        STRICT
        AS $$
            SELECT ARRAY(
                SELECT DISTINCT codigo COLLATE "C"
                FROM unnest(codigos) AS extras(codigo)
                WHERE codigo IS NOT NULL
                ORDER BY 1
            )
        $$
        """)
    )

    op.create_table(
        "variante",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "impressao_id",
            sa.BigInteger(),
            sa.ForeignKey("impressao.id"),
            nullable=False,
        ),
        sa.Column("acabamento", sa.Text(), nullable=False),
        sa.Column(
            "extras_fabrica",
            sa.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("discriminador", sa.Text(), nullable=False),
        sa.Column("imagem_url", sa.Text()),
        sa.Column("estado", sa.Text(), nullable=False),
        sa.Column(
            "proveniencia",
            JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "criada_em", sa.DateTime(timezone=True),
            nullable=False, server_default=sa.func.now(),
        ),
        sa.Column(
            "atualizada_em", sa.DateTime(timezone=True),
            nullable=False, server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "acabamento IN ('NORMAL', 'FOIL', 'REVERSE_FOIL', 'SHATTERED_HOLO', "
            "'MASTER_BALL', 'POKEBALL_FOIL', 'COSMOS_HOLO', 'OUTRO')",
            name="ck_variante_acabamento",
        ),
        sa.CheckConstraint(
            "extras_fabrica <@ ARRAY['PROMO', 'TEXTLESS', 'PRE_RELEASE', "
            "'EDITION_ONE', 'SHADOWLESS', 'OVERSIZE', 'STAFF']::text[]",
            name="ck_variante_extras_dominio",
        ),
        sa.CheckConstraint(
            "extras_fabrica = public.extras_fabrica_canonicos(extras_fabrica)",
            name="ck_variante_extras_canonicos",
        ),
        sa.CheckConstraint(
            "discriminador ~ '[^[:space:]]'",
            name="ck_variante_discriminador_preenchido",
        ),
        sa.CheckConstraint(
            "estado IN ('CONFIRMADA', 'PENDENTE', 'DESCONTINUADA')",
            name="ck_variante_estado",
        ),
        sa.UniqueConstraint(
            "impressao_id", "acabamento", "extras_fabrica", "discriminador",
            name="uq_variante_identidade",
        ),
    )

    op.create_table(
        "referencia_externa",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("fonte", sa.Text(), nullable=False),
        sa.Column("namespace", sa.Text(), nullable=False),
        sa.Column("chave_externa", sa.Text(), nullable=False),
        sa.Column("serie_id", sa.BigInteger(), sa.ForeignKey("serie.id")),
        sa.Column("expansao_id", sa.BigInteger(), sa.ForeignKey("expansao.id")),
        sa.Column("impressao_id", sa.BigInteger(), sa.ForeignKey("impressao.id")),
        sa.Column("variante_id", sa.BigInteger(), sa.ForeignKey("variante.id")),
        sa.Column("estado", sa.Text(), nullable=False),
        sa.Column("atualizada_origem_em", sa.DateTime(timezone=True)),
        sa.Column(
            "coletada_em",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("validada_em", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "fonte IN ('CARDCORPUS', 'TCGDEX', 'POKEAPI', 'DECKLY', 'MANUAL')",
            name="ck_referencia_externa_fonte",
        ),
        sa.CheckConstraint(
            "estado IN ('VALIDADA', 'PENDENTE', 'DESATIVADA')",
            name="ck_referencia_externa_estado",
        ),
        sa.CheckConstraint(
            "namespace ~ '[^[:space:]]'",
            name="ck_referencia_externa_namespace_preenchido",
        ),
        sa.CheckConstraint(
            "chave_externa ~ '[^[:space:]]'",
            name="ck_referencia_externa_chave_preenchida",
        ),
        sa.CheckConstraint(
            "num_nonnulls(serie_id, expansao_id, impressao_id, variante_id) = 1",
            name="ck_referencia_externa_um_destino",
        ),
        sa.UniqueConstraint(
            "fonte", "namespace", "chave_externa",
            name="uq_referencia_externa_identidade",
        ),
    )


def downgrade() -> None:
    op.drop_table("referencia_externa")
    op.drop_table("variante")
    op.execute("DROP FUNCTION public.extras_fabrica_canonicos(text[])")
    op.drop_table("impressao")
    op.drop_table("carta")
    op.drop_table("expansao")
    op.drop_table("serie")