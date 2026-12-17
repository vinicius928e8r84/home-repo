import re

import numpy as np

from scripts.video.montar.base import ErroDeMontagem, dizer, mmss, norm
from scripts.video.montar.plano import palavras_no_corte, plano
from scripts.video.montar.prosodia import marcar_fortes
from scripts.video.montar.texto import fim_de_frase

SEM_CUSTO = 1e17


def _tam(ws):
    return sum(len(w["w"]) for w in ws) + len(ws) - 1


def _multa(w, peso, fracas):
    if re.search(r"[,;:.?!]$", w["w"]):
        return -150.0 * peso
    return 220.0 * peso if norm(w["w"]) in fracas else 0.0


class Divisor:
    def __init__(self, ws, teto, pd, modo):
        self.ws, self.teto, self.pd = ws, teto, pd
        self.peso, self.tempo = modo
        self.n = len(ws)
        self.fracas = set(pd.legenda.fracas)

    def _curto_demais(self, i, j):
        ws, pd = self.ws, self.pd
        vel = pd.ritmo.velocidade
        fim = ws[j]["t"] if j < self.n else ws[j - 1]["e"] + pd.legenda.resto * vel
        return (fim - ws[i]["t"]) / vel < pd.legenda.minimo

    def _relaxar(self, b, j):
        ws, n = self.ws, self.n
        for i in range(j):
            tam = _tam(ws[i:j])
            if tam > self.teto or self.custo[b - 1][i] >= SEM_CUSTO:
                continue
            c = self.custo[b - 1][i] + (tam - self.alvo) ** 2 + (_multa(ws[j - 1], self.peso, self.fracas) if j < n else 0.0)
            if self.tempo and self._curto_demais(i, j):
                c += 4000.0
            if c < self.custo[b][j]:
                self.custo[b][j], self.volta[b][j] = c, i

    def _tabela(self, k):
        n = self.n
        self.alvo = _tam(self.ws) / k
        self.custo = [[1e18] * (n + 1) for _ in range(k + 1)]
        self.volta = [[0] * (n + 1) for _ in range(k + 1)]
        self.custo[0][0] = 0.0
        for b in range(1, k + 1):
            for j in range(1, n + 1):
                self._relaxar(b, j)

    def dividir(self):
        for k in range(min(int(np.ceil(_tam(self.ws) / self.teto)), self.n), self.n + 1):
            self._tabela(k)
            if self.custo[k][self.n] < SEM_CUSTO:
                break
        else:
            longa = max((w["w"] for w in self.ws), key=len)
            raise ErroDeMontagem(f"legenda: a palavra “{longa}” tem {len(longa)} caracteres e nao cabe numa linha de {self.teto}; "
                                 "escreva-a mais curta no texto do trecho")
        out, j = [], self.n
        for b in range(k, 0, -1):
            i = self.volta[b][j]
            out.append(self.ws[i:j])
            j = i
        return out[::-1]


def partir(ws, teto, pd, modo=(1.0, False)):
    if _tam(ws) <= teto:
        return [ws]
    return Divisor(ws, teto, pd, modo).dividir()


def _falas(P, pal):
    vao = P.pd.legenda.vao * P.pd.ritmo.velocidade
    falas, atual = [], []
    for i, w in enumerate(pal):
        atual.append(w)
        prox = pal[i + 1] if i + 1 < len(pal) else None
        if prox is None or fim_de_frase(w["w"]) or prox["t"] - w["e"] > vao or (prox["k"] != w["k"] and P.trechos[w["k"]]["emenda"] != ","):
            falas.append(atual)
            atual = []
    return falas


def _linhas(b, pd):
    if _tam(b) > pd.legenda.bloco:
        raise ErroDeMontagem(f"legenda: o bloco “{' '.join(w['w'] for w in b)}” passa de {pd.legenda.bloco} caracteres e nao cabe numa linha so")
    return [b]


def _palavra_no_texto(w, destaques, lg):
    if w.get("forte") or norm(w["w"]) in destaques or re.search(r"\d", w["w"]) or norm(w["w"]) in set(lg.numeros):
        return "{\\c" + lg.destaque + "}" + w["w"] + "{\\c&HFFFFFF&}"
    return w["w"]


def _bloco(P, b, contexto):
    segs, destaques = contexto
    lg, vel = P.pd.legenda, P.pd.ritmo.velocidade
    fps = P.pd.quadro.fps
    linhas = _linhas(b, P.pd)
    tela = next((s["tela"] for s in segs if s["t"] <= b[0]["t"] < s["t"] + s["n"] / fps), segs[-1]["tela"])
    txt = [" ".join(_palavra_no_texto(w, destaques, lg) for w in ln) for ln in linhas]
    return {"ini": b[0]["t"] / vel - lg.entra_antes, "fim": b[-1]["e"] / vel + lg.resto, "texto": "\\N".join(txt), "tela": tela,
            "puro": " / ".join(" ".join(w["w"] for w in ln) for ln in linhas), "fortes": sum(1 for w in b if w.get("forte"))}


def _acertar_fins(out, total_na_tela, lg):
    for a, b in zip(out, out[1:] + [None]):
        teto = b["ini"] if b else total_na_tela
        a["fim"] = min(max(a["fim"], a["ini"] + lg.minimo), teto)
        if b and b["ini"] - a["fim"] < lg.emenda_ate:
            a["fim"] = b["ini"]


def _visiveis(out, lg):
    curtos = [f"“{b['puro']}” ({b['fim'] - b['ini']:.2f} s, em {mmss(b['ini'])})" for b in out if b["fim"] - b["ini"] < lg.na_tela_minimo - 1e-6]
    if curtos:
        raise ErroDeMontagem(f"legenda: bloco com menos de {lg.na_tela_minimo} s na tela, nao da para ler (as palavras do trecho estao fora de ordem no tempo?):\n  " + "\n  ".join(curtos))


def blocos(P):
    segs, total = plano(P)
    pal = palavras_no_corte(P)
    achadas = marcar_fortes(P, pal)
    if achadas and achadas[1] < achadas[0]:
        dizer(f"prosodia: {achadas[0] - achadas[1]} de {achadas[0]} frases do mapa nao foram achadas no corte (sem destaque de palavra forte nelas)")
    falas = _falas(P, pal)
    destaques = {norm(x) for x in P.cfg.get("destaques", [])}
    out = [_bloco(P, b, (segs, destaques)) for fala in falas for b in partir(fala, P.pd.legenda.bloco, P.pd, (1.0, True))]
    _acertar_fins(out, total / P.pd.ritmo.velocidade, P.pd.legenda)
    _visiveis(out, P.pd.legenda)
    return out
