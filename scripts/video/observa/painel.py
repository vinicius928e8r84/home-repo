import os
from datetime import datetime

from scripts.video.observa import painel_html, precos, resumo, sessoes


class ErroDoPainel(Exception):
    def __init__(self, motivos):
        super().__init__("; ".join(motivos))
        self.motivos = motivos


def fora_das_partes(estado, atribuicoes, tabela):
    if not estado:
        achadas, sem_medida = [], []
    else:
        achadas, sem_medida = sessoes.levantar(estado, atribuicoes, tabela)
    ferramenta = [s for s in achadas if s["destino"] == sessoes.FERRAMENTA]
    soma = {"sessoes": len(ferramenta), "tokens": sum(s["tokens"] for s in ferramenta), "horas": sum(s["horas"] for s in ferramenta),
            "custo_usd": sum(s["custo"]["usd"] or 0 for s in ferramenta), "custo_brl": sum(s["custo"]["brl"] or 0 for s in ferramenta)}
    sem_atribuicao = sorted({s["worker"] for s in achadas if s["destino"] == sessoes.SEM_ATRIBUICAO})
    return {"ferramenta": soma, "sem_atribuicao": sem_atribuicao, "sem_medida": sem_medida}


def gerar(raiz_da_serie, estado=None, config=None, gerado=None):
    tabela, atribuicoes = config or (precos.carregar(), sessoes.carregar_atribuicoes())
    partes = resumo.ler_partes(raiz_da_serie)
    if not partes:
        raise ErroDoPainel([f"{raiz_da_serie}: nenhuma pasta parte-<n> com registro.jsonl"])
    motivos = resumo.problemas(partes)
    if motivos:
        raise ErroDoPainel(motivos)
    agregado = resumo.agregar(partes)
    fora = fora_das_partes(estado, atribuicoes, tabela)
    return painel_html.pagina(agregado, resumo.comparar(agregado), fora, (tabela, gerado or datetime.now().astimezone().isoformat(timespec="minutes")))


def gravar(texto, caminho):
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(texto)
