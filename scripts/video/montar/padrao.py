import json
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.base import ErroDeMontagem

ARQUIVO = Path(__file__).with_name("padrao.json")


def _como_objeto(dados):
    return SimpleNamespace(**{k: _como_objeto(v) if isinstance(v, dict) else v for k, v in dados.items()})


def _mesclar(base, sobre, caminho=""):
    for k, v in sobre.items():
        if k not in base:
            raise ErroDeMontagem(f"--padrao: a chave {caminho}{k} nao existe no padrao.json")
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _mesclar(base[k], v, f"{caminho}{k}.")
        else:
            base[k] = v
    return base


def carregar(sobre=None):
    dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    if sobre:
        dados = _mesclar(dados, sobre if isinstance(sobre, dict) else json.loads(Path(sobre).read_text(encoding="utf-8")))
    return _como_objeto(dados)
