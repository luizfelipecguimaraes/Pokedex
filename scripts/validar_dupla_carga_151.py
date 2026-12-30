import hashlib
import sys
from pathlib import Path

from sqlalchemy import text

from backend.app.core.database import get_engine
from backend.app.integrations.cardcorpus import validar_expansao
from backend.app.modules.catalogo.importacao import resolver_variantes_cardcorpus


HASH_AMOSTRA = "d49fac6f73cf5118b625c024d2fef8a736ee0a5471dad8ce450bfa7e50494743"

ESPERADO = {
    "serie": 1,
    "expansao": 1,
    "carta": 207,
    "impressao": 207,
    "variante": 360,
    "referencia_externa": 569,
}


def ler_catalogo(conexao):
    estado = {}
    for tabela in ESPERADO:
        # Os nomes vêm exclusivamente da lista fixa acima.
        linhas = conexao.execute(text(f"SELECT * FROM {tabela} ORDER BY id")).mappings()
        registros = {}
        for linha in linhas:
            dados = dict(linha)
            # A data técnica de coleta pode mudar em uma recarga válida.
            dados.pop("coletada_em", None)
            registros[dados["id"]] = dados
        estado[tabela] = registros
    return estado


def ler_colecao(conexao):
    return conexao.execute(
        text("SELECT id, nome, preferencias, criada_em, atualizada_em FROM colecao")
    ).mappings().one()


def main(caminho):
    conteudo = caminho.read_bytes()
    if hashlib.sha256(conteudo).hexdigest() != HASH_AMOSTRA:
        raise SystemExit("O arquivo difere da amostra aprovada. Confira o caminho.")

    expansao = validar_expansao(conteudo)
    engine = get_engine()

    with engine.connect() as conexao:
        banco = conexao.scalar(text("SELECT current_database()"))
        if banco != "pokedex_test":
            raise SystemExit(f"Banco inesperado: {banco}")
        revisao = conexao.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if revisao != "0002":
            raise SystemExit(f"Revisão inesperada: {revisao}")
        if any(ler_catalogo(conexao).values()):
            raise SystemExit("O catálogo de teste já contém dados. Pare para revisão.")
        colecao_original = dict(ler_colecao(conexao))
        assert colecao_original["id"] == 1

    primeira = None
    for numero in (1, 2):
        with engine.begin() as conexao:
            resolver_variantes_cardcorpus(conexao, expansao)

        # O bloco anterior já confirmou a transação. Esta é uma nova leitura.
        with engine.connect() as leitura:
            atual = ler_catalogo(leitura)
            assert dict(ler_colecao(leitura)) == colecao_original, "A coleção mudou"

        contagens = {tabela: len(linhas) for tabela, linhas in atual.items()}
        print(f"Carga {numero} confirmada: {contagens}")
        assert contagens == ESPERADO, "As contagens diferem da amostra aprovada"

        if numero == 1:
            primeira = atual
        else:
            for tabela in ESPERADO:
                assert atual[tabela] == primeira[tabela], f"Divergência em {tabela}"

    print("Duas cargas confirmadas. IDs, vínculos e atributos preservados.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))