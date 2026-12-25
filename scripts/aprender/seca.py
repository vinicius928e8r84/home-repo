from collections import Counter
from datetime import timedelta

from scripts.aprender import atualizada, banco, fontes, modelo, regras

DIAS_RECENTES = 14


def _tokens(texto):
    return len(texto) // modelo.LETRAS_POR_TOKEN


def _das_regras(unidades, ideias):
    return sum(_tokens(regras.pedido("geral", lote, [], ideias)) for lote in regras.lotes_de(unidades))


def medir(leitura):
    unidades, barradas = fontes.triagem(leitura)
    regras.gravar(leitura.pasta / "voz/seca.jsonl", unidades)
    hoje = atualizada.dia_do_dono(leitura.pasta, leitura.agora)
    recentes = [u for u in unidades if u["data"] >= str(hoje - timedelta(days=DIAS_RECENTES))]
    ideias = banco.ja_propostas(leitura.pasta)
    return {
        "iriam": dict(Counter(u["origem"] for u in unidades).most_common()),
        "barradas": {f"{origem}: {motivo}": vezes for (origem, motivo), vezes in sorted(barradas.items())},
        "tokens_estimados": _das_regras(unidades, ideias),
        "tokens_por_dia": _das_regras(recentes, ideias) // DIAS_RECENTES,
    }
