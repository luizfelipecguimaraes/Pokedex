import json
from pathlib import Path

from sqlalchemy import text

from app.core.database import get_engine
from app.integrations.cardcorpus import validar_expansao
from app.modules.catalogo.importacao import resolver_variantes_cardcorpus


def vinculos_pidgey(conexao, chave):
    return conexao.execute(text("""
        SELECT c.id, i.id, ri.id, v.id, rv.id, rv.chave_externa
        FROM referencia_externa ri
        JOIN impressao i ON i.id = ri.impressao_id
        JOIN carta c ON c.id = i.carta_id
        JOIN variante v ON v.impressao_id = i.id
        JOIN referencia_externa rv ON rv.variante_id = v.id
        WHERE ri.fonte = 'CARDCORPUS' AND ri.namespace = 'cards'
          AND ri.chave_externa = :chave AND c.numero_chave = '016'
          AND rv.fonte = 'CARDCORPUS' AND rv.namespace = 'variants'
        ORDER BY rv.chave_externa
    """), {"chave": chave}).all()


def test_recarga_incompleta_preserva_pidgey(caplog):
    raiz_projeto = Path(__file__).resolve().parents[2]
    amostra = (
        raiz_projeto / "Documentação" / "amostras"
        / "cardcorpus" / "scarlet-violet-151.pt.json"
    )
    conteudo = amostra.read_bytes()
    completa = validar_expansao(conteudo)
    assert len(completa.cards) == completa.card_count == 207

    dados = json.loads(conteudo)
    chave = f"{completa.id}/016"
    dados["cards"] = [carta for carta in dados["cards"] if carta["id"] != "016"]
    dados["cardCount"] = len(dados["cards"])
    reduzida = validar_expansao(json.dumps(dados).encode())
    assert len(reduzida.cards) == reduzida.card_count == 206

    with get_engine().connect() as conexao:
        assert conexao.scalar(text("SELECT current_database()")) == "pokedex_test"

        variantes = resolver_variantes_cardcorpus(conexao, completa)
        assert len(variantes) == 360
        antes = vinculos_pidgey(conexao, chave)
        assert [linha[-1] for linha in antes] == [
            f"{chave}/non-holo",
            f"{chave}/reverse-holo",
        ]

        caplog.clear()
        with caplog.at_level("WARNING"):
            resolver_variantes_cardcorpus(conexao, reduzida)

        assert vinculos_pidgey(conexao, chave) == antes
        avisos_de_ausencia = [
            mensagem for mensagem in caplog.messages
            if mensagem.startswith("Carta ausente na origem:")
        ]
        assert avisos_de_ausencia == [f"Carta ausente na origem: {chave}"]