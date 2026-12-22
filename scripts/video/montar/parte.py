import json
from pathlib import Path

from scripts.video.montar import medida, padrao
from scripts.video.montar.base import ErroDeMontagem, caminho_de
from scripts.video.montar import recorte_interno
from scripts.video.montar.fonte import Fonte
from scripts.video.montar.texto import texto_no_tempo


class Parte:
    def __init__(self, caminho, raiz=".", sobre=None):
        self.raiz = Path(raiz).resolve()
        self.arq = Path(caminho).resolve()
        c = self.cfg = json.loads(self.arq.read_text(encoding="utf-8"))
        self.pd = padrao.carregar(sobre or c.get("padrao"))
        self.nome = self.arq.stem
        self.trab = self.raiz / "trabalho" / self.nome
        self.clipes_dir = self.trab / "clipes"
        self.saida = self.rel(c["saida"])
        self.cenas = {int(k): v for k, v in c["cenas"].items()}
        self.telas = c.get("telas", {"camera": {"zoom": "quadro"}})
        self.fontes, self.trechos = {}, []
        self.guardados = []
        self._carregar_trechos(self._bruto())
        self.geo_arq = self.trab / "geo.json"
        self._medidas = {}

    @property
    def arq_curto(self):
        try:
            return self.arq.relative_to(self.raiz)
        except ValueError:
            return self.arq

    def rel(self, p):
        return caminho_de(self.raiz, p)

    def _bruto(self):
        bruto = self.cfg.get("trechos")
        if bruto is not None:
            return bruto
        caminho = self.rel(self.cfg["takes"])
        if not caminho.is_file():
            raise ErroDeMontagem(f"nao achei a lista de takes {caminho} (o campo takes de {self.arq.name})")
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
        return bruto["trechos"] if isinstance(bruto, dict) else bruto

    def _carregar_trechos(self, bruto):
        usados = [dict(t) for t in bruto if t.get("usar", True)]
        self._ajustar(usados)
        self.guardados = [t for t in bruto if not t.get("usar", True)]
        for i, t in enumerate(usados):
            prox = usados[i + 1] if i + 1 < len(usados) else None
            self.trechos.append(self._trecho(i, t, prox))

    def _ajustar(self, usados):
        for aj in self.cfg.get("ajustes", []):
            alvo = usados[int(aj["trecho"]) - 1]
            if abs(float(alvo["inicio"]) - float(aj["inicio"])) >= 0.005:
                raise ErroDeMontagem(f"ajuste do trecho {aj['trecho']}: o trecho mudou ({alvo['inicio']})")
            alvo.update(aj["muda"])

    def _trecho(self, i, t, prox):
        f = self.fonte(t["arquivo"])
        fim_de_cena = prox is None or int(prox["cena"]) != int(t["cena"])
        emenda = t.get("emenda") or ("#" if fim_de_cena else ".")
        tela = t.get("tela") or self._tela_de(t)
        assert tela in self.telas, f"trecho {i}: tela desconhecida {tela!r}"
        if t.get("recorte") and t.get("fala_fim") is None:
            raise ErroDeMontagem(f"trecho {i + 1}: o recorte por dentro ({t['recorte']!r}) precisa de fala_fim, a hora em que a ultima palavra que fica acaba")
        return {"i": i, "cena": int(t["cena"]), "fonte": f.nome, "inicio": float(t["inicio"]), "fim": float(t["fim"]),
                "emenda": emenda, "texto": t.get("texto") or t.get("frase") or "", "tela": tela,
                "fixa": bool(t.get("borda_fixa")), "fala_fim": t.get("fala_fim"), "antes": float(t.get("antes", self.pd.ritmo.pre)),
                "inicio_fixo": bool(t.get("inicio_fixo")), "sem_mapa_pronto": bool(t.get("sem_mapa_pronto")), "ancoras_do_mapa": t.get("ancoras_do_mapa"), "recorte": t.get("recorte") or None, "cortar": recorte_interno.ler(i, t), "colados": recorte_interno.colados(t), "cauda": t.get("cauda"), "folga": t.get("folga"), "fim_extra": t.get("fim_extra"), "velocidade": self._velocidade(i, t), "rosto": self._rosto(i, t)}

    def _rosto(self, i, t):
        quem = [n for n in ("reacao", "aproximar") if t.get(n)]
        if len(quem) > 1:
            raise ErroDeMontagem(f"trecho {i + 1}: reacao e aproximar juntos; uma aproximacao so tem um dono, o roteiro (reacao) ou a edicao (aproximar)")
        return {"reacao": "roteiro", "aproximar": "edicao"}[quem[0]] if quem else None

    def _velocidade(self, i, t):
        v = t.get("velocidade", self.pd.ritmo.velocidade)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            raise ErroDeMontagem(f"trecho {i + 1}: velocidade {v!r} nao e um numero maior que zero")
        return float(v)

    def _tela_de(self, t):
        nome, meio = Path(t["arquivo"]).name, (float(t["inicio"]) + float(t["fim"])) / 2
        for r in self.cfg.get("tela_de", []):
            if r.get("arquivo", "") in nome and r.get("de", -1e9) <= meio < r.get("ate", 1e9):
                return r["tela"]
        return self.cfg.get("tela_padrao", "camera")

    def fonte(self, video):
        f = Fonte(video, self.raiz)
        return self.fontes.setdefault(f.nome, f)

    def palavras_do(self, t):
        f = self.fontes[t["fonte"]]
        ate = (t["fala_fim"] if t["fala_fim"] is not None else t["fim"]) + 0.05
        ws = [w for w in f.palavras if t["inicio"] - 0.05 <= (w["s"] + w["e"]) / 2 < ate]
        ws = recorte_interno.sem_as_cortadas(ws, t["cortar"])
        return texto_no_tempo(ws, t["texto"], t["inicio"], ate) if t["texto"] else ws

    def medida(self, t):
        if t["i"] not in self._medidas:
            f = self.fontes[t["fonte"]]
            self._medidas[t["i"]] = medida.medir_trecho(f.db, f.limiar, t, self.palavras_do(t))
        return self._medidas[t["i"]]
