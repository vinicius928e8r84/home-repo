import glob
import hashlib
import json
import os
from pathlib import Path

from scripts.video.montar.base import caminho_de
from scripts.video.montar.fonte import Fonte

NOME = "frases-do-montar.json"
MONTAR = Path(__file__).parent
CONFERIR = tuple(MONTAR.parent / "conferir" / n for n in ("cortes.py", "fala.py", "limites.json"))
DADOS_DA_FONTE = ("palavras.json", "db10ms.npy")


def _arquivos(P):
    codigo = [a for a in sorted(MONTAR.glob("*.py")) if not a.name.startswith("test_")]
    achados = [*codigo, MONTAR / "padrao.json", *CONFERIR]
    if P.cfg.get("roteiro"):
        achados.append(caminho_de(P.raiz, P.cfg["roteiro"]))
    pastas = {f.pasta for f in P.fontes.values()}
    pastas |= {Fonte(v, P.raiz).pasta for g in P.cfg.get("gravacoes", []) for v in glob.glob(g)}
    return achados + [p / d for p in sorted(pastas) for d in DADOS_DA_FONTE]


def chave(P):
    h = hashlib.sha256(json.dumps([P.cfg, P.trechos, P.pd], sort_keys=True, default=vars).encode("utf-8"))
    for a in _arquivos(P):
        h.update(str(a.name).encode("utf-8"))
        h.update(a.read_bytes() if a.is_file() else b"-")
    return h.hexdigest()


def guardar(P, avisos):
    from scripts.video.conferir.fala import janelas_cruas
    destino = P.trab / NOME
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(f"{NOME}.{os.getpid()}.tmp")
    corpo = {"chave": chave(P), "avisos": avisos, "janelas": {str(c): list(j) for c, j in janelas_cruas(P).items()}}
    tmp.write_text(json.dumps(corpo, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, destino)


def ler(P):
    if hasattr(P, "_frases_prontas"):
        return P._frases_prontas
    arq = getattr(P, "trab", None)
    arq = arq / NOME if arq else None
    lido = None
    if arq and arq.is_file():
        try:
            corpo = json.loads(arq.read_text(encoding="utf-8"))
            if corpo["chave"] == chave(P):
                lido = {"avisos": corpo["avisos"], "janelas": {int(c): tuple(j) for c, j in corpo["janelas"].items()}}
        except (OSError, ValueError, KeyError, TypeError):
            lido = None
    P._frases_prontas = lido
    return lido
