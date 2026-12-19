from statistics import median

import numpy as np

from scripts.video.montar.base import mmss, norm
from scripts.video.montar.frases import marcas_do_roteiro
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import palavras_em
from scripts.video.montar.texto import fim_de_frase
from scripts.video.montar.velocidade import saida

CELULA = 100.0
PALAVRAS_MINIMAS = 6
PREFIXO_MINIMO = 3
PREFIXO_SOBRA = 2


def _tocado(s, fps):
    a, b = s["f0"] / fps, (s["f0"] + s["n"]) / fps
    return a, min(b, s["tom"]) if s.get("tom") is not None else b


def _com_pontuacao(escritas, w):
    for x in escritas:
        if norm(x["w"]) == norm(w["w"]) and abs(x["s"] - w["s"]) < 0.2:
            return x["w"]
    return w["w"]


def _com_voz(f, ref, a, b):
    x = f.db[int(round(a * CELULA)):int(round(b * CELULA))]
    return int((x >= ref).sum()) >= 2


def fluxo(P, segs):
    fps, saida_, refs = P.pd.quadro.fps, [], {}
    escritas = {t["i"]: P.palavras_do(t) for t in P.trechos}
    for i, s in enumerate(segs):
        a, b = _tocado(s, fps)
        f = P.fontes[s["fonte"]]
        ref = refs.setdefault(s["fonte"], float(np.percentile(f.db, 97)) - P.pd.regras.silencio_abaixo_db)
        for w in f.palavras:
            d = w["e"] - w["s"]
            if d > 0 and min(b, w["e"]) - max(a, w["s"]) >= 0.5 * d and _com_voz(f, ref, max(a, w["s"]), min(b, w["e"])):
                escrita = _com_pontuacao(escritas[s["k"]], w)
                saida_.append({"w": escrita, "n": norm(w["w"]), "s": w["s"], "e": w["e"], "t": s["t"] + max(0.0, w["s"] - a), "peca": i, "k": s["k"]})
    return saida_


def _mesma_fala(x, y):
    return x["peca"] == y["peca"] and y["s"] < x["e"] - 0.1


def _dito_duas_vezes(ws, i, n):
    a, b = ws[i:i + n], ws[i + n:i + 2 * n]
    if [x["n"] for x in a] != [x["n"] for x in b] or not all(x["n"] for x in a):
        return False
    if fim_de_frase(a[-1]["w"]) or _mesma_fala(a[-1], b[0]):
        return False
    return n > 1 or a[0]["peca"] != b[0]["peca"]


def _prefixo(x, y):
    return len(x["n"]) >= PREFIXO_MINIMO and len(y["n"]) - len(x["n"]) >= PREFIXO_SOBRA and y["n"].startswith(x["n"]) and not _mesma_fala(x, y)


def reinicios(P, ws):
    saida_, vistos = [], set()
    for n in (3, 2, 1):
        for i in range(len(ws) - 2 * n + 1):
            if _dito_duas_vezes(ws, i, n) and not any(j in vistos for j in range(i, i + 2 * n)):
                vistos.update(range(i, i + 2 * n))
                dito = " ".join(x["w"] for x in ws[i:i + n])
                saida_.append(f"{mmss(saida(P, ws[i]['t']))}: “{dito}” dito duas vezes seguidas (trecho {ws[i]['k'] + 1} e {ws[i + n]['k'] + 1}); corte o primeiro ou troque a tomada")
    for x, y in zip(ws, ws[1:]):
        if _prefixo(x, y):
            saida_.append(f"{mmss(saida(P, x['t']))}: reinício “{x['w']}” → “{y['w']}” (trecho {x['k'] + 1}); a palavra recomeça sem pausa, troque a tomada")
    return sorted(saida_)


def ritmo(P, segs):
    pal = palavras_em(P, segs)
    linhas = []
    for t in P.trechos:
        ws = [w for w in pal if w["k"] == t["i"]]
        if len(ws) >= PALAVRAS_MINIMAS:
            d = saida(P, ws[-1]["e"]) - saida(P, ws[0]["t"])
            linhas.append((t, len(ws) / d * 60 if d > 0 else 0.0, float(t.get("velocidade", P.pd.ritmo.velocidade))))
    if not linhas:
        return [], "sem trechos com palavras bastantes"
    med, rg = median(x[1] for x in linhas), P.pd.regras
    achados = []
    for t, ppm, v in linhas:
        r = ppm / med
        if r < rg.ppm_minimo or r > rg.ppm_maximo:
            lado = "lento" if r < 1 else "rápido"
            conserto = f"a aceleração que o levaria à mediana é {v / r:.2f} vez (teto {rg.aceleracao_teto:.2f})"
            achados.append(f"trecho {t['i'] + 1} (cena {t['cena']}): {ppm:.0f} palavras por minuto ouvidas, {r:.2f} da mediana ({med:.0f}), {lado} demais com {v:.2f} vez; {conserto}")
    return achados, f"{len(linhas)} trechos, mediana {med:.0f} palavras por minuto ouvidas"


def _quietos(P, segs):
    fps, cel, tam = P.pd.quadro.fps, [], [0]
    refs = {}
    for i, s in enumerate(segs):
        f = P.fontes[s["fonte"]]
        if s["fonte"] not in refs:
            refs[s["fonte"]] = float(np.percentile(f.db, 97)) - P.pd.regras.silencio_abaixo_db
        a, b = _tocado(s, fps)
        x = f.db[int(round(a * CELULA)):int(round((s["f0"] + s["n"]) / fps * CELULA))] < refs[s["fonte"]]
        x = x.copy()
        x[int(round(b * CELULA)) - int(round(a * CELULA)):] = True
        cel.append(x)
        tam.append(tam[-1] + len(x))
    return np.concatenate(cel), np.array(tam)


