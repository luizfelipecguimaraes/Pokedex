from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.database import get_engine
from app.integrations.cardcorpus import ExpansaoCardCorpus, SerieCardCorpus
from app.modules.catalogo.importacao import inserir_serie_cardcorpus, resolver_expansao_cardcorpus, resolver_serie_cardcorpus, ExpansaoCardCorpus, resolver_expansao_cardcorpus, resolver_cartas_cardcorpus, resolver_impressoes_cardcorpus, resolver_variantes_cardcorpus


def test_falha_na_carga_desfaz_serie_e_referencia():
    engine = get_engine()
    chave = f"teste/rollback-{uuid4()}"
    serie = SerieCardCorpus(id=chave, name="Série de teste")

    with pytest.raises(RuntimeError, match="falha simulada"):
        with engine.begin() as conexao:
            assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"
            serie_id = inserir_serie_cardcorpus(conexao, serie)

            destino = conexao.scalar(
                text(
                    "SELECT serie_id FROM referencia_externa "
                    "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
                    "AND chave_externa = :chave"
                ),
                {"chave": chave},
            )
            assert destino == serie_id
            raise RuntimeError("falha simulada")

    with engine.connect() as leitura:
        assert leitura.scalar(
            text("SELECT count(*) FROM serie WHERE id = :id"),
            {"id": serie_id},
        ) == 0
        assert leitura.scalar(
            text(
                "SELECT count(*) FROM referencia_externa "
                "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
                "AND chave_externa = :chave"
            ),
            {"chave": chave},
        ) == 0

def test_corrigir_nome_preserva_ids_da_serie_e_da_referencia():
    chave = f"teste/serie-{uuid4()}"
    original = SerieCardCorpus(
        id=chave, name="Nome inicial", englishName="Original name"
    )
    corrigida = SerieCardCorpus(id=chave, name="Nome corrigido")

    consultar = text(
        "SELECT r.id AS referencia_id, s.id AS serie_id, s.nome, s.nome_en "
        "FROM referencia_externa AS r "
        "JOIN serie AS s ON s.id = r.serie_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'eras' "
        "AND r.chave_externa = :chave"
    )

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        primeiro_id = resolver_serie_cardcorpus(conexao, original)
        antes = conexao.execute(consultar, {"chave": chave}).mappings().one()

        segundo_id = resolver_serie_cardcorpus(conexao, corrigida)
        depois = conexao.execute(consultar, {"chave": chave}).mappings().one()

        assert antes["nome"] == "Nome inicial"
        assert depois["nome"] == "Nome corrigido"
        assert depois["nome_en"] == "Original name"
        assert primeiro_id == segundo_id == antes["serie_id"] == depois["serie_id"]
        assert antes["referencia_id"] == depois["referencia_id"]

def test_recarga_da_expansao_preserva_ids_e_serie():
    expansao = ExpansaoCardCorpus.model_validate({
        "id": "portuguese/scarlet-violet-151",
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "code": "MEW",
        "printedTotal": 165,
        "actualTotal": 207,
        "cardCount": 0,
        "cards": [],
    })

    consultar = text(
        "SELECT e.id AS expansao_id, e.serie_id, r.id AS referencia_id, "
        "       e.nome, e.codigo, e.cobertura, e.total_esperado_validado "
        "FROM referencia_externa AS r "
        "JOIN expansao AS e ON e.id = r.expansao_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'sets' "
        "AND r.chave_externa = :chave"
    )
    chave = {"chave": expansao.id}

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        primeiro_id = resolver_expansao_cardcorpus(conexao, expansao)
        antes = conexao.execute(consultar, chave).mappings().one()

        serie_id = conexao.execute(
            text(
                "SELECT serie_id FROM referencia_externa "
                "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
                "AND chave_externa = :chave"
            ),
            {"chave": expansao.era.id},
        ).scalar_one()

        # Simula correção de nome e ausência de um código já conhecido.
        corrigida = expansao.model_copy(update={"name": "151 corrigido", "codigo": None})
        segundo_id = resolver_expansao_cardcorpus(conexao, corrigida)
        depois = conexao.execute(consultar, chave).mappings().one()

        assert antes["nome"] == "151"
        assert depois["nome"] == "151 corrigido"
        assert depois["codigo"] == "MEW"
        assert primeiro_id == segundo_id == antes["expansao_id"] == depois["expansao_id"]
        assert antes["serie_id"] == depois["serie_id"] == serie_id
        assert antes["referencia_id"] == depois["referencia_id"]
        assert depois["cobertura"] == "DESCONHECIDA"
        assert depois["total_esperado_validado"] is None

