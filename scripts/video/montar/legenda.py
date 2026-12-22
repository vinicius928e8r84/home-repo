import math
import re

from scripts.video.montar import chave_do_mapa
from scripts.video.montar.base import ErroDeMontagem, dizer, mmss, norm
from scripts.video.montar.legenda_largura import conferir_estilo, largura, largura_livre
from scripts.video.montar.caneta import destacada, marcas
from scripts.video.montar.plano import palavras_no_corte, plano
from scripts.video.montar.prosodia import marcar_fortes
from scripts.video.montar.texto import fim_de_frase
from scripts.video.montar.velocidade import duracao, saida, velocidade_em

SEM_CUSTO = 1e17


def _tam(ws):
    return sum(len(w["w"]) for w in ws) + len(ws) - 1


def _texto(ws):
    return " ".join(w["w"] for w in ws)


def _multa(w, peso, fracas):
    if re.search(r"[,;:.?!]$", w["w"]):
        return -150.0 * peso
    return 220.0 * peso if norm(w["w"]) in fracas else 0.0


class Divisor:
    def __init__(self, ws, limite, pd, modo):
        self.ws, self.limite, self.pd = ws, limite, pd
        self.peso, self.P = modo
        self.n = len(ws)
        self.fracas = set(pd.legenda.fracas)

    def _curto_demais(self, i, j):
        ws, pd = self.ws, self.pd
        fim = ws[j]["t"] if j < self.n else ws[j - 1]["e"] + pd.legenda.resto * velocidade_em(self.P, ws[j - 1]["e"])
        return duracao(self.P, ws[i]["t"], fim) < pd.legenda.minimo

    def _cabe(self, i, j):
        return largura(_texto(self.ws[i:j]), self.pd.legenda) <= self.limite(self.ws[i])

    def _relaxar(self, b, j):
        ws, n = self.ws, self.n
        for i in range(j):
            tam = _tam(ws[i:j])
            if self.custo[b - 1][i] >= SEM_CUSTO or not self._cabe(i, j):
                continue
            c = self.custo[b - 1][i] + (tam - self.alvo) ** 2 + (_multa(ws[j - 1], self.peso, self.fracas) if j < n else 0.0)
            if self.P is not None and self._curto_demais(i, j):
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

    def _largas(self):
        lg = self.pd.legenda
        longa = max((w for w in self.ws), key=lambda w: largura(w["w"], lg))
        return ErroDeMontagem(f"legenda: a palavra “{longa['w']}” tem {largura(longa['w'], lg):.0f} px e nao cabe numa linha de "
                              f"{self.limite(longa):.0f} px; escreva-a mais curta no texto do trecho")

    def dividir(self):
        maior = max(self.limite(w) for w in self.ws)
        for k in range(min(math.ceil(largura(_texto(self.ws), self.pd.legenda) / maior), self.n), self.n + 1):
            self._tabela(k)
            if self.custo[k][self.n] < SEM_CUSTO:
                break
        else:
            raise self._largas()
        out, j = [], self.n
        for b in range(k, 0, -1):
            i = self.volta[b][j]
            out.append(self.ws[i:j])
            j = i
        return out[::-1]


def partir(ws, limite, pd, modo=(1.0, None)):
    if largura(_texto(ws), pd.legenda) <= limite(ws[0]):
        return [ws]
    return Divisor(ws, limite, pd, modo).dividir()


def _falas(P, pal):
    falas, atual = [], []
    for i, w in enumerate(pal):
        atual.append(w)
        prox = pal[i + 1] if i + 1 < len(pal) else None
        if prox is None or fim_de_frase(w["w"]) or prox["t"] - w["e"] > P.pd.legenda.vao * velocidade_em(P, w["e"]) or (prox["k"] != w["k"] and (P.trechos[w["k"]]["emenda"] != "," or P.trechos[w["k"]]["cena"] != P.trechos[prox["k"]]["cena"])):
            falas.append(atual)
            atual = []
    return falas


def cantar(P, b):
    lg = P.pd.legenda
    destaques = {norm(x) for x in P.cfg.get("destaques", [])}
    ts = [saida(P, w["t"]) for w in b]
    fim = saida(P, b[-1]["e"])
    cs = [max(1, round(((ts[i + 1] if i + 1 < len(b) else max(fim, ts[i] + 0.05)) - ts[i]) * 100)) for i in range(len(b))]
    cs[0] += round(lg.entra_antes * 100)
    forte = "{\\1c" + lg.cor_forte + "&}"
    volta = "{\\1c" + lg.cor_cantada + "&}"
    return " ".join("{\\k" + str(c) + "}" + (forte + w["w"] + volta if destacada(w, destaques) else w["w"]) for c, w in zip(cs, b))


