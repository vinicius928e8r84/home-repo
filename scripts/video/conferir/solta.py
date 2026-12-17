import json

from scripts.video.conferir.base import LIMITES, ErroDeConferencia, mmss
from scripts.video.conferir.fala import melhor_trecho
from scripts.video.montar.texto import conteudo

L = LIMITES["soltas"]
CAMPOS = ("fonte", "texto", "de", "ate", "decisao", "quem", "motivo")
DECISOES = ("fica", "sai")
QUEM = ("garimpo", "dono")
VISTA = 70


def ler_decisoes(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        decisoes = dados["decisoes"]
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ErroDeConferencia(f"não consegui ler as decisões das falas soltas em {caminho}: {erro}") from erro
    if not isinstance(decisoes, list) or not all(isinstance(d, dict) for d in decisoes):
        raise ErroDeConferencia(f"{caminho}: decisoes deve ser uma lista de objetos")
    return decisoes


def vista(texto):
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= VISTA else texto[:VISTA].rstrip() + "…"


def rotulo(d):
    return f"{d.get('fonte', '?')} {mmss(d['de']) if isinstance(d.get('de'), (int, float)) else '?'} “{vista(d.get('texto', ''))}”"


def letras(texto):
    return sum(1 for c in str(texto) if c.isalpha())


def defeitos_da_decisao(d):
    faltam = [c for c in CAMPOS if d.get(c) in (None, "")]
    if faltam:
        return [f"{rotulo(d)}: falta {', '.join(faltam)}. Conserto: preencha o que falta na decisão"]
    achados = []
    if d["decisao"] not in DECISOES:
        achados.append(f"{rotulo(d)}: decisao “{d['decisao']}” não é {' nem '.join(DECISOES)}")
    if d["quem"] not in QUEM:
        achados.append(f"{rotulo(d)}: quem “{d['quem']}” não é {' nem '.join(QUEM)}")
    if letras(d["motivo"]) < L["letras_do_motivo"]:
        achados.append(f"{rotulo(d)}: motivo de menos de {L['letras_do_motivo']} letras. Conserto: escreva por que fica ou sai")
    if not all(isinstance(d[c], str) for c in ("fonte", "texto", "motivo")):
        achados.append(f"{rotulo(d)}: fonte, texto e motivo devem ser texto")
    if not all(isinstance(d[c], (int, float)) for c in ("de", "ate")) or not d["de"] < d["ate"]:
        achados.append(f"{rotulo(d)}: de e ate devem ser segundos do original, com ate depois de de")
    return achados


def defeitos_das_decisoes(decisoes):
    return [a for d in decisoes for a in defeitos_da_decisao(d)]


def cobre_o_centro(decisoes, a, z):
    centro = (a + z) / 2
    return any(d["de"] <= centro <= d["ate"] for d in decisoes)


def descobertas(solta, decisoes):
    dela = [d for d in decisoes if d.get("fonte") == solta["fonte"] and all(isinstance(d.get(c), (int, float)) for c in ("de", "ate"))]
    corridas, corrida = [], []
    for tempo in solta["tempos"]:
        if cobre_o_centro(dela, tempo[0], tempo[1]):
            corridas, corrida = corridas + [corrida], []
        else:
            corrida = corrida + [tempo]
    return [c for c in corridas + [corrida] if len(c) >= L["palavras_minimas"]]


def aviso_da_solta(solta, corrida):
    a, z = corrida[0][0], corrida[-1][1]
    resto = "" if len(corrida) == len(solta["tempos"]) else f"; é o que sobra da fala de {mmss(solta['de'])}–{mmss(solta['ate'])}, que as decisões só cobrem em parte"
    nome = rotulo({"fonte": solta["fonte"], "de": a, "texto": " ".join(t[2] for t in corrida)})
    return f"{nome} ({mmss(a)}–{mmss(z)}, cena {solta['cena'] or '?'}): fala solta sem decisão{resto}. Conserto: registre fica ou sai, quem decidiu e o motivo"


def sem_decisao(soltas, decisoes):
    return [aviso_da_solta(s, corrida) for s in soltas for corrida in descobertas(s, decisoes)]


def fica(decisoes):
    return [d for d in decisoes if d.get("decisao") == "fica" and not defeitos_da_decisao(d)]


def palavras_da_fala(d, palavras):
    return [p for p in palavras.get(d["fonte"], []) if d["de"] <= (p["s"] + p["e"]) / 2 <= d["ate"]]


def no_trecho(palavra, trechos, fonte):
    centro = (palavra["s"] + palavra["e"]) / 2
    return any(t["fonte"] == fonte and t["inicio"] <= centro <= t["fim"] for t in trechos)


def cobertura_na_lista(d, trechos, palavras):
    ditas = palavras_da_fala(d, palavras)
    if not ditas:
        return None
    return sum(1 for p in ditas if no_trecho(p, trechos, d["fonte"])) / len(ditas)


def fica_fora_da_lista(decisoes, trechos, palavras, minimo):
    achados = []
    for d in fica(decisoes):
        cobertura = cobertura_na_lista(d, trechos, palavras)
        if cobertura is None:
            achados.append(f"{rotulo(d)}: nenhuma palavra ouvida na gravação entre de e ate. Conserto: confira o tempo da decisão")
        elif cobertura < minimo:
            achados.append(
                f"{rotulo(d)}: marcada para ficar e só {cobertura:.0%} das palavras dela estão na lista de cortes (mínimo {minimo:.0%}). "
                "Conserto: ponha a fala na lista de cortes, ou mude a decisão para sai com o motivo"
            )
    return achados


def cobertura_no_video(d, ouvidas):
    alvo = list(dict.fromkeys(conteudo(d["texto"])))
    if not alvo or not ouvidas:
        return 0.0
    janela = max(LIMITES["fala"]["janela_minima"], int(LIMITES["fala"]["janela_por_palavra"] * len(d["texto"].split())))
    return melhor_trecho(alvo, [conteudo(p["palavra"]) for p in ouvidas], janela)[0]


def fica_fora_do_video(pares, minimo):
    return [
        f"{rotulo(d)}: marcada para ficar e só {cobertura:.0%} das palavras-chave dela estão no som do vídeo, onde a lista de cortes a põe (mínimo {minimo:.0%}). "
        "Conserto: confira a montagem da fala"
        for d, ouvidas in pares
        for cobertura in [cobertura_no_video(d, ouvidas)]
        if cobertura < minimo
    ]
