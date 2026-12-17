import json
import os

ATRIBUICOES = {
    "serie": "software-factory",
    "workers": {"home-roteiro-a": {"parte": 1, "etapa": "roteiro"}, "home-edicao-a": {"parte": 2, "etapa": "edicao"}, "home-edicao-b": {"parte": 2, "etapa": "edicao"}},
    "ferramenta": ["home-trava"],
}
TABELA = {
    "aviso": "estimativa de teste",
    "cambio_brl": 5.0,
    "cache_lido": 0.1,
    "cache_escrito": 1.25,
    "modelos": {"claude-opus-5-5": {"entrada": 5.0, "saida": 25.0}, "claude-fable-5-2": {"igual_a": "claude-opus-5-5"}, "gpt-6.3-astra": None},
}
CONFIG = (TABELA, ATRIBUICOES)
UM_MILHAO = {"entrada": 1_000_000, "saida": 1_000_000, "cache_lido": 1_000_000, "cache_escrito": 1_000_000}


def metrica(worker, aberto, minutos=60, modelo="claude-bridge/claude-opus-5-5", **mais):
    base = {"entrada": 100, "saida": 200, "cache_lido": 300, "cache_escrito": 400, "inicio": "2026-12-17T09:00:00.000Z", "fim": "2026-12-17T10:00:00.000Z"}
    return {"worker": worker, "aberto": aberto, "minutos": minutos, "modelo": modelo, **base, **mais}


def escrever_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)


def escrever_jsonl(caminho, linhas):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("".join(json.dumps(linha) + "\n" for linha in linhas))


def estado(pasta, metricas, frentes=None, cota=None):
    escrever_jsonl(os.path.join(pasta, "metricas.jsonl"), metricas)
    for worker, frente in (frentes or {}).items():
        escrever_json(os.path.join(pasta, worker, "meta.json"), {"frente": frente})
    if cota:
        escrever_json(os.path.join(pasta, "_cota.json"), cota)
    return pasta


def cota(usado=20, reset="2026-12-24T06:00:00Z"):
    return {"janelas": {"5h": None, "7d": {"usado": usado, "reset": reset, "status": "allowed"}}}


def sessao(parte=1, etapa="roteiro", **mais):
    linha = {"quando": "2026-12-17T10:00:00+00:00", "serie": "software-factory", "parte": parte, "etapa": etapa, "tipo": "sessao", "quem": "agente",
             "ferramenta": "video 0.1.0", "worker": "home-x", "modelo": "claude-opus-5-5", "aberto": "a1", "horas": 1.0, "tokens": 1000,
             "preco": "lista", "custo_usd": 2.0, "custo_brl": 10.0}
    linha.update(mais)
    return linha


def gravar_parte(raiz, numero, linhas, serie="software-factory"):
    escrever_jsonl(os.path.join(raiz, serie, f"parte-{numero}", "registro.jsonl"), linhas)
    return os.path.join(raiz, serie)


def comentario(parte, nivel="dono", etapa="revisao"):
    return {"quando": "2026-12-17T11:00:00+00:00", "serie": "software-factory", "parte": parte, "etapa": etapa, "tipo": "comentario", "quem": "dono",
            "ferramenta": "video 0.1.0", "nivel": nivel, "texto": "x"}


def regra(parte, destino="trava"):
    return {"quando": "2026-12-17T12:00:00+00:00", "serie": "software-factory", "parte": parte, "etapa": "retro", "tipo": "regra", "quem": "agente",
            "ferramenta": "video 0.1.0", "destino": destino}


def versao(parte, duracao_s, quando="2026-12-17T13:00:00+00:00"):
    return {"quando": quando, "serie": "software-factory", "parte": parte, "etapa": "edicao", "tipo": "versao", "quem": "agente",
            "ferramenta": "video 0.1.0", "arquivo": "v.mp4", "duracao_s": duracao_s}


def presenca(parte, etapa, horas):
    return {"quando": "2026-12-17T14:00:00+00:00", "serie": "software-factory", "parte": parte, "etapa": etapa, "tipo": "presenca", "quem": "dono",
            "ferramenta": "video 0.1.0", "fonte": "t.jsonl", "horas": horas}


def raiz_de_exemplo(raiz):
    gravar_parte(raiz, 1, [sessao(1, "roteiro", custo_usd=10.0, custo_brl=50.0, horas=2.0, tokens=1000), comentario(1), comentario(1), regra(1), versao(1, 360),
                           presenca(1, "ensaio", 3.0)])
    return gravar_parte(raiz, 2, [sessao(2, "roteiro", custo_usd=5.0, custo_brl=25.0, horas=1.0, tokens=500, cota_7d_pct=2.0), comentario(2), versao(2, 420),
                                  presenca(2, "ensaio", 1.5)])
