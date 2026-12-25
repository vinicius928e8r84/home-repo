import argparse
import json
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .guarda import Guarda, preparar_pasta

CREW = Path(__file__).resolve().parents[1] / "crew.py"
PARADO = timedelta(minutes=15)
MUITOS_POR_HORA = 300
REPETIR_S = 6 * 3600
ARQUIVO = "avisos.json"


def responde(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=10) as resposta:
            return resposta.status == 200
    except OSError:
        return False


def problemas(guarda: Guarda, url: str, agora: datetime) -> dict[str, str]:
    achados = {}
    parados = guarda.parados_desde(agora - PARADO)
    if parados:
        achados["parados"] = f"emails esperando há mais de 15 minutos para chegar ao Kit: {parados}"
    novos = guarda.novos_desde(agora - timedelta(hours=1))
    if novos > MUITOS_POR_HORA:
        achados["muitos"] = f"{novos} emails entraram na última hora; pode ser abuso"
    if not responde(url):
        achados["fora"] = "a página não responde no servidor"
    return achados


def a_avisar(achados: dict[str, str], antes: dict[str, float], hora: float) -> dict[str, str]:
    return {nome: texto for nome, texto in achados.items() if hora - antes.get(nome, 0) >= REPETIR_S}


def avisar(texto: str) -> bool:
    comando = [sys.executable, str(CREW), "tell", "chief", texto]
    return subprocess.run(comando, check=False, timeout=60, stdout=subprocess.DEVNULL).returncode == 0


def rodada(pasta: Path, url: str, mandar=avisar) -> dict[str, str]:
    arquivo, hora = pasta / ARQUIVO, time.time()
    antes = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    achados = problemas(Guarda(pasta), url, datetime.now(UTC))
    novos = a_avisar(achados, antes, hora)
    avisados = {nome: quando for nome, quando in antes.items() if nome in achados}
    if novos and mandar("Página das skills: " + "; ".join(novos.values()) + "."):
        avisados |= dict.fromkeys(novos, hora)
    arquivo.write_text(json.dumps(avisados), encoding="utf-8")
    return novos


def main():
    opcoes = argparse.ArgumentParser(description="Avisa o chief quando um email não chega ao Kit.")
    opcoes.add_argument("--dados", type=Path, required=True)
    opcoes.add_argument("--url", required=True)
    escolhas = opcoes.parse_args()
    rodada(preparar_pasta(escolhas.dados), escolhas.url)


if __name__ == "__main__":
    main()
