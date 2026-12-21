import json
from pathlib import Path

from scripts.video.montar.base import caminho_de, norm
from scripts.video.montar.tempo import no_corte

CENAS_DO_MAPA = Path(__file__).resolve().parents[1] / "mapa" / "cenas"


def _json_da_cena(cena):
    for f in sorted(CENAS_DO_MAPA.glob("*.json")):
        if int(cena) in [int(c) for c in json.loads(f.read_text(encoding="utf-8")).get("cenas", [])]:
            return f
    return None


def rotulos(P, cena):
    arquivo = (P.cenas[cena].get("mapa") or {}).get("arquivo")
    fonte = CENAS_DO_MAPA / f"{Path(arquivo).stem}.json" if arquivo else None
    if fonte is None or not fonte.exists():
        fonte = _json_da_cena(cena)
    if fonte is None:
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


def _da_ancora(ancora, mapa, entrada):
    de, ate, clipe, *propria = ancora
    v = float(propria[0] if propria else mapa.get("velocidade", 1.0))
    return de + (entrada - clipe) * v if clipe - 1e-6 <= entrada <= clipe + (ate - de) / v + 1e-6 else None


def _no_corte(P, segs, hora):
    t = next((t for t in P.trechos if t["inicio"] <= hora <= t["fim"]), None)
    return None if t is None else no_corte(segs, t["i"], hora, P.pd.quadro.fps)


def entradas_do_mapa(P, segs):
    horas = set()
    for cena in P.cenas.values():
        mapa = cena.get("mapa") or {}
        if not mapa.get("entradas"):
            continue
        for entrada in json.loads(caminho_de(P.raiz, mapa["entradas"]).read_text(encoding="utf-8")):
            entrada = entrada["v71"] if isinstance(entrada, dict) else entrada
            horas.update(round(h, 3) for h in (_da_ancora(a, mapa, entrada) for a in mapa["ancoras"]) if h is not None)
    cortes = (_no_corte(P, segs, h) for h in sorted(horas))
    return [c for c in cortes if c is not None]
