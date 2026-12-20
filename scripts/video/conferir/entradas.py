import json
import sys
from pathlib import Path

from scripts.video.revisar import padrao


def candidatos(raiz, stem):
    roteiro = Path(raiz) / "roteiro"
    return {
        "prosodia": [roteiro / f"prosodia-{stem}.json", roteiro / "prosodia.json"],
        "soltas": [roteiro / f"soltas-{stem}.json"],
        "aprovado": [roteiro / f"aprovado-{stem}.json", padrao.pasta_das_notas() / f"aprovado-{stem}.json"],
    }


def stem_do_roteiro(caminho_da_parte):
    try:
        cfg = json.loads(Path(caminho_da_parte).read_text(encoding="utf-8"))
        return cfg, Path(cfg["roteiro"]).stem
    except (OSError, ValueError, KeyError, TypeError):
        return {}, None


def existente(raiz, parte, campo):
    cfg, stem = stem_do_roteiro(parte)
    if campo == "soltas" and cfg.get("soltas"):
        caminho = Path(raiz) / cfg["soltas"]
        return caminho if caminho.is_file() else None
    return next((c for c in candidatos(raiz, stem).get(campo, []) if c.is_file()), None) if stem else None


def completar(args, escrever):
    if not args.parte:
        return
    cfg, stem = stem_do_roteiro(args.parte)
    if not stem:
        return
    for campo, lista in candidatos(args.raiz, stem).items():
        if getattr(args, campo, None) or (campo == "soltas" and cfg.get("soltas")):
            continue
        achou = next((c for c in lista if c.is_file()), None)
        if achou:
            setattr(args, campo, str(achou))
            escrever(f"conferir: entrada da parte achada por convenção: --{campo} {achou}", sys.stderr)