def test_conflito_de_serie_preserva_vinculo_da_expansao():
    dados = {
        "id": "portuguese/scarlet-violet-151",
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {
            "id": "portuguese/scarlet-violet",
            "name": "Escarlate e Violeta",
        },
        "cardCount": 0,
        "cards": [],
    }
    original = ExpansaoCardCorpus.model_validate(dados)

    chave_conflitante = f"teste/era-{uuid4()}"
    conflitante = ExpansaoCardCorpus.model_validate({
        **dados,
        "era": {**dados["era"], "id": chave_conflitante},
    })

    consultar_vinculo = text(
        "SELECT e.id AS expansao_id, e.serie_id, r.id AS referencia_id "
        "FROM referencia_externa AS r "
        "JOIN expansao AS e ON e.id = r.expansao_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'sets' "
        "AND r.chave_externa = :chave"
    )

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        expansao_id = resolver_expansao_cardcorpus(conexao, original)
        antes = conexao.execute(
            consultar_vinculo, {"chave": original.id}
        ).mappings().one()

        serie_original_id = conexao.execute(
            text(
                "SELECT serie_id FROM referencia_externa "
                "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
                "AND chave_externa = :chave"
            ),
            {"chave": original.era.id},
        ).scalar_one()
        assert antes["expansao_id"] == expansao_id
        assert antes["serie_id"] == serie_original_id

        with pytest.raises(ValueError, match="Conflito de série"):
            with conexao.begin_nested():
                resolver_expansao_cardcorpus(conexao, conflitante)

        depois = conexao.execute(
            consultar_vinculo, {"chave": original.id}
        ).mappings().one()
        assert depois == antes

        referencias_conflitantes = conexao.scalar(
            text(
                "SELECT count(*) FROM referencia_externa "
                "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
                "AND chave_externa = :chave"
            ),
            {"chave": chave_conflitante},
        )
        assert referencias_conflitantes == 0

def test_recarga_preserva_id_de_cada_carta_pela_posicao_na_expansao():
    def carta(id_externo, numero):
        return {
            "id": id_externo,
            "set": "portuguese/scarlet-violet-151",
            "name": "Carta de teste",
            "language": "pt",
            "number": {"short": numero, "printed": f"{numero}/165"},
            "variants": [],
        }

    dados = {
        "id": "portuguese/scarlet-violet-151",
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": 2,
        "cards": [carta("externa-a", "016"), carta("externa-b", "017")],
    }
    original = ExpansaoCardCorpus.model_validate(dados)
    reordenada = ExpansaoCardCorpus.model_validate({
        **dados,
        "cards": list(reversed(dados["cards"])),
    })

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        antes = resolver_cartas_cardcorpus(conexao, original)
        depois = resolver_cartas_cardcorpus(conexao, reordenada)

        assert set(antes) == {"016", "017"}
        assert antes["016"] != antes["017"]
        assert depois == antes

        expansao_id = resolver_expansao_cardcorpus(conexao, original)
        linhas = conexao.execute(
            text(
                "SELECT numero_chave, id FROM carta "
                "WHERE expansao_id = :expansao_id "
                "AND numero_chave IN ('016', '017')"
            ),
            {"expansao_id": expansao_id},
        ).all()
        assert len(linhas) == 2
        assert dict(linhas) == antes

