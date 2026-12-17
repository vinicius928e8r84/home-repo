import glob
import json
import re
from types import SimpleNamespace

from scripts.video.montar.base import caminho_de, mmss
from scripts.video.montar.fonte import Fonte
from scripts.video.montar.plano import palavras_no_corte, plano
from scripts.video.montar.texto import conteudo, melhor_janela
from scripts.video.montar.velocidade import saida

CABECA = ["| Cena | Frase do roteiro | No corte | Onde | Nas gravações |", "|---|---|---|---|---|"]


def _juntar_frases(texto):
    juntas = []
    for fr in re.split(r"(?<=[.?!])\s+", texto.strip()):
        if juntas and (len(set(conteudo(fr))) < 3 or len(set(conteudo(juntas[-1]))) < 3):
            juntas[-1] += " " + fr
        else:
            juntas.append(fr)
    return juntas


def _falas_gravadas(P):
    arq = P.cfg.get("roteiro")
    if not arq:
        return []
    rot = json.loads(caminho_de(P.raiz, arq).read_text(encoding="utf-8"))
    return [(int(c), fala) for c, cena in rot["cenas"].items() if int(c) in P.cenas and not P.cenas[int(c)].get("nao_gravada") for fala in cena["falas"]]


def frases_do_roteiro(P):
    return [(c, fala["titulo"], fr) for c, fala in _falas_gravadas(P) for fr in _juntar_frases(fala["texto"])]


def marcas_do_roteiro(P):
    return [(c, tipo, texto) for c, fala in _falas_gravadas(P) for tipo, chave in (("âncora", "ancoras"), ("piada", "piadas")) for texto in fala.get(chave, [])]


def _com_trecho(P, nome):
    return any(t["fonte"] == nome for t in P.trechos)


def _cenas_das_vizinhas(P, grav, nomes, i):
    antes = next((grav[m][2] for m in reversed(nomes[:i]) if _com_trecho(P, m)), set())
    depois = next((grav[m][2] for m in nomes[i + 1:] if _com_trecho(P, m)), set())
    return antes | depois


def _gravacoes(P):
    grav = {}
    for g in P.cfg.get("gravacoes", []):
        for v in sorted(glob.glob(g)):
            f = Fonte(v, P.raiz)
            if (f.pasta / "palavras.json").exists():
                grav[f.nome] = [f, [conteudo(w["w"]) for w in f.palavras], {t["cena"] for t in P.trechos if t["fonte"] == f.nome}]
    nomes = sorted(grav)
    for i, n in enumerate(nomes):
        if not grav[n][2]:
            grav[n][2] = _cenas_das_vizinhas(P, grav, nomes, i)
    return grav


def _contexto(P):
    segs, _ = plano(P)
    pal = palavras_no_corte(P)
    por_cena = {}
    for i, w in enumerate(pal):
        por_cena.setdefault(w["cena"], []).append(i)
    return SimpleNamespace(P=P, segs=segs, pal=pal, fluxo=[conteudo(w["w"]) for w in pal], por_cena=por_cena,
                           grav=_gravacoes(P), minimo=float(P.cfg.get("cobertura_minima", P.pd.regras.cobertura_minima)))


def _no_corte(x, c, alvo, jan):
    idx = x.por_cena.get(c, [])
    cob, i, j = melhor_janela(alvo, [x.fluxo[k] for k in idx], jan)
    onde = f"{mmss(saida(x.P, x.pal[idx[i]]['t']))} “{' '.join(x.pal[k]['w'] for k in idx[i:j])}”" if cob > 0 else "—"
    return cob, onde


def _nas_gravacoes(x, c, alvo, jan):
    mg = (0.0, None, 0, 0)
    for f, fl, cenas_da in x.grav.values():
        if c not in cenas_da:
            continue
        cg, a, b = melhor_janela(alvo, fl, jan)
        if cg > mg[0]:
            mg = (cg, f, a, b)
    return mg


def _achado(mg):
    cg, f, a, b = mg
    if f is None:
        return ""
    return f"{cg:.0%} em `{f.video.name}` {mmss(f.palavras[a]['s'])} “{' '.join(w['w'] for w in f.palavras[a:b])}”"


def _usado(x, mg):
    _, f, a, b = mg
    fps = x.P.pd.quadro.fps
    return f is not None and any(p["fonte"] == f.nome and p["f0"] / fps < f.palavras[b - 1]["e"] and (p["f0"] + p["n"]) / fps > f.palavras[a]["s"] for p in x.segs)


def _fora_do_corte(x, frase, dados):
    c, fr = frase
    cob, onde, mg = dados
    achado = _achado(mg)
    gravada = mg[1] is not None and mg[0] >= x.minimo
    if gravada and not _usado(x, mg):
        viol = f"cena {c}, “{fr}”: no corte só {cob:.0%} das palavras-chave ({onde}); gravada em {achado}"
        return viol, None, f"| {c} | {fr} | **{cob:.0%}** | {onde} | **gravada e fora do corte:** {achado} |"
    if gravada:
        return None, None, f"| {c} | {fr} | {cob:.0%} | {onde} | está no corte: {achado} |"
    aviso = f"cena {c}, “{fr}”: no corte só {cob:.0%} das palavras-chave ({onde}); o mais parecido nas gravações: {achado or 'nada'}"
    return None, aviso, f"| {c} | {fr} | **{cob:.0%}** | {onde} | não achei gravada (o mais parecido: {achado or 'nada'}) |"


def regra_frases(P):
    x = _contexto(P)
    viol, avisos, linhas = [], [], list(CABECA)
    for c, _, fr in frases_do_roteiro(P):
        alvo = set(conteudo(fr))
        if not alvo:
            continue
        rg = P.pd.regras
        jan = max(rg.janela_minima, int(rg.janela_por_palavra * len(fr.split())))
        cob, onde = _no_corte(x, c, alvo, jan)
        if cob >= x.minimo:
            linhas.append(f"| {c} | {fr} | {cob:.0%} | {onde} | |")
            continue
        v, a, linha = _fora_do_corte(x, (c, fr), (cob, onde, _nas_gravacoes(x, c, alvo, jan)))
        viol += [v] if v else []
        avisos += [a] if a else []
        linhas.append(linha)
    return viol, avisos, linhas
