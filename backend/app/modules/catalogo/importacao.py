from sqlalchemy import Connection, text, MetaData, Table, select
from sqlalchemy import func as sa_func
from app.integrations.cardcorpus import SerieCardCorpus, ExpansaoCardCorpus
import logging


def inserir_serie_cardcorpus(conexao: Connection, serie: SerieCardCorpus) -> int:
    serie_id = conexao.execute(
        text(
            "INSERT INTO serie (nome, nome_en) "
            "VALUES (:nome, :nome_en) RETURNING id"
        ),
        {"nome": serie.name, "nome_en": serie.nome_en},
    ).scalar_one()

    conexao.execute(
        text(
            "INSERT INTO referencia_externa "
            "(fonte, namespace, chave_externa, serie_id, estado, validada_em) "
            "VALUES ('CARDCORPUS', 'eras', :chave, :serie_id, 'VALIDADA', now())"
        ),
        {"chave": serie.id, "serie_id": serie_id},
    )
    return serie_id

def resolver_serie_cardcorpus(conexao: Connection, serie: SerieCardCorpus) -> int:
    referencia = conexao.execute(
        text(
            "SELECT id, serie_id, estado FROM referencia_externa "
            "WHERE fonte = 'CARDCORPUS' AND namespace = 'eras' "
            "AND chave_externa = :chave"
        ),
        {"chave": serie.id},
    ).mappings().one_or_none()

    if referencia is None:
        return inserir_serie_cardcorpus(conexao, serie)

    serie_id = referencia["serie_id"]
    if serie_id is None or referencia["estado"] != "VALIDADA":
        raise ValueError(
            f"Referência de série incompatível para a chave {serie.id!r}."
        )

    conexao.execute(
        text(
            "UPDATE serie "
            "SET nome = :nome, nome_en = COALESCE(:nome_en, nome_en), "
            "    atualizada_em = now() "
            "WHERE id = :id "
            "AND (nome IS DISTINCT FROM :nome "
            "     OR nome_en IS DISTINCT FROM COALESCE(:nome_en, nome_en))"
        ),
        {"id": serie_id, "nome": serie.name, "nome_en": serie.nome_en},
    )
    return serie_id

def resolver_expansao_cardcorpus(
    conexao: Connection, expansao: ExpansaoCardCorpus
) -> int:
    serie_id = resolver_serie_cardcorpus(conexao, expansao.era)

    referencia = conexao.execute(
        text(
            "SELECT expansao_id, estado FROM referencia_externa "
            "WHERE fonte = 'CARDCORPUS' AND namespace = 'sets' "
            "AND chave_externa = :chave"
        ),
        {"chave": expansao.id},
    ).mappings().one_or_none()

    atributos = {
        "nome": expansao.name,
        "nome_en": expansao.nome_en,
        "codigo": expansao.codigo,
        "lancamento": expansao.lancamento.data if expansao.lancamento else None,
        "total_regular_declarado": expansao.total_regular_declarado,
        "total_declarado": expansao.total_declarado,
    }

    if referencia is None:
        expansao_id = conexao.execute(
            text(
                "INSERT INTO expansao "
                "(serie_id, nome, nome_en, codigo, lancamento, "
                " total_regular_declarado, total_declarado) "
                "VALUES (:serie_id, :nome, :nome_en, :codigo, :lancamento, "
                "        :total_regular_declarado, :total_declarado) "
                "RETURNING id"
            ),
            {"serie_id": serie_id, **atributos},
        ).scalar_one()

        conexao.execute(
            text(
                "INSERT INTO referencia_externa "
                "(fonte, namespace, chave_externa, expansao_id, estado, validada_em) "
                "VALUES ('CARDCORPUS', 'sets', :chave, :id, 'VALIDADA', now())"
            ),
            {"chave": expansao.id, "id": expansao_id},
        )
        return expansao_id

    expansao_id = referencia["expansao_id"]
    if expansao_id is None or referencia["estado"] != "VALIDADA":
        raise ValueError(f"Referência de expansão incompatível: {expansao.id!r}.")

    atual = conexao.execute(
        text(
            "SELECT serie_id, nome, nome_en, codigo, lancamento, "
            "       total_regular_declarado, total_declarado "
            "FROM expansao WHERE id = :id FOR UPDATE"
        ),
        {"id": expansao_id},
    ).mappings().one()

    if atual["serie_id"] != serie_id:
        raise ValueError(f"Conflito de série para a expansão {expansao.id!r}.")

    # Um campo opcional ausente na nova captura preserva o valor conhecido.
    novos = {
        campo: valor if valor is not None else atual[campo]
        for campo, valor in atributos.items()
    }
    if any(atual[campo] != valor for campo, valor in novos.items()):
        conexao.execute(
            text(
                "UPDATE expansao SET nome = :nome, nome_en = :nome_en, "
                "codigo = :codigo, lancamento = :lancamento, "
                "total_regular_declarado = :total_regular_declarado, "
                "total_declarado = :total_declarado, atualizada_em = now() "
                "WHERE id = :id"
            ),
            {"id": expansao_id, **novos},
        )
    return expansao_id

