from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.test_portadas import _padrao

FALA, SILENCIO, LIMIAR = -20.0, -70.0, -40.0


def nivel(segundos, *falas, fundo=SILENCIO, fala=FALA):
    import numpy as np
    db = np.full(int(round(segundos * 100)), fundo, dtype=np.float32)
    for a, b in falas:
        db[int(round(a * 100)):int(round(b * 100))] = fala
    return db


def palavra(w, s, e):
    return {"w": w, "s": s, "e": e}


def trecho(i, **mais):
    base = {"i": i, "cena": 1, "fonte": "a", "tela": "camera", "emenda": ".", "fixa": False, "inicio": 1.0, "fim": 2.0, "antes": 0.1,
            "fim_extra": None, "folga": None, "recorte": None, "fala_fim": None, "texto": "", "rosto": None, "velocidade": 1.09, "cortar": []}
    return {**base, **mais}


def medidas(t, **mais):
    base = {"ini_som": t["inicio"], "fim_som": t["fim"], "som_antes": t["inicio"] - 1.0, "som_depois": t["fim"] + 1.0, "colada": False, "ini_fixo": False}
    return {**base, **mais}


def fonte(db, palavras=(), nome="a", **mais):
    return SimpleNamespace(nome=nome, db=db, limiar=LIMIAR, palavras=list(palavras), video=Path(f"camera-{nome}.mp4"), **mais)


def parte(trechos, meds=None, fontes=None, pd=None, **mais):
    fontes = fontes or {"a": fonte(nivel(30.0))}
    meds = meds if meds is not None else [medidas(t) for t in trechos]

    def palavras_do(t):
        return [w for w in fontes[t["fonte"]].palavras if t["inicio"] - 0.05 <= (w["s"] + w["e"]) / 2 < t["fim"] + 0.05]

    base = {"pd": pd or _padrao(ritmo__rosto_parado=False), "trechos": trechos, "fontes": fontes, "medida": lambda t: meds[t["i"]], "palavras_do": palavras_do,
            "telas": {"camera": {}, "mapa": {}}, "cfg": {}, "raiz": ".", "trab": Path("."), "nome": "parte", "arq_curto": "parte.json",
            "cenas": {t["cena"]: {"nome": f"cena {t['cena']}"} for t in trechos}}
    return SimpleNamespace(**{**base, **mais})
