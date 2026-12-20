import math

import numpy as np

from scripts.video import aprovado, regras
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.conferir.imagem import COLUNAS, LINHAS
from scripts.video.conferir.uma_fonte import cena_do_astra
from scripts.video.montar import desenho
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.pecas import motion_cheio
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.velocidade import saida

NOME = "14 mapa e motion juntos em toda cena de mapa"
FOLGA = 1e-6


def caixa_da_peca(P, e):
    d = e["d"]
    w, h = (d["largura"], d["altura"]) if d.get("tipo") == "video" else desenho.imagem_de(d, P.raiz).size
    x, y = (e["x"] - w / 2, e["y"] - h / 2) if e["centro"] else (e["x"], e["y"])
    return (x, y, x + w, y + h)


def entradas_do_motion(P, m):
    q = P.pd.quadro
    todo = (0, 0, q.largura, q.altura)
    entradas = [(saida(P, m["a"]), todo, float(m.get("fundido", 0.0)))] if m["painel"] else []
    return entradas + [(saida(P, e["t"]), caixa_da_peca(P, e), float(e["dur"])) for e in m["els"]]


def mudou_na_area(im, caixa, janela, tamanho):
    celulas, taxa = np.asarray(im["celulas"]), im["taxa"]
    x0, y0, x1, y1 = caixa
    c0, c1 = max(0, int(x0 / tamanho[0] * COLUNAS)), min(COLUNAS, math.ceil(x1 / tamanho[0] * COLUNAS))
    l0, l1 = max(0, int(y0 / tamanho[1] * LINHAS)), min(LINHAS, math.ceil(y1 / tamanho[1] * LINHAS))
    i0, i1 = max(0, int(janela[0] * taxa)), min(len(celulas), int(janela[1] * taxa) + 1)
    if c1 <= c0 or l1 <= l0 or i1 <= i0:
        return False
    return bool((celulas[i0:i1, l0:l1, c0:c1] > LIMITES["parada"]["celula_fracao"]).any())


def aparece_no_video(P, im, m):
    lim, q = LIMITES["mapa_e_motion"], P.pd.quadro
    return any(mudou_na_area(im, caixa, (t - lim["antes_s"], t + dur + lim["depois_s"]), (q.largura, q.altura)) for t, caixa, dur in entradas_do_motion(P, m))


def cenas_do_plano(P, im):
    segs = pecas_no_video(P)
    de_mapa, revelacao = LIMITES["parada"]["telas_de_mapa"], revelacoes(P)
    _, cheio = motion_cheio(P, segs)
    cenas = {}
    for s in segs:
        d = cenas.setdefault(s["cena"], {"total": 0.0, "mapa": 0.0, "motions": set(), "coberturas": set()})
        d["total"] += s["v1"] - s["v0"]
        d["mapa"] += s["v1"] - s["v0"] if P.telas[s["tela"]].get("conta_como", s["tela"]) in de_mapa else 0.0
        d["motions"].update(s.get("mot", []))
        if s.get("cob") is not None:
            d["coberturas"].add(s["cob"])
    for cena, d in cenas.items():
        d["revelacao"] = len(revelacao.get(cena, {}).get("els", [])) + sum(len(P.coberturas[i]["els"]) for i in d["coberturas"])
        d["cheio"] = cheio.get(cena, 0.0)
        d["astra"] = cena_do_astra(P.cenas.get(cena, {}))
        d["no_plano"] = [P.motions[i]["nome"] for i in sorted(d["motions"])]
        d["no_video"] = [P.motions[i]["nome"] for i in sorted(d["motions"]) if aparece_no_video(P, im, P.motions[i])]
    return cenas


def faltas_da_cena(d):
    if d.get("astra"):
        return []
    if not d["revelacao"] and not d["no_video"]:
        return ["nem revelação do mapa original nem motion"]
    if not d["revelacao"]:
        return ["só motion: nenhuma peça de revelação do mapa original"]
    if d["no_video"]:
        return []
    return ["só revelação: " + (f"os motions {', '.join(d['no_plano'])} estão na lista de cortes e não aparecem no vídeo" if d["no_plano"] else "nenhum motion")]


def problemas_da_cena(d, teto):
    achados = faltas_da_cena(d)
    if d["cheio"] > teto + FOLGA:
        achados.append(f"o motion em tela cheia toma {d['cheio']:.0%} da cena (o teto é {teto:.0%})")
    return achados


def abertura_e_fecho(cenas):
    return {min(cenas), max(cenas)} if cenas else set()


def avaliar(cenas, teto, removidas):
    achados, conferidas, tiradas = [], 0, 0
    fora = abertura_e_fecho(cenas)
    for cena, d in sorted(cenas.items()):
        if cena in fora:
            continue
        if d["mapa"] < LIMITES["mapa_e_motion"]["mapa_fracao_da_cena"] * d["total"] - FOLGA:
            continue
        problemas = problemas_da_cena(d, teto)
        if problemas and f"mapa-e-motion/cena-{cena}" in removidas:
            tiradas += 1
        elif problemas:
            achados.append(f"cena {cena} ({mmss(d['total'])} de cena, {d['revelacao']} peças de revelação, {len(d['no_video'])} motions no vídeo): " + "; ".join(problemas))
        else:
            conferidas += 1
    return achados, conferidas, tiradas


def removidas_do_dono(c):
    if not c.op.aprovado:
        return set()
    try:
        return aprovado.ler(c.op.aprovado).removidos()
    except ValueError:
        return set()


def conferir_mapa_e_motion(c, im):
    if c.parte is None:
        c.rel.sem_medida("estilo", NOME, "sem a lista de cortes (--parte) não sei onde estão as cenas de mapa")
        return
    try:
        cenas = cenas_do_plano(c.parte, im)
    except (ErroDeMontagem, OSError) as erro:
        c.rel.sem_medida("estilo", NOME, f"a lista de cortes não fecha: {erro}")
        return
    teto = c.parte.pd.regras.motion_cheio
    achados, conferidas, tiradas = avaliar(cenas, teto, removidas_do_dono(c))
    sobra = f", {tiradas} tirada(s) pelo dono em remocoes" if tiradas else ""
    fora = sorted(abertura_e_fecho(cenas))
    sobra += f"; cena de abertura/fecho: fora (cena{'s' if len(fora) > 1 else ''} {' e '.join(map(str, fora))})" if fora else ""
    registrar = c.rel.trava_experimental if regras.experimental("mapa-e-motion") else c.rel.trava
    registrar("estilo", NOME, achados, f"as {conferidas} cenas de mapa têm revelação e motion, com o motion em tela cheia até {teto:.0%} da cena{sobra}")
