import hashlib
import json
from functools import lru_cache
from pathlib import Path

from scripts.video.montar.base import caminho_de

PASTA = Path(__file__).resolve().parent
RENDERIZADORES = ("base", "cobertura", "compor", "desenho", "dono", "filtro", "fundo", "geo", "imagem", "mapa_pronto", "motion", "motion_video",
                  "placa", "revelacao", "tempo")


@lru_cache(maxsize=None)
def versao_do_codigo():
    h = hashlib.sha1()
    for nome in RENDERIZADORES:
        h.update((PASTA / f"{nome}.py").read_bytes())
    return h.hexdigest()


def _arquivos_do_clipe(P, p):
    achados = []
    if p.get("fonte") is not None:
        achados.append(P.fontes[p["fonte"]].video)
    if p.get("cob") is not None:
        achados.append(caminho_de(P.raiz, P.coberturas[p["cob"]]["imagem"]))
    for i in p.get("mot") or []:
        achados.append(caminho_de(P.raiz, P.motions[i]["arquivo"]))
    return achados


def _visto(arq):
    arq = Path(arq)
    if not arq.exists():
        return None
    s = arq.stat()
    return [str(arq), s.st_size, int(s.st_mtime)]


def selo(P, p):
    c = P.pd.codificacao
    dados = [versao_do_codigo(), P.pd.quadro, list(c.sem_perda), list(c.cor), [_visto(a) for a in _arquivos_do_clipe(P, p)]]
    return hashlib.sha1(json.dumps(dados, sort_keys=True, default=vars).encode()).hexdigest()[:8]


def com_selo(P, p, arq):
    return arq.with_name(f"{arq.stem}-{selo(P, p)}{arq.suffix}")
