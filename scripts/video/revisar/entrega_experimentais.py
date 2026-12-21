import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path

CREW = Path(__file__).resolve().parents[3] / "scripts" / "crew.py"
NOME = "conferir-experimentais"
VENV_DO_VIDEO = Path.home() / "video-venv" / "bin" / "python"


def pasta_da(video):
    return Path(video).parent / "trabalho" / Path(video).stem


def python_do_video():
    escolhido = os.environ.get("VIDEO_PYTHON") or str(VENV_DO_VIDEO)
    return escolhido if Path(escolhido).is_file() else sys.executable


def comando_do_conferir(video, raiz, saida, relatorio):
    parte = Path(raiz) / "partes" / f"{Path(video).stem}.json"
    comando = [python_do_video(), "-m", "scripts.video", "conferir", str(video), "--experimentais", "--raiz", str(raiz), "--saida", str(saida), "--relatorio", str(relatorio)]
    return comando + (["--parte", str(parte)] if parte.is_file() else [])


def resumo(saida, codigo, log):
    try:
        itens = json.loads(Path(saida).read_text(encoding="utf-8"))
        falhas = sum(1 for i in itens["itens"] if i["estado"] == "falha")
        return f"experimentais: {falhas} falhas de {len(itens['itens'])} (código {codigo})"
    except (OSError, ValueError, KeyError):
        fim = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:] if Path(log).is_file() else []
        return f"experimentais: o conferir caiu com código {codigo} sem relatório ({fim[0][:200] if fim else 'log vazio'})"


def avisar_o_chief(video, texto, log=sys.stderr):
    feito = subprocess.run([sys.executable, str(CREW), "tell", "chief", f"{Path(video).name}: {texto}"], capture_output=True, text=True, check=False)
    if feito.returncode:
        log.write(f"não consegui avisar o chief: {feito.stderr.strip()}\n")


def conferir_e_guardar(video, raiz, pasta):
    destinos = {ext: pasta / f"{NOME}.{ext}" for ext in ("json", "md")}
    provisorios = {ext: caminho.with_name(caminho.name + ".andamento") for ext, caminho in destinos.items()}
    arquivo_do_log = pasta / f"{NOME}.log"
    for velho in destinos.values():
        velho.unlink(missing_ok=True)
    with open(arquivo_do_log, "a", encoding="utf-8") as log:
        feito = subprocess.run(comando_do_conferir(video, raiz, provisorios["json"], provisorios["md"]), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
        for ext, caminho in provisorios.items():
            if caminho.is_file():
                os.replace(caminho, destinos[ext])
        (pasta / f"{NOME}.codigo").write_text(f"{feito.returncode}\n", encoding="utf-8")
        avisar_o_chief(video, resumo(destinos["json"], feito.returncode, arquivo_do_log), log)
    return feito.returncode


def rodar(video, raiz="."):
    pasta = pasta_da(video)
    pasta.mkdir(parents=True, exist_ok=True)
    with open(pasta / f"{NOME}.lock", "w", encoding="utf-8") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            avisar_o_chief(video, "experimentais: já havia uma rodada, esta foi pulada")
            return 0
        return conferir_e_guardar(video, raiz, pasta)


if __name__ == "__main__":
    sys.exit(rodar(*sys.argv[1:3]))
