from pathlib import Path

import pytest
from sqlalchemy import event, text

from app.core.database import get_engine
from app.integrations.cardcorpus import validar_expansao
from app.modules.catalogo.importacao import resolver_variantes_cardcorpus


TABELAS = ("serie", "expansao", "carta", "impressao", "variante", "referencia_externa")


def contar_catalogo(conexao):
    return {
        tabela: conexao.scalar(text(f"SELECT count(*) FROM {tabela}"))
        for tabela in TABELAS
    }


def test_falha_na_primeira_variante_desfaz_carga_151():
    raiz = Path(__file__).resolve().parents[2]
    amostra = raiz / "Documentação" / "amostras" / "cardcorpus" / "scarlet-violet-151.pt.json"
    expansao = validar_expansao(amostra.read_bytes())
    assert expansao.card_count == 207

    engine = get_engine()
    assert engine.url.port == 55433, "Use a instância isolada na porta 55433"

    with engine.connect() as leitura:
        assert leitura.scalar(text("SELECT current_database()")) == "pokedex_test"
        antes = contar_catalogo(leitura)
        assert all(total == 0 for total in antes.values()), antes

    def falhar_apos_inserir_variante(conn, cursor, statement, parameters, context, executemany):
        if context.isinsert and context.compiled.statement.table.name == "variante":
            raise RuntimeError("falha simulada após inserir variante")

    with pytest.raises(RuntimeError, match="falha simulada após inserir variante"):
        with engine.begin() as conexao:
            event.listen(conexao, "after_cursor_execute", falhar_apos_inserir_variante)
            resolver_variantes_cardcorpus(conexao, expansao)

    with engine.connect() as leitura:
        depois = contar_catalogo(leitura)
        assert depois == antes, depois
        assert leitura.scalar(text("SELECT count(*) FROM colecao WHERE id = 1")) == 1
        assert leitura.scalar(text("SELECT version_num FROM alembic_version")) == "0002"