import argparse
import sys
from pathlib import Path

from time import perf_counter

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_engine
from app.modules.catalogo.importacao import resolver_variantes_cardcorpus

import httpx
from pydantic import ValidationError

from app.integrations.cardcorpus import consultar_expansao_151, ler_expansao_local


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Importa a expansão física 151 em português."
    )
    origem = parser.add_mutually_exclusive_group(required=True)
    origem.add_argument("--arquivo", type=Path, help="Caminho do JSON local")
    origem.add_argument("--http", action="store_true", help="Consultar o CardCorpus")
    args = parser.parse_args()
    inicio = perf_counter()

    try:
        if args.arquivo is not None:
            expansao = ler_expansao_local(args.arquivo)
        else:
            with httpx.Client() as cliente:
                expansao = consultar_expansao_151(cliente)
    except (OSError, httpx.HTTPError, ValidationError) as erro:
        print(f"Falha ao ler a expansão: {erro}", file=sys.stderr)
        return 1

    cartas = len(expansao.cards)
    variantes = sum(len(carta.variants) for carta in expansao.cards)
    recebidos = {
        "serie": 1,
        "expansao": 1,
        "carta": cartas,
        "impressao": cartas,
        "variante": variantes,
        "referencia_externa": 2 + cartas + variantes,
    }

    try:
        with get_engine().begin() as conexao:
            if conexao.scalar(text("SHOW track_counts")) != "on":
                raise ValueError("O PostgreSQL precisa de track_counts ativo para o resumo.")

            resolver_variantes_cardcorpus(conexao, expansao)

            linhas = conexao.execute(text("""
                SELECT relname, n_tup_ins, n_tup_upd
                FROM pg_stat_xact_user_tables
                WHERE schemaname = current_schema()
            """))
            operacoes = {
                nome: (inseridos, alterados)
                for nome, inseridos, alterados in linhas
            }

            resumo = {}
            for entidade, total in recebidos.items():
                if entidade not in operacoes:
                    raise ValueError(f"Contadores indisponíveis para {entidade}.")

                inseridos, alterados = operacoes[entidade]
                inalterados = total - inseridos - alterados
                if inalterados < 0:
                    raise ValueError(f"Contagem incompatível para {entidade}.")

                resumo[entidade] = (total, inseridos, alterados, inalterados)

    except (SQLAlchemyError, ValueError) as erro:
        duracao = perf_counter() - inicio
        print(f"Carga sem confirmação de commit após {duracao:.2f}s: {erro}", file=sys.stderr)
        return 1

    print(f"Expansão: {expansao.id}")
    print(f"{'Entidade':<20} {'Recebidos':>10} {'Inseridos':>10} "
          f"{'Alterados':>10} {'Inalterados':>12}")
    for entidade, (total, inseridos, alterados, inalterados) in resumo.items():
        print(f"{entidade:<20} {total:>10} {inseridos:>10} "
              f"{alterados:>10} {inalterados:>12}")

    print(f"Commit confirmado. Duração total: {perf_counter() - inicio:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())