def resolver_cartas_cardcorpus(
    conexao: Connection, expansao: ExpansaoCardCorpus
) -> dict[str, int]:
    expansao_id = resolver_expansao_cardcorpus(conexao, expansao)
    numeros = [carta.number.short for carta in expansao.cards]

    if not numeros:
        return {}

    consultar = text(
        "SELECT numero_chave, id FROM carta "
        "WHERE expansao_id = :expansao_id "
        "AND numero_chave = ANY(CAST(:numeros AS text[]))"
    )
    parametros = {"expansao_id": expansao_id, "numeros": numeros}
    ids = dict(conexao.execute(consultar, parametros).tuples().all())

    novas = [
        {"expansao_id": expansao_id, "numero_chave": numero}
        for numero in numeros
        if numero not in ids
    ]
    if novas:
        conexao.execute(
            text(
                "INSERT INTO carta (expansao_id, numero_chave) "
                "VALUES (:expansao_id, :numero_chave) "
                "ON CONFLICT (expansao_id, numero_chave) DO NOTHING"
            ),
            novas,
        )
        ids = dict(conexao.execute(consultar, parametros).tuples().all())

    return ids

def resolver_impressoes_cardcorpus(
    conexao: Connection, expansao: ExpansaoCardCorpus
) -> dict[str, int]:
    cartas = resolver_cartas_cardcorpus(conexao, expansao)
    metadata = MetaData()
    impressoes = Table("impressao", metadata, autoload_with=conexao)
    referencias = Table("referencia_externa", metadata, autoload_with=conexao)
    ids = {}

    for carta in expansao.cards:
        carta_id = cartas[carta.number.short]
        chave = f"{expansao.id}/{carta.id}"

        referencia = conexao.execute(
            select(referencias.c.impressao_id, referencias.c.estado).where(
                referencias.c.fonte == "CARDCORPUS",
                referencias.c.namespace == "cards",
                referencias.c.chave_externa == chave,
            )
        ).mappings().one_or_none()

        atual = conexao.execute(
            select(impressoes).where(
                impressoes.c.carta_id == carta_id,
                impressoes.c.idioma == carta.language,
                impressoes.c.discriminador == "base",
            ).with_for_update()
        ).mappings().one_or_none()

        atributos = {
            "nome": carta.name,
            "nome_en": carta.nome_en,
            "numero_impresso": carta.number.printed,
            "categoria": carta.categoria,
            "raridade": carta.raridade,
            "artistas": carta.nomes_artistas,
            "marca_regulacao": carta.marca_regulacao,
            "lancamento": carta.lancamento.data if carta.lancamento else None,
            "imagem_url": carta.imagem_url,
        }
        origem = {
            campo: valor
            for campo, valor in {
                "cardType": carta.categoria_origem,
                "rarity": carta.raridade_origem,
            }.items()
            if valor is not None
        }

        if referencia is None:
            if atual is not None:
                raise ValueError(f"Impressão existente sem correspondência segura: {chave!r}.")

            impressao_id = conexao.execute(
                impressoes.insert().values(
                    carta_id=carta_id,
                    idioma=carta.language,
                    discriminador="base",
                    proveniencia={"CARDCORPUS": origem},
                    **atributos,
                ).returning(impressoes.c.id)
            ).scalar_one()

            conexao.execute(
                referencias.insert().values(
                    fonte="CARDCORPUS",
                    namespace="cards",
                    chave_externa=chave,
                    impressao_id=impressao_id,
                    estado="VALIDADA",
                    validada_em=sa_func.now(),
                )
            )
        else:
            if (
                referencia["estado"] != "VALIDADA"
                or atual is None
                or referencia["impressao_id"] != atual["id"]
            ):
                raise ValueError(f"Conflito de identidade da impressão: {chave!r}.")

            impressao_id = atual["id"]
            mudancas = {
                campo: valor
                for campo, valor in atributos.items()
                if valor is not None and valor != atual[campo]
            }

            # Uma classificação desconhecida precisa voltar a NULL para revisão.
            if carta.raridade_origem is not None and carta.raridade is None:
                if atual["raridade"] is not None:
                    mudancas["raridade"] = None
            if carta.categoria_origem is not None and carta.categoria is None:
                if atual["categoria"] is not None:
                    mudancas["categoria"] = None

            proveniencia = dict(atual["proveniencia"])
            origem_anterior = proveniencia.get("CARDCORPUS", {})
            origem_atual = {**origem_anterior, **origem}
            if origem_atual != origem_anterior:
                proveniencia["CARDCORPUS"] = origem_atual
                mudancas["proveniencia"] = proveniencia

            if mudancas:
                conexao.execute(
                    impressoes.update()
                    .where(impressoes.c.id == impressao_id)
                    .values(atualizada_em=sa_func.now(), **mudancas)
                )

        ids[chave] = impressao_id

    return ids

