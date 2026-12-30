import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import get_engine


def test_numero_de_carta_nao_pode_repetir_na_mesma_expansao():
    with get_engine().connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        assert banco == "pokedex_test", f"Banco inesperado: {banco}"

        expansao_id = conexao.scalar(
            text("INSERT INTO expansao (nome) VALUES ('Teste de unicidade') RETURNING id")
        )
        inserir = text(
            "INSERT INTO carta (expansao_id, numero_chave) "
            "VALUES (:expansao_id, '016')"
        )
        parametros = {"expansao_id": expansao_id}
        conexao.execute(inserir, parametros)

        with pytest.raises(IntegrityError) as erro:
            with conexao.begin_nested():
                conexao.execute(inserir, parametros)

        assert erro.value.orig.diag.constraint_name == "uq_carta_expansao_numero"

@pytest.mark.parametrize(
    ("extras", "discriminador", "restricao_esperada"),
    [
        pytest.param(
            ["PROMO", "STAFF"], "base", "uq_variante_identidade",
            id="variante-duplicada",
        ),
        pytest.param(
            ["STAFF", "PROMO"], "outra", "ck_variante_extras_canonicos",
            id="extras-em-ordem-invertida",
        ),
    ],
)


def test_restricoes_da_variante(extras, discriminador, restricao_esperada):
    with get_engine().connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        assert banco == "pokedex_test", f"Banco inesperado: {banco}"

        expansao_id = conexao.scalar(
            text("INSERT INTO expansao (nome) VALUES ('Teste de variante') RETURNING id")
        )
        carta_id = conexao.scalar(
            text(
                "INSERT INTO carta (expansao_id, numero_chave) "
                "VALUES (:expansao_id, '016') RETURNING id"
            ),
            {"expansao_id": expansao_id},
        )
        impressao_id = conexao.scalar(
            text(
                "INSERT INTO impressao (carta_id, idioma, discriminador, numero_impresso, nome) "
                "VALUES (:carta_id, 'pt', 'base', '016/165', 'Pidgey') RETURNING id"
            ),
            {"carta_id": carta_id},
        )

        inserir_variante = text(
            "INSERT INTO variante "
            "(impressao_id, acabamento, extras_fabrica, discriminador, estado) "
            "VALUES (:impressao_id, 'FOIL', CAST(:extras AS text[]), "
            ":discriminador, 'CONFIRMADA')"
        )

        # A primeira inserção comprova que o par em ordem canônica é válido.
        conexao.execute(
            inserir_variante,
            {
                "impressao_id": impressao_id,
                "extras": ["PROMO", "STAFF"],
                "discriminador": "base",
            },
        )

        with pytest.raises(IntegrityError) as erro:
            with conexao.begin_nested():
                conexao.execute(
                    inserir_variante,
                    {
                        "impressao_id": impressao_id,
                        "extras": extras,
                        "discriminador": discriminador,
                    },
                )

        assert erro.value.orig.diag.constraint_name == restricao_esperada


def test_referencia_externa_sem_destino():
    with get_engine().connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        assert banco == "pokedex_test", f"Banco inesperado: {banco}"

        inserir = text(
            "INSERT INTO referencia_externa (fonte, namespace, chave_externa, estado) "
            "VALUES ('CARDCORPUS', 'cards', 'teste/sem-destino', 'PENDENTE')"
        )

        with pytest.raises(IntegrityError) as erro:
            with conexao.begin_nested():
                conexao.execute(inserir)

        assert erro.value.orig.diag.constraint_name == "ck_referencia_externa_um_destino"


def test_referencia_externa_com_dois_destinos():
    with get_engine().connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        assert banco == "pokedex_test", f"Banco inesperado: {banco}"

        serie_id = conexao.scalar(
            text("INSERT INTO serie (nome) VALUES ('Serie de teste') RETURNING id")
        )
        expansao_id = conexao.scalar(
            text(
                "INSERT INTO expansao (serie_id, nome) "
                "VALUES (:serie_id, 'Expansao de teste') RETURNING id"
            ),
            {"serie_id": serie_id},
        )

        inserir = text(
            "INSERT INTO referencia_externa "
            "(fonte, namespace, chave_externa, estado, serie_id, expansao_id) "
            "VALUES ('CARDCORPUS', 'sets', 'teste/dois-destinos', 'VALIDADA', "
            ":serie_id, :expansao_id)"
        )

        with pytest.raises(IntegrityError) as erro:
            with conexao.begin_nested():
                conexao.execute(inserir, {"serie_id": serie_id, "expansao_id": expansao_id})

        assert erro.value.orig.diag.constraint_name == "ck_referencia_externa_um_destino"


def test_referencia_externa_com_chave_repetida():
    with get_engine().connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        assert banco == "pokedex_test", f"Banco inesperado: {banco}"

        criar_serie = text("INSERT INTO serie (nome) VALUES (:nome) RETURNING id")
        primeira_id = conexao.scalar(criar_serie, {"nome": "Primeira serie"})
        segunda_id = conexao.scalar(criar_serie, {"nome": "Segunda serie"})

        inserir_referencia = text(
            "INSERT INTO referencia_externa "
            "(fonte, namespace, chave_externa, estado, serie_id) "
            "VALUES ('CARDCORPUS', 'eras', 'teste/era-001', 'VALIDADA', :serie_id)"
        )

        conexao.execute(inserir_referencia, {"serie_id": primeira_id})

        with pytest.raises(IntegrityError) as erro:
            with conexao.begin_nested():
                conexao.execute(inserir_referencia, {"serie_id": segunda_id})

        assert erro.value.orig.diag.constraint_name == "uq_referencia_externa_identidade"