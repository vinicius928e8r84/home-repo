import json
from pathlib import Path

from scripts.video.montar.base import norm

CENAS_DO_MAPA = Path(__file__).resolve().parents[1] / "mapa" / "cenas"


def rotulos(P, cena):
    arquivo = (P.cenas[cena].get("mapa") or {}).get("arquivo")
    fonte = CENAS_DO_MAPA / f"{Path(arquivo).stem}.json" if arquivo else None
    if fonte is None or not fonte.exists():
        return set()
    fracas = set(P.pd.legenda.fracas)
    palavras = {norm(w) for s in json.loads(fonte.read_text(encoding="utf-8")).get("passos", []) for p in s.get("pecas", [])
                if p.get("tipo") in ("figura", "texto") and p.get("texto") for w in p["texto"].split()}
    return {w for w in palavras if w and w not in fracas}


def marcar(P, pal):
    de_cada_cena, vistos = {}, set()
    for w in pal:
        cena = P.trechos[w["k"]]["cena"]
        if cena not in de_cada_cena:
            de_cada_cena[cena] = rotulos(P, cena)
        chave = (cena, norm(w["w"]))
        w["chave"] = chave[1] in de_cada_cena[cena] and chave not in vistos
        if w["chave"]:
            vistos.add(chave)
    return sum(w["chave"] for w in pal)
