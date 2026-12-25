import argparse
import json
import subprocess
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .ajustes import ler_ajustes
from .guarda import Guarda, preparar_pasta
from .porta_web import PortaWeb

CREW = Path(__file__).resolve().parents[1] / "crew.py"
PARADO = timedelta(minutes=15)
MUITOS_POR_HORA = 300
REPETIR_S = 6 * 3600
ARQUIVO = "avisos.json"


def responde(url: str) -> bool:
    pedido = urllib.request.Request(url, headers={"User-Agent": "pagina-skills"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as resposta:
            return resposta.status == 200
    except OSError:
        return False


def pagina_publica(pasta: Path) -> str | None:
    endereco = ler_ajustes(pasta).get("PAGINA_ENDERECO", "")
    dominio = urlsplit(endereco).hostname
    return f"{endereco}/skills" if dominio and PortaWeb(dominio, 0).ligada else None


def problemas(guarda: Guarda, url: str, agora: datetime, publica: str | None = None) -> dict[str, str]:
    achados = {}
    parados = guarda.parados_desde(agora - PARADO)
    if parados:
        achados["parados"] = f"emails esperando há mais de 15 minutos para chegar ao Kit: {parados}"
    novos = guarda.novos_desde(agora - timedelta(hours=1))
    if novos > MUITOS_POR_HORA:
        achados["muitos"] = f"{novos} emails entraram na última hora; pode ser abuso"
    if not responde(url):
        achados["fora"] = "a página não responde no servidor"
    elif publica and not responde(publica):
        achados["fora"] = f"a página responde no servidor, mas não abre em {publica}"
    return achados


def a_avisar(achados: dict[str, str], antes: dict[str, float], hora: float) -> dict[str, str]:
    return {nome: texto for nome, texto in achados.items() if hora - antes.get(nome, 0) >= REPETIR_S}


def avisar(texto: str) -> bool:
    comando = [sys.executable, str(CREW), "tell", "chief", texto]
    return subprocess.run(comando, check=False, timeout=60, stdout=subprocess.DEVNULL).returncode == 0


def rodada(pasta: Path, url: str, mandar=avisar) -> dict[str, str]:
    arquivo, hora = pasta / ARQUIVO, time.time()
    antes = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    achados = problemas(Guarda(pasta), url, datetime.now(UTC), pagina_publica(pasta))
    novos = a_avisar(achados, antes, hora)
    avisados = {nome: quando for nome, quando in antes.items() if nome in achados}
    entregue = not novos or mandar("Página das skills: " + "; ".join(novos.values()) + ".")
    if entregue:
        avisados |= dict.fromkeys(novos, hora)
    arquivo.write_text(json.dumps(avisados), encoding="utf-8")
    if not entregue:
        raise SystemExit("O aviso não chegou ao chief")
    return novos


def main():
    opcoes = argparse.ArgumentParser(description="Avisa o chief quando um email não chega ao Kit.")
    opcoes.add_argument("--dados", type=Path, required=True)
    opcoes.add_argument("--url", required=True)
    escolhas = opcoes.parse_args()
    rodada(preparar_pasta(escolhas.dados), escolhas.url)


if __name__ == "__main__":
    main()
