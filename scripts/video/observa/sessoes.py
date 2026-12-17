import json
import os

from scripts.video.observa import precos

ETAPAS = ("ideia", "roteiro", "ensaio", "gravacao", "takes", "motion", "edicao", "conferir", "revisao", "publicacao", "retro")
PARTE, FERRAMENTA, SEM_ATRIBUICAO = "parte", "ferramenta", "sem"


def ler_jsonl(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            linhas = arquivo.read().splitlines()
    except OSError:
        return []
    achadas = []
    for linha in linhas:
        try:
            achadas.append(json.loads(linha))
        except ValueError:
            continue
    return [a for a in achadas if isinstance(a, dict)]


def ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            achado = json.load(arquivo)
    except (OSError, ValueError):
        return {}
    return achado if isinstance(achado, dict) else {}


def carregar_atribuicoes(caminho=None):
    return ler_json(caminho or os.path.join(os.path.dirname(os.path.abspath(__file__)), "atribuicoes.json"))


def classificar(atribuicoes, worker, frente):
    exato = atribuicoes["workers"].get(worker)
    if exato:
        return {"destino": PARTE, "parte": exato["parte"], "etapa": exato["etapa"]}
    if any(worker.startswith(prefixo) for prefixo in atribuicoes["ferramenta"]):
        return {"destino": FERRAMENTA}
    if frente == "video":
        return {"destino": SEM_ATRIBUICAO}
    return None


def metricas_por_sessao(estado):
    unicas = {}
    for linha in ler_jsonl(os.path.join(estado, "metricas.jsonl")):
        if linha.get("worker") and linha.get("aberto"):
            unicas[(linha["worker"], linha["aberto"])] = linha
    return list(unicas.values())


def frente_de(estado, worker):
    return ler_json(os.path.join(estado, worker, "meta.json")).get("frente")


def numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else 0


def da_metrica(linha, destino, tabela):
    tokens = {campo: numero(linha.get(campo)) for campo in precos.CAMPOS}
    return {"worker": linha["worker"], "modelo": linha.get("modelo"), "inicio": linha.get("inicio"), "fim": linha.get("fim"),
            "aberto": linha["aberto"], "horas": round(numero(linha.get("minutos")) / 60, 3), **tokens,
            "tokens": sum(tokens.values()), "custo": precos.custo(tabela, linha.get("modelo"), tokens), **destino}


def levantar(estado, atribuicoes, tabela):
    achadas, sem_medida = [], []
    medidas = metricas_por_sessao(estado)
    for linha in medidas:
        destino = classificar(atribuicoes, linha["worker"], frente_de(estado, linha["worker"]))
        if destino:
            achadas.append(da_metrica(linha, destino, tabela))
    medidos = {linha["worker"] for linha in medidas}
    for nome in sorted(atribuicoes["workers"]):
        if nome not in medidos:
            sem_medida.append(nome)
    return achadas, sem_medida


def todas_as_sessoes(estado, tabela):
    return [da_metrica(linha, {"destino": "fora"}, tabela) for linha in metricas_por_sessao(estado)]
