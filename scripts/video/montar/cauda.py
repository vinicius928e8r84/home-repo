import json

from scripts.video.conferir import ultima_palavra

FOLGA_DO_CONSERTO = 0.04


def _ajuste(tr, m):
    return {"trecho": tr["num"], "inicio": tr["ini"], "muda": {"fim": round(ultima_palavra.segundos(m["ate"]) + FOLGA_DO_CONSERTO, 2)}}


def regra_cauda(P):
    viol, ajustes, sem = [], [], []
    for tr in ultima_palavra.trechos_do_original(P):
        try:
            m = ultima_palavra.cauda_do_trecho(P, tr)
        except OSError as erro:
            return [], [], [f"o som do original de {tr['fonte']} não está preparado ({erro.filename or erro}); rode o montar preparar"]
        if m is None:
            sem.append(f"trecho {tr['num']}: o fim passa do som do original")
        elif ultima_palavra.e_cauda(m):
            viol.append(ultima_palavra.achado(tr, m))
            ajustes.append(_ajuste(tr, m))
    return viol, ajustes, sem


def texto_da_cauda(achado):
    viol, ajustes, sem = achado
    txt = ["## Regra 8: a última palavra inteira", "",
           "Cada fim de trecho é medido no som do microfone do original com o mesmo código do `conferir` (trava `3 última palavra inteira`): se a fala volta logo depois do fim e fecha a frase, a cauda ficou de fora.", ""]
    txt += [f"- VIOLAÇÃO: {x}" for x in viol] or ["Nenhuma violação."]
    txt += [f"- Não medido: {x}" for x in sem]
    if ajustes:
        txt += ["", "Ajustes para colar em `ajustes` da lista de cortes (o fim novo é o da cauda mais 0,04 s):", ""] + [f"    {json.dumps(a, ensure_ascii=False)}" for a in ajustes]
    return txt + [""]
