import os

from scripts.video.montar.base import ErroDeMontagem, caminho_de, norm
from scripts.video.montar.texto import conteudo, melhor_janela
from scripts.video.voz import ler_prosodia
from scripts.video.voz_marcas import chave

ARQUIVO = "prosodia.json"
BORDA = 3


def caminho_da_prosodia(P):
    pedido = P.cfg.get("prosodia")
    if pedido:
        return caminho_de(P.raiz, pedido), True
    roteiro = P.cfg.get("roteiro")
    if roteiro:
        return caminho_de(P.raiz, roteiro).with_name(ARQUIVO), False
    return None, False


def ler(P):
    caminho, explicito = caminho_da_prosodia(P)
    if caminho is None or not (explicito or os.path.exists(caminho)):
        return []
    if not os.path.exists(caminho):
        raise ErroDeMontagem(f"nao achei o mapa de prosodia {caminho}")
    try:
        entradas = ler_prosodia(str(caminho), True)
    except SystemExit as erro:
        raise ErroDeMontagem(str(erro)) from None
    return [e for e in entradas if isinstance(e, dict) and isinstance(e.get("frase"), str) and isinstance(e.get("forte"), list)]


def _onde_esta(seq, forte, faixa):
    alvo = [norm(x) for x in forte.split() if norm(x)]
    de, ate = faixa
    for i in range(max(0, de), min(len(seq), ate) - len(alvo) + 1):
        if alvo and seq[i:i + len(alvo)] == alvo:
            return range(i, i + len(alvo))
    return range(0)


def _marcar_forte(pal, forte, janela):
    seq = [norm(w["w"]) for w in pal]
    a, b = janela
    achou = _onde_esta(seq, forte, (a, b)) or _onde_esta(seq, forte, (a - BORDA, b + BORDA))
    for i in achou:
        pal[i]["forte"] = True
    return len(achou)


def _marcar_frase(pal, entrada, contexto):
    fluxo, rg = contexto
    alvo = set(conteudo(chave(entrada["frase"])))
    if not alvo:
        return 0
    jan = max(rg.janela_minima, int(rg.janela_por_palavra * len(entrada["frase"].split())))
    cob, a, b = melhor_janela(alvo, fluxo, jan)
    if cob < rg.cobertura_minima:
        return 0
    return sum(_marcar_forte(pal, f, (a, b)) for f in entrada["forte"] if isinstance(f, str))


def marcar_fortes(P, pal):
    entradas = ler(P)
    if not entradas:
        return None
    contexto = ([conteudo(w["w"]) for w in pal], P.pd.regras)
    achadas = [_marcar_frase(pal, e, contexto) for e in entradas]
    return len(entradas), sum(1 for n in achadas if n)
