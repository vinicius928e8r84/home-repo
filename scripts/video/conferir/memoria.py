import functools
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from scripts.video.conferir import cache

IGNORADAS = ("threads", "cache", "trechos_saida", "fase", "pedacos")


def resumir(valor):
    h = hashlib.sha256()
    pilha = [valor]
    while pilha:
        v = pilha.pop()
        if isinstance(v, np.ndarray):
            h.update(f"{v.dtype}{v.shape}".encode("utf-8"))
            h.update(np.ascontiguousarray(v).tobytes())
        elif isinstance(v, dict):
            pilha += [x for k in sorted(v, key=str) for x in (v[k], str(k))]
        elif isinstance(v, (list, tuple)):
            pilha += list(reversed(v))
        else:
            h.update(json.dumps(v, sort_keys=True, default=repr).encode("utf-8"))
    return h.hexdigest()


def bytes_do_arquivo(valor):
    try:
        caminho = Path(valor)
        return hashlib.sha256(caminho.read_bytes()).hexdigest() if len(str(valor)) < 4096 and caminho.is_file() else None
    except (OSError, TypeError, ValueError):
        return None


def estado_da_pasta(pasta):
    achados = []
    for arquivo in sorted(Path(pasta).rglob("*")):
        if arquivo.is_file():
            st = arquivo.stat()
            achados.append([str(arquivo.relative_to(pasta)), st.st_size, st.st_mtime_ns])
    return achados


def identidade_da_parte(parte):
    if parte is None:
        return None
    fontes = {nome: [cache.identidade_do_arquivo(f.video) if f.video.is_file() else str(f.video), estado_da_pasta(f.pasta) if f.pasta.is_dir() else None] for nome, f in sorted(parte.fontes.items())}
    return [bytes_do_arquivo(parte.arq), estado_da_pasta(parte.trab) if parte.trab.is_dir() else None, fontes, resumir(parte.trechos), resumir(parte.cfg), resumir(vars(parte.pd))]


def identidade_das_opcoes(op):
    campos = {k: v for k, v in sorted(vars(op).items()) if k not in IGNORADAS}
    return [campos, {k: bytes_do_arquivo(v) for k, v in campos.items() if isinstance(v, str) and bytes_do_arquivo(v)}]


def pasta_do_cache(c):
    return getattr(getattr(c, "op", None), "cache", "")


def guardar(fn):
    modulo = sys.modules.get(getattr(fn, "__module__", ""))

    @functools.wraps(fn)
    def com_resultado_guardado(c, *args):
        pasta = pasta_do_cache(c)
        itens = getattr(c.rel, "itens", None)
        if not pasta or itens is None or modulo is None:
            return fn(c, *args)
        antes = len(itens)

        def fazer():
            fn(c, *args)
            novos = itens[antes:]
            del itens[antes:]
            return novos

        dados = (f"{fn.__name__}", identidade_da_parte(c.parte), identidade_das_opcoes(c.op), resumir(args), cache.assinatura_do_codigo(modulo))
        itens.extend(cache.lembrar_json(pasta, cache.identidade_do_arquivo(c.video), dados, fazer))

    return com_resultado_guardado
