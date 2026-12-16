import json
from pathlib import Path
from types import SimpleNamespace

ARQUIVO = Path(__file__).with_name("padrao.json")


def _como_objeto(dados):
    return SimpleNamespace(**{k: _como_objeto(v) if isinstance(v, dict) else v for k, v in dados.items()})


def carregar():
    return _como_objeto(json.loads(ARQUIVO.read_text(encoding="utf-8")))