def test_recarga_preserva_ids_e_vinculos_das_impressoes():
    set_id = "portuguese/scarlet-violet-151"

    def carta(id_externo, numero, nome):
        return {
            "id": id_externo,
            "set": set_id,
            "name": nome,
            "language": "pt",
            "number": {"short": numero, "printed": f"{numero}/165"},
            "cardType": "pokemon",
            "rarity": "Common",
            "variants": [],
        }

    dados = {
        "id": set_id,
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": 2,
        "cards": [
            carta("externa-a", "016", "Nome inicial"),
            carta("externa-b", "017", "Outra carta"),
        ],
    }
    original = ExpansaoCardCorpus.model_validate(dados)
    corrigida = ExpansaoCardCorpus.model_validate({
        **dados,
        "cards": [dados["cards"][1], {**dados["cards"][0], "name": "Nome corrigido"}],
    })

    consultar = text(
        "SELECT r.chave_externa, r.id, i.id, i.carta_id, c.numero_chave, i.nome "
        "FROM referencia_externa r "
        "JOIN impressao i ON i.id = r.impressao_id "
        "JOIN carta c ON c.id = i.carta_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'cards' "
        "AND r.chave_externa IN (:a, :b)"
    )
    chaves = {"a": f"{set_id}/externa-a", "b": f"{set_id}/externa-b"}

    def ler_estado(conexao):
        return {
            chave: (ref_id, impressao_id, carta_id, numero, nome)
            for chave, ref_id, impressao_id, carta_id, numero, nome
            in conexao.execute(consultar, chaves)
        }

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        primeiros_ids = resolver_impressoes_cardcorpus(conexao, original)
        antes = ler_estado(conexao)

        segundos_ids = resolver_impressoes_cardcorpus(conexao, corrigida)
        depois = ler_estado(conexao)

        assert set(antes) == set(depois) == set(chaves.values())
        assert primeiros_ids == segundos_ids
        assert antes[chaves["a"]][3:] == ("016", "Nome inicial")
        assert depois[chaves["a"]][3:] == ("016", "Nome corrigido")
        assert antes[chaves["b"]][3:] == ("017", "Outra carta")

        for chave in chaves.values():
            assert antes[chave][:3] == depois[chave][:3]
            assert depois[chave][1] == segundos_ids[chave]
        assert antes[chaves["b"]] == depois[chaves["b"]]

def test_referencia_de_impressao_nao_pode_mudar_de_posicao():
    set_id = "portuguese/scarlet-violet-151"
    carta = {
        "id": "externa-a",
        "set": set_id,
        "name": "Carta de teste",
        "language": "pt",
        "number": {"short": "016", "printed": "016/165"},
        "variants": [],
    }
    dados = {
        "id": set_id,
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": 1,
        "cards": [carta],
    }
    original = ExpansaoCardCorpus.model_validate(dados)
    conflitante = ExpansaoCardCorpus.model_validate({
        **dados,
        "cards": [{**carta, "number": {"short": "017", "printed": "017/165"}}],
    })

    chave = {"chave": f"{set_id}/externa-a"}
    consultar_vinculo = text(
        "SELECT r.id AS referencia_id, i.id AS impressao_id, i.carta_id, "
        "       c.expansao_id, c.numero_chave, i.numero_impresso "
        "FROM referencia_externa r "
        "JOIN impressao i ON i.id = r.impressao_id "
        "JOIN carta c ON c.id = i.carta_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'cards' "
        "AND r.chave_externa = :chave"
    )
    contar_posicao_017 = text(
        "SELECT count(*) FROM carta "
        "WHERE expansao_id = :expansao_id AND numero_chave = '017'"
    )

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        resolver_impressoes_cardcorpus(conexao, original)
        antes = conexao.execute(consultar_vinculo, chave).mappings().one()
        assert antes["numero_chave"] == "016"
        assert antes["numero_impresso"] == "016/165"

        expansao = {"expansao_id": antes["expansao_id"]}
        assert conexao.scalar(contar_posicao_017, expansao) == 0

        with pytest.raises(ValueError, match="Conflito de identidade da impressão"):
            with conexao.begin_nested():
                resolver_impressoes_cardcorpus(conexao, conflitante)

        depois = conexao.execute(consultar_vinculo, chave).mappings().one()
        assert depois == antes
        assert conexao.scalar(contar_posicao_017, expansao) == 0

