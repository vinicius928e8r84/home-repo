import json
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


def completar(args):
    if not args.parte:
        return []
    cfg, stem = stem_do_roteiro(args.parte)
    if not stem:
        return []
    achados = []
    for campo, lista in candidatos(args.raiz, stem).items():
        if getattr(args, campo, None) or (campo == "soltas" and cfg.get("soltas")):
            continue
        achou = next((c for c in lista if c.is_file()), None)
        if achou:
            setattr(args, campo, str(achou))
            achados.append(f"--{campo} {achou}")
    return achados
