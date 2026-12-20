import ast
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from scripts.video.montar.base import caminho_de

PASTA = Path(__file__).resolve().parent
RAIZ = "filtro"
PREFIXO = "scripts.video.montar"


def _importados(nome):
    arvore = ast.parse((PASTA / f"{nome}.py").read_text(encoding="utf-8"))
    achados = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.ImportFrom) and no.module == PREFIXO:
            achados.update(a.name for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module and no.module.startswith(PREFIXO + "."):
            achados.add(no.module[len(PREFIXO) + 1:].split(".")[0])
        elif isinstance(no, ast.Import):
            achados.update(a.name[len(PREFIXO) + 1:].split(".")[0] for a in no.names if a.name.startswith(PREFIXO + "."))
    return {n for n in achados if (PASTA / f"{n}.py").exists()}


def renderizadores(raiz=RAIZ):
    visto, pendentes = set(), [raiz]
    while pendentes:
        nome = pendentes.pop()
        if nome not in visto:
            visto.add(nome)
            pendentes.extend(_importados(nome))
    return sorted(visto)


@lru_cache(maxsize=None)
def versao_do_codigo(raiz=RAIZ):
    h = hashlib.sha1()
    for nome in renderizadores(raiz):
        h.update((PASTA / f"{nome}.py").read_bytes())
    return h.hexdigest()


def _arquivos_do_clipe(P, p):
    achados = []
    if p.get("fonte") is not None:
        achados.append(P.fontes[p["fonte"]].video)
    if p.get("cob") is not None:
        achados.append(caminho_de(P.raiz, P.coberturas[p["cob"]]["imagem"]))
    for i in p.get("mot") or []:
        achados += [caminho_de(P.raiz, a) for a in _arquivos_do_motion(P.motions[i])]
    return achados


def _arquivos_do_motion(m):
    desenhos = [m.get("imagem") or {}] + [e.get("d") or {} for e in m.get("els", [])]
    return [d["arquivo"] for d in desenhos if d.get("arquivo")]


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