def resolver_variantes_cardcorpus(
    conexao: Connection, expansao: ExpansaoCardCorpus
) -> dict[str, int]:
    chaves_anteriores = conexao.scalars(text("""
        SELECT ri.chave_externa
        FROM referencia_externa ri
        JOIN impressao i ON i.id = ri.impressao_id
        JOIN carta c ON c.id = i.carta_id
        JOIN referencia_externa re ON re.expansao_id = c.expansao_id
        WHERE ri.fonte = 'CARDCORPUS' AND ri.namespace = 'cards'
          AND re.fonte = 'CARDCORPUS' AND re.namespace = 'sets'
          AND re.chave_externa = :expansao
    """), {"expansao": expansao.id})

    chaves_recebidas = {f"{expansao.id}/{carta.id}" for carta in expansao.cards}
    for chave in sorted(set(chaves_anteriores) - chaves_recebidas):
        logging.getLogger(__name__).warning("Carta ausente na origem: %s", chave)
    ids_impressoes = resolver_impressoes_cardcorpus(conexao, expansao)
    metadata = MetaData()
    variantes = Table("variante", metadata, autoload_with=conexao)
    referencias = Table("referencia_externa", metadata, autoload_with=conexao)
    ids = {}

    for carta in expansao.cards:
        chave_carta = f"{expansao.id}/{carta.id}"
        impressao_id = ids_impressoes[chave_carta]

        for variante in carta.variants:
            chave = f"{chave_carta}/{variante.id}"
            identidade = {
                "impressao_id": impressao_id,
                "acabamento": variante.acabamento,
                "extras_fabrica": [],
                "discriminador": "base",
            }

            referencia = conexao.execute(
                select(referencias.c.variante_id, referencias.c.estado).where(
                    referencias.c.fonte == "CARDCORPUS",
                    referencias.c.namespace == "variants",
                    referencias.c.chave_externa == chave,
                )
            ).mappings().one_or_none()

            atual = conexao.execute(
                select(variantes).filter_by(**identidade).with_for_update()
            ).mappings().one_or_none()

            origem = {"finish": variante.finish}
            if variante.role is not None:
                origem["role"] = variante.role

            if referencia is None:
                if atual is not None:
                    raise ValueError(
                        f"Variante existente sem correspondência segura: {chave!r}."
                    )

                variante_id = conexao.execute(
                    variantes.insert().values(
                        **identidade,
                        imagem_url=variante.imagem_url,
                        estado="CONFIRMADA",
                        proveniencia={"CARDCORPUS": origem},
                    ).returning(variantes.c.id)
                ).scalar_one()

                conexao.execute(
                    referencias.insert().values(
                        fonte="CARDCORPUS",
                        namespace="variants",
                        chave_externa=chave,
                        variante_id=variante_id,
                        estado="VALIDADA",
                        validada_em=sa_func.now(),
                    )
                )
            else:
                if (
                    referencia["estado"] != "VALIDADA"
                    or atual is None
                    or referencia["variante_id"] != atual["id"]
                ):
                    raise ValueError(f"Conflito de identidade da variante: {chave!r}.")

                variante_id = atual["id"]
                mudancas = {}

                if variante.imagem_url is not None and variante.imagem_url != atual["imagem_url"]:
                    mudancas["imagem_url"] = variante.imagem_url

                proveniencia = dict(atual["proveniencia"])
                origem_anterior = proveniencia.get("CARDCORPUS", {})
                origem_atual = {**origem_anterior, **origem}
                if origem_atual != origem_anterior:
                    proveniencia["CARDCORPUS"] = origem_atual
                    mudancas["proveniencia"] = proveniencia

                if mudancas:
                    conexao.execute(
                        variantes.update()
                        .where(variantes.c.id == variante_id)
                        .values(atualizada_em=sa_func.now(), **mudancas)
                    )

            ids[chave] = variante_id

    return ids