def test_recarga_preserva_variantes_referencias_e_impressoes():
    set_id = "portuguese/scarlet-violet-151"

    def carta(numero, variantes):
        return {
            "id": numero,
            "set": set_id,
            "name": f"Carta {numero}",
            "language": "pt",
            "number": {"short": numero, "printed": f"{numero}/165"},
            "variants": variantes,
        }

    normal = {"id": "non-holo", "finish": "non_holo", "role": "standard"}
    reverse = {"id": "reverse-holo", "finish": "reverse_holo", "role": "parallel"}
    primeira = carta("016", [normal, reverse])
    segunda = carta("017", [normal])

    dados = {
        "id": set_id,
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": 2,
        "cards": [primeira, segunda],
    }
    original = ExpansaoCardCorpus.model_validate(dados)
    reordenada = ExpansaoCardCorpus.model_validate({
        **dados,
        "cards": [segunda, {**primeira, "variants": [reverse, normal]}],
    })

    consultar = text(
        "SELECT r.chave_externa, r.id AS referencia_id, v.id AS variante_id, "
        "       v.impressao_id, c.numero_chave, v.acabamento "
        "FROM referencia_externa r "
        "JOIN variante v ON v.id = r.variante_id "
        "JOIN impressao i ON i.id = v.impressao_id "
        "JOIN carta c ON c.id = i.carta_id "
        "WHERE r.fonte = 'CARDCORPUS' AND r.namespace = 'variants' "
        "AND r.chave_externa LIKE :prefixo"
    )

    def ler_vinculos(conexao):
        linhas = conexao.execute(consultar, {"prefixo": f"{set_id}/%"})
        return {linha.chave_externa: linha._mapping for linha in linhas}

    normal_016 = f"{set_id}/016/non-holo"
    reverse_016 = f"{set_id}/016/reverse-holo"
    normal_017 = f"{set_id}/017/non-holo"

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        primeiros_ids = resolver_variantes_cardcorpus(conexao, original)
        antes = ler_vinculos(conexao)

        segundos_ids = resolver_variantes_cardcorpus(conexao, reordenada)
        depois = ler_vinculos(conexao)

        assert set(antes) == {normal_016, reverse_016, normal_017}
        assert depois == antes
        assert primeiros_ids == segundos_ids == {
            chave: linha["variante_id"] for chave, linha in antes.items()
        }
        assert len(set(primeiros_ids.values())) == 3

        assert antes[normal_016]["numero_chave"] == "016"
        assert antes[normal_017]["numero_chave"] == "017"
        assert antes[reverse_016]["acabamento"] == "REVERSE_FOIL"
        assert antes[normal_016]["impressao_id"] == antes[reverse_016]["impressao_id"]
        assert antes[normal_016]["impressao_id"] != antes[normal_017]["impressao_id"]

def test_impressao_sem_imagem_grava_null():
    set_id = "portuguese/scarlet-violet-151"
    numero = f"teste-sem-imagem-{uuid4()}"
    expansao = ExpansaoCardCorpus.model_validate({
        "id": set_id,
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": 1,
        "cards": [{
            "id": numero,
            "set": set_id,
            "name": "Impressão de teste sem imagem",
            "language": "pt",
            "number": {"short": numero, "printed": numero},
            "variants": [],
        }],
    })

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"
        ids = resolver_impressoes_cardcorpus(conexao, expansao)
        impressao_id = ids[f"{set_id}/{numero}"]

        imagem_nula = conexao.execute(
            text("SELECT imagem_url IS NULL FROM impressao WHERE id = :id"),
            {"id": impressao_id},
        ).scalar_one()
        assert imagem_nula is True