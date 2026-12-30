import httpx
import pytest
from pydantic import ValidationError
from app.integrations.cardcorpus import URL_EXPANSAO_151, consultar_expansao_151, CartaCardCorpus, ExpansaoCardCorpus, ler_expansao_local
import json



def test_resposta_http_valida():
    def responder(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == URL_EXPANSAO_151
        return httpx.Response(
            200,
            json={
                "id": "portuguese/scarlet-violet-151",
                "catalog": "portuguese",
                "name": "151",
                "era": {
                    "id": "portuguese/scarlet-violet",
                    "name": "Escarlate e Violeta",
                },
                "language": "pt",
                "cardCount": 1,
                "cards": [
                    {
                        "id": "016",
                        "set": "portuguese/scarlet-violet-151",
                        "name": "Pidgey",
                        "cardType": "pokemon",
                        "rarity": "Common",
                        "language": "pt",
                        "number": {"short": "016", "printed": "016/165"},
                        "variants": [{"id": "non-holo", "finish": "non_holo"}],
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        expansao = consultar_expansao_151(cliente)

    assert expansao.card_count == len(expansao.cards) == 1
    assert expansao.era.id == "portuguese/scarlet-violet"
    assert expansao.total_declarado is None
    assert expansao.logo_id is None
    carta = expansao.cards[0]
    assert carta.imagem_url is None
    assert carta.categoria_origem == "pokemon"
    assert carta.categoria == "POKEMON"
    assert carta.raridade_origem == "Common"
    assert carta.raridade == "COMMON"
    assert carta.number.short == "016"
    assert carta.variants[0].acabamento == "NORMAL"
    assert carta.artists is None
    assert carta.nomes_artistas is None
    assert carta.nome_en is None
    assert carta.marca_regulacao is None
    assert carta.lancamento is None


def test_timeout_de_leitura():
    def responder(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timeout simulado", request=request)

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(httpx.ReadTimeout):
            consultar_expansao_151(cliente)


def test_http_200_com_json_invalido():
    def responder(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'{"cards":')

    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        with pytest.raises(ValidationError) as erro:
            consultar_expansao_151(cliente)

    assert erro.value.errors()[0]["type"] == "json_invalid"


def test_raridade_desconhecida_preserva_valor_de_origem():
    carta = CartaCardCorpus.model_validate({
        "id": "016",
        "set": "portuguese/scarlet-violet-151",
        "name": "Pidgey",
        "language": "pt",
        "number": {"short": "016", "printed": "016/165"},
        "variants": [],
        "rarity": "Future Rare",
    })

    assert carta.raridade_origem == "Future Rare"
    assert carta.raridade is None
    assert carta.categoria_origem is None
    assert carta.categoria is None


def test_imagens_da_impressao_e_das_variantes():
    carta = CartaCardCorpus.model_validate({
        "id": "016",
        "set": "portuguese/scarlet-violet-151",
        "name": "Pidgey",
        "language": "pt",
        "number": {"short": "016", "printed": "016/165"},
        "picture": {"front": {"image": "arte-base"}},
        "variants": [
            {
                "id": "non-holo",
                "finish": "non_holo",
                "picture": {"front": {"image": "arte-base"}},
            },
            {
                "id": "reverse-holo",
                "finish": "reverse_holo",
                "picture": {"front": {"image": "arte-reverse"}},
            },
            {"id": "holo", "finish": "holo"},
        ],
    })

    imagens = {v.id: v.imagem_url for v in carta.variants}
    assert carta.imagem_url == "https://img.cardcorpus.com/s1/480/arte-base.avif"
    assert imagens["non-holo"] == carta.imagem_url
    assert imagens["reverse-holo"] == "https://img.cardcorpus.com/s1/480/arte-reverse.avif"
    assert imagens["holo"] is None


def carta_de_teste(id_externo, numero):
    return {
        "id": id_externo,
        "set": "portuguese/scarlet-violet-151",
        "name": "Carta de teste",
        "language": "pt",
        "number": {"short": numero, "printed": f"{numero}/165"},
        "variants": [{"id": "non-holo", "finish": "non_holo"}],
    }


def expansao_de_teste(cartas):
    return {
        "id": "portuguese/scarlet-violet-151",
        "catalog": "portuguese",
        "language": "pt",
        "name": "151",
        "era": {"id": "portuguese/scarlet-violet", "name": "Escarlate e Violeta"},
        "cardCount": len(cartas),
        "cards": cartas,
    }


def test_rejeita_numero_repetido_na_expansao():
    dados = expansao_de_teste([
        carta_de_teste("carta-a", "016"),
        carta_de_teste("carta-b", "016"),
    ])

    with pytest.raises(ValidationError, match="Número de carta repetido '016'"):
        ExpansaoCardCorpus.model_validate(dados)


def test_rejeita_id_de_variante_repetido_na_mesma_carta():
    dados = carta_de_teste("016", "016")
    dados["variants"].append({"id": "non-holo", "finish": "holo"})

    with pytest.raises(ValidationError, match="ID de variante repetido 'non-holo' na carta '016'"):
        CartaCardCorpus.model_validate(dados)


def test_aceita_mesmo_id_de_variante_em_cartas_diferentes():
    dados = expansao_de_teste([
        carta_de_teste("016", "016"),
        carta_de_teste("017", "017"),
    ])

    expansao = ExpansaoCardCorpus.model_validate(dados)

    assert [(c.id, c.variants[0].id) for c in expansao.cards] == [
        ("016", "non-holo"),
        ("017", "non-holo"),
    ]

def test_rejeita_carta_vinculada_a_outra_expansao():
    carta = carta_de_teste("016", "016")
    carta["set"] = "portuguese/outra-expansao"
    dados = expansao_de_teste([carta])

    with pytest.raises(ValidationError, match="Carta '016' aponta para 'portuguese/outra-expansao'"):
        ExpansaoCardCorpus.model_validate(dados)


def test_rejeita_card_count_divergente():
    dados = expansao_de_teste([carta_de_teste("016", "016")])
    dados["cardCount"] = 2

    with pytest.raises(ValidationError, match="cardCount informa 2, mas a lista contém 1"):
        ExpansaoCardCorpus.model_validate(dados)


def test_rejeita_acabamento_desconhecido():
    carta = carta_de_teste("016", "016")
    carta["variants"][0]["finish"] = "desconhecido"

    with pytest.raises(ValidationError) as erro:
        ExpansaoCardCorpus.model_validate(expansao_de_teste([carta]))

    falha, = erro.value.errors()
    assert falha["loc"] == ("cards", 0, "variants", 0, "finish")
    assert falha["type"] == "literal_error"
    assert falha["input"] == "desconhecido"

def test_arquivo_e_http_produzem_o_mesmo_modelo(tmp_path):
    dados = expansao_de_teste([carta_de_teste("016", "016")])
    conteudo = json.dumps(dados, ensure_ascii=False).encode("utf-8")

    arquivo = tmp_path / "expansao.json"
    arquivo.write_bytes(conteudo)

    def responder(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=conteudo)

    local = ler_expansao_local(arquivo)
    with httpx.Client(transport=httpx.MockTransport(responder)) as cliente:
        remoto = consultar_expansao_151(cliente)

    assert local == remoto