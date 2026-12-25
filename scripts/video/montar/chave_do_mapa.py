import json
from pathlib import Path

from scripts import pessoal
from scripts.video.mapa.desenho import mapas_da_serie
from scripts.video.montar.base import caminho_de, norm


def _parte(P):
    return Path(P.cfg.get("roteiro") or "").stem


def _json_da_cena(mapas, parte, cena):
    for f in [*sorted(mapas.glob(f"{parte}-cena-*.json")), *sorted(mapas.glob(f"so-texto/{parte}-cena-*.json"))]:
        if int(cena) in [int(c) for c in json.loads(f.read_text(encoding="utf-8")).get("cenas", [])]:
            return f
    return None


def _fonte(mapas, P, cena):
    arquivo = P.cenas[cena]["mapa"].get("arquivo")
    fonte = mapas / f"{Path(arquivo).stem}.json" if arquivo else None
    return fonte if fonte is not None and fonte.exists() else _json_da_cena(mapas, _parte(P), cena)


def falta_de_fonte(P):
    com_mapa = [c for c in P.cenas if P.cenas[c].get("mapa")]
    if not com_mapa:
        return ""
    mapas, parte = mapas_da_serie(), _parte(P)
    sem = sorted((c for c in com_mapa if _fonte(mapas, P, c) is None and not any(mapas.glob(f"exemplos/{parte}-cena-{c}.json"))), key=int)
    if not sem:
        return ""
    de = f"de {parte}" if parte else "de parte desconhecida (o spec não tem o campo roteiro)"
    return f"mapa sem fonte na pasta pessoal: cena(s) {', '.join(map(str, sem))} {de}, sem palavra-chave na legenda; atualize o clone com `git -C {pessoal.pasta()} pull`"


def rotulos(P, cena):
    if not P.cenas[cena].get("mapa"):
        return set()
    arquivo = _fonte(mapas_da_serie(), P, cena)
    if arquivo is None:
        return set()
    fonte = json.loads(arquivo.read_text(encoding="utf-8"))
    if fonte.get("sem_destaque"):
        return set()
    fracas = set(P.pd.legenda.fracas)
    palavras = {norm(w) for s in fonte.get("passos", []) for p in s.get("pecas", [])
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


def _no_corte(P, segs, par):
    cena, hora = par
    fps = P.pd.quadro.fps
    for t in (t for t in P.trechos if t["cena"] == cena and t["inicio"] <= hora <= t["fim"]):
        for p in (p for p in segs if p["k"] == t["i"] and p["f0"] / fps <= hora < (p["f0"] + p["n"]) / fps):
            return p["t"] + hora - p["f0"] / fps
    return None


def horas_da_cena(P, cena):
    mapa = P.cenas[cena].get("mapa") or {}
    if not mapa.get("entradas"):
        return []
    horas = set()
    for entrada in json.loads(caminho_de(P.raiz, mapa["entradas"]).read_text(encoding="utf-8")):
        entrada = entrada["v71"] if isinstance(entrada, dict) else entrada
        horas.update(round(h, 3) for h in (_da_ancora(a, mapa, entrada) for a in mapa["ancoras"]) if h is not None)
    return sorted(horas)


def entradas_no_trecho(P, s):
    fps = P.pd.quadro.fps
    de, ate = s["f0"] / fps, (s["f0"] + s["n"]) / fps
    return [s["t"] + h - de for h in horas_da_cena(P, s["cena"]) if de <= h < ate]


def entradas_do_mapa(P, segs):
    pares = sorted({(h, cena) for cena in P.cenas for h in horas_da_cena(P, cena)})
    cortes = (_no_corte(P, segs, (cena, h)) for h, cena in pares)
    return [c for c in cortes if c is not None]
