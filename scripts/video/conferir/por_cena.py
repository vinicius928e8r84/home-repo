import hashlib
import json
from pathlib import Path

from scripts.video.conferir import cache
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.montar import final
from scripts.video.montar.filtro import clipe_de
from scripts.video.montar.velocidade import velocidade_em


def segundos(texto):
    h, m, s = texto.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def falas_da_legenda(c):
    op = getattr(c, "op", None)
    arq = Path(op.legendas) if getattr(op, "legendas", None) else c.parte.trab / "legendas.ass"
    texto = arq.read_text(encoding="utf-8") if arq.is_file() else ""
    achadas = []
    for linha in texto.splitlines():
        if linha.startswith("Dialogue:"):
            campos = linha.split(",", 9)
            achadas.append((segundos(campos[1]), segundos(campos[2]), linha))
    return achadas


def chave_da_cena(pecas, falas, janela, saida):
    ini, fim = janela
    fim_ = float("inf") if fim is None else fim
    legenda = [linha for a, b, linha in falas if a < fim_ and b > ini]
    corpo = [[p["clipe"], p["velocidade"]] for p in pecas], legenda, ini, fim, saida
    return hashlib.sha1(json.dumps(corpo, default=vars).encode("utf-8")).hexdigest()[:20]


def cenas_do_video(c):
    P = c.parte
    por = {}
    for s in pecas_no_video(P):
        peca = {**s, "clipe": clipe_de(P, s)[0].name, "velocidade": velocidade_em(P, s["t"])}
        por.setdefault(P.trechos[s["k"]]["cena"], []).append(peca)
    grupos = sorted(por.values(), key=lambda g: g[0]["v0"])
    inicios = [0.0] + [g[0]["v0"] for g in grupos[1:]]
    fins = inicios[1:] + [None]
    falas = falas_da_legenda(c)
    saida = [cache.assinatura_do_codigo(final), P.pd.codificacao]
    return [{"ini": a, "fim": b, "chave": chave_da_cena(g, falas, (a, b), saida)} for g, a, b in zip(grupos, inicios, fins)]


def cenas(c):
    return c.lembrar("cenas", lambda: cenas_do_video(c))


def na_janela(cena, a, b):
    return cena["ini"] < b and (cena["fim"] is None or cena["fim"] > a)


def lembrar(c, janela, fazer, dados):
    nome, extra, modulos = dados
    pasta = getattr(getattr(c, "op", None), "cache", "")
    if not pasta or c.parte is None:
        return fazer()
    chaves = [x["chave"] for x in cenas(c) if na_janela(x, *janela)]
    return cache.lembrar_json(pasta, (), (nome, chaves, extra, cache.assinatura_do_codigo(*modulos)), fazer)