def _tela(segs, t, fps):
    return next((s["tela"] for s in segs if s["t"] <= t < s["t"] + s["n"] / fps), segs[-1]["tela"])


def _limite(P, segs):
    def de(palavra):
        tela = _tela(segs, palavra["t"], P.pd.quadro.fps)
        return largura_livre(P.pd, P.telas.get(tela, {}).get("legenda_x"))
    return de


def _bloco(P, b, segs):
    lg = P.pd.legenda
    return {"ini": saida(P, b[0]["t"]) - lg.entra_antes, "fim": saida(P, b[-1]["e"]) + lg.resto, "texto": cantar(P, b), "tela": _tela(segs, b[0]["t"], P.pd.quadro.fps),
            "puro": _texto(b), "fortes": sum(1 for w in b if w.get("forte")), "marcas": marcas(P, b, saida)}


def _acertar_fins(out, total_na_tela, lg):
    for a, b in zip(out, out[1:] + [None]):
        teto = b["ini"] if b else total_na_tela
        a["fim"] = min(max(a["fim"], a["ini"] + lg.minimo), teto)
        if b and b["ini"] - a["fim"] < lg.emenda_ate:
            a["fim"] = b["ini"]


def _fora_de_ordem(out):
    negativos = [f"“{b['puro']}” ({b['fim'] - b['ini']:.2f} s, em {mmss(b['ini'])})" for b in out if b["fim"] < b["ini"]]
    if negativos:
        raise ErroDeMontagem("legenda: bloco com duracao negativa (as palavras do trecho estao fora de ordem no tempo?):\n  " + "\n  ".join(negativos))


def _par_que_cabe(P, grupos, i, limite):
    for a in (i, i - 1):
        if 0 <= a < len(grupos) - 1:
            junto = grupos[a] + grupos[a + 1]
            if P.trechos[grupos[a][-1]["k"]].get("cena") == P.trechos[grupos[a + 1][0]["k"]].get("cena") and largura(_texto(junto), P.pd.legenda) <= limite(junto[0]):
                return a
    return None


def _sem_curtos(P, grupos, contexto):
    lg = P.pd.legenda
    contexto_do_bloco, limite, total = contexto
    presos = set()
    while True:
        out = [_bloco(P, g, contexto_do_bloco) for g in grupos]
        _acertar_fins(out, saida(P, total), lg)
        _fora_de_ordem(out)
        curtos = [i for i, b in enumerate(out) if b["fim"] - b["ini"] < lg.piso - 1e-6 and b["ini"] not in presos]
        if not curtos:
            break
        a = _par_que_cabe(P, grupos, curtos[0], limite)
        if a is None:
            presos.add(out[curtos[0]]["ini"])
        else:
            grupos[a:a + 2] = [grupos[a] + grupos[a + 1]]
    muito = [b for b in out if b["fim"] - b["ini"] < lg.piso - 1e-6]
    if muito:
        raise ErroDeMontagem(f"legenda: bloco com menos de {lg.piso} s na tela e sem vizinho com que caiba numa linha so, nao da para ler:\n  "
                             + "\n  ".join(f"“{b['puro']}” ({b['fim'] - b['ini']:.2f} s, em {mmss(b['ini'])})" for b in muito))
    return out


def blocos(P):
    conferir_estilo(P.pd)
    segs, total = plano(P)
    pal = palavras_no_corte(P)
    if P.pd.legenda.destaque == "rotulos":
        dizer(f"legenda: {chave_do_mapa.marcar(P, pal)} palavras-chave dos rotulos do mapa (a primeira vez de cada uma na cena)")
    achadas = marcar_fortes(P, pal)
    if achadas and achadas[1] < achadas[0]:
        dizer(f"prosodia: {achadas[0] - achadas[1]} de {achadas[0]} frases do mapa nao foram achadas no corte (sem destaque de palavra forte nelas)")
    limite = _limite(P, segs)
    grupos = [b for fala in _falas(P, pal) for b in partir(fala, limite, P.pd, (1.0, P))]
    return _sem_curtos(P, grupos, (segs, limite, total))
