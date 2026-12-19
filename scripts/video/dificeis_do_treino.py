import json
from pathlib import Path

from scripts.video import palavras_dificeis as dificeis


def formas(pasta: Path) -> frozenset[str]:
    tentativas = dificeis.ler_tentativas([pasta / "tentativas.jsonl"])
    contagem = dificeis.contar_tentativas(tentativas, dificeis.nova_contagem())
    contagem = dificeis.contar_dicas(json.loads((pasta / "dados.json").read_text("utf-8")), contagem)
    return frozenset(item["palavra"] for item in dificeis.lista(contagem))
