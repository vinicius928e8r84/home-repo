import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import dia, filtro, github, guarda, ia, lavish

CASA = Path.home()
SESSOES = CASA / ".local/share/crew/pi-agent/sessions"
REPO_DA_CONVERSA = "-home-repo--"
ESTADOS_DO_LAVISH = (
    CASA / ".lavish-axi/state.json",
    CASA / "home-repo/state/crew/_mesa/lavish/state.json",
)
FONTES = ("ia", "lavish", "github")
FOLGA = timedelta(days=2)
PRIMEIRA_VEZ = timedelta(days=30)


def _desde(caminho, pedido):
    if pedido:
        return pedido
    datas = [guarda.momento(registro["data"]).date() for registro in guarda.ler(caminho)]
    return max(datas) - FOLGA if datas else date.today() - PRIMEIRA_VEZ


def _sem_segredo(registros):
    return ({**registro, "texto": filtro.sem_segredo(registro["texto"])} for registro in registros)


def _ler_fonte(fonte, caminho, desde):
    if fonte == "ia":
        return ia.coletar(SESSOES, REPO_DA_CONVERSA)
    if fonte == "github":
        return github.coletar(_desde(caminho, desde))
    return (registro for estado in ESTADOS_DO_LAVISH if estado.exists() for registro in lavish.coletar(estado))


def coletar(pasta, desde=None):
    falhas = []
    for fonte in FONTES:
        caminho = pasta / "bruto" / f"{fonte}.jsonl"
        try:
            novos = guarda.acrescentar(caminho, _sem_segredo(_ler_fonte(fonte, caminho, desde)))
        except (OSError, ValueError, KeyError, RuntimeError) as erro:
            falhas.append(fonte)
            print(f"{fonte}: falhou ({type(erro).__name__})")
            continue
        print(f"{fonte}: {novos} novos, {len(guarda.ler(caminho))} no total")
    return falhas


def _linhas(caminho):
    return caminho.read_text(encoding="utf-8").split("\n") if caminho.exists() else []


def montar(pasta):
    trocar = filtro.trocador(_linhas(pasta / "terceiros.txt"))
    fuso = next((ZoneInfo(linha.strip()) for linha in _linhas(pasta / "fuso.txt") if linha.strip()), None)
    brutos = [registro for fonte in FONTES for registro in guarda.ler(pasta / "bruto" / f"{fonte}.jsonl")]
    dias = dia.por_dia(dia.filtrar(brutos, trocar, fuso))
    for data, registros in dias.items():
        abertos = [registro for registro in registros if not registro.get("intimo")]
        intimos = [registro for registro in registros if registro.get("intimo")]
        linhas = "".join(json.dumps(registro, ensure_ascii=False) + "\n" for registro in abertos)
        guarda.trocar(pasta / "filtrado" / f"{data}.jsonl", linhas)
        guarda.trocar(pasta / "dia" / f"{data}.md", dia.pagina(data, registros))
        guarda.trocar(pasta / "autoconhecimento" / f"{data}.md", dia.pagina_intima(data, intimos))
    return len(dias)


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor")
    analisador.add_argument("--pasta", type=Path, default=CASA / "video-dados/persona")
    analisador.add_argument("--desde", type=date.fromisoformat, help="só para o GitHub: AAAA-MM-DD")
    opcoes = analisador.parse_args(argumentos)
    with guarda.tranca(opcoes.pasta):
        falhas = coletar(opcoes.pasta, opcoes.desde)
        print(f"{montar(opcoes.pasta)} dias montados")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