def _corridas(cel):
    ant = np.concatenate(([False], cel, [False]))
    d = np.diff(ant.astype(np.int8))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _ancoras(P):
    fim = set()
    for _, _, texto in marcas_do_roteiro(P):
        ts = [norm(x) for x in texto.split() if norm(x)]
        if ts:
            fim.add(ts[-1])
    return fim


def silencios(P, segs, ws):
    cel, comeco = _quietos(P, segs)
    ancoras = _ancoras(P)
    na_frase, na_troca = [], []
    for a, b in _corridas(cel):
        if b >= len(cel):
            continue
        i0, i1 = int(np.searchsorted(comeco, a, "right")) - 1, int(np.searchsorted(comeco, b - 1, "right")) - 1
        t0 = segs[i0]["t"] + (a - comeco[i0]) / CELULA
        t1 = segs[i1]["t"] + (b - comeco[i1]) / CELULA
        dur = saida(P, t1) - saida(P, t0)
        antes = [w for w in ws if w["t"] <= t0]
        troca = len({(segs[j]["cena"], segs[j]["tela"]) for j in range(i0, i1 + 1)}) > 1
        maximo = P.pd.regras.silencio_na_troca if troca else P.pd.regras.silencio_na_frase
        if dur <= maximo or (antes and antes[-1]["n"] in ancoras and fim_de_frase(antes[-1]["w"])):
            continue
        texto = f"{mmss(saida(P, t0))}: {dur:.2f} s de silêncio (o limite é {maximo:.2f} s) entre os trechos {segs[i0]['k'] + 1} e {segs[i1]['k'] + 1}"
        (na_troca if troca else na_frase).append(texto + (" com troca de cena ou de tela" if troca else ""))
    return na_frase, na_troca


def fim_do_video(P, segs):
    t = P.trechos[-1]
    fim_som = P.medida(t)["fim_som"]
    fps = P.pd.quadro.fps
    ultimo = [s for s in segs if s["k"] == t["i"]][-1]
    fim = (ultimo["f0"] + ultimo["n"]) / fps
    plano_t = ultimo["t"] + (fim - ultimo["f0"] / fps)
    ponto = ultimo["t"] + max(0.0, fim_som - ultimo["f0"] / fps)
    sobra = saida(P, plano_t) - saida(P, ponto)
    maximo = P.pd.ritmo.fim_do_video + P.pd.regras.fim_tolerancia
    achado = [f"depois da última palavra (acaba em {mmss(saida(P, ponto))}) o vídeo segue {sobra:.2f} s; o limite é {maximo:.2f} s (`ritmo.fim_do_video`): o resto é boca parada ou respiração"] if sobra > maximo + 1e-9 else []
    return achado, f"{sobra:.2f} s depois da última palavra"


def regras_da_fala(P):
    segs, _ = plano(P)
    ws = fluxo(P, segs)
    na_frase, na_troca = silencios(P, segs, ws)
    return {"reinicio": reinicios(P, ws), "ritmo": ritmo(P, segs), "frase": na_frase, "troca": na_troca, "fim": fim_do_video(P, segs)}


TITULOS = (
    ("reinicio", "Regra 7: nada dito duas vezes seguidas, nem recomeço de palavra", "Duas ou mais palavras iguais seguidas, uma palavra repetida de um lado e do outro de um corte, ou uma palavra que recomeça mais longa logo em seguida (“with” → “without”), no som que fica depois dos cortes."),
    ("ritmo", "Regra 8: o ritmo de cada trecho perto da mediana", "Palavras por minuto ouvidas (depois da aceleração) de cada trecho contra a mediana dos trechos; fora de `regras.ppm_minimo` a `regras.ppm_maximo` vez a mediana, o trecho reprova e diz que aceleração o levaria à mediana."),
    ("frase", "Regra 9: sem silêncio longo no meio da fala", "Silêncio no som que fica (nível abaixo da fala em `regras.silencio_abaixo_db` dB, mais o tom de sala) acima de `regras.silencio_na_frase`, entre trechos da mesma cena e tela; a pausa depois de âncora e piada não conta."),
    ("troca", "Regra 10: sem silêncio longo na troca de cena ou de tela", "O mesmo silêncio, acima de `regras.silencio_na_troca`, quando o corte muda de cena ou de tela (o rosto do dono troca de plano)."),
    ("fim", "Regra 11: o vídeo acaba na última palavra mais a espera do fim", "O vídeo não segue depois da última palavra por mais que `ritmo.fim_do_video` (mais `regras.fim_tolerancia`): sem boca parada no fim."),
)


def texto_da_fala(achados):
    txt = []
    for chave, titulo, o_que in TITULOS:
        v = achados[chave]
        lista, medido = (v if isinstance(v, tuple) else (v, ""))
        txt += [f"## {titulo}", "", o_que, ""] + ([f"- VIOLAÇÃO: {x}" for x in lista] or ["Nenhuma violação."])
        txt += [""] + ([f"Medido: {medido}.", ""] if medido else [])
    return txt


def total_da_fala(achados):
    return sum(len(v[0] if isinstance(v, tuple) else v) for v in achados.values())
