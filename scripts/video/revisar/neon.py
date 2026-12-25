import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts import agy_contas
from scripts.video.revisar import entrada, ia
from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

MODELO = "gemini-4-neon-medium"
MARGEM_S = 2.0
REPO = Path(__file__).resolve().parents[3]


def agy(home):
    if not home or not Path(home, "bin", "agy").is_file():
        raise ErroDeRevisao(f"não achei o agy em {home or 'AGY_HOME'}/bin/agy; sem ele o Neon não roda")
    return str(Path(home, "bin", "agy"))


def janelas_de(arquivo, duracao):
    dados = ler_json(arquivo)
    if not isinstance(dados, list) or not all(isinstance(j, dict) and {"t0", "t1"} <= set(j) for j in dados):
        raise ErroDeRevisao(f"{arquivo} não é a lista de janelas mudadas [{{\"t0\", \"t1\"}}]")
    juntas = []
    for a, b in sorted((max(0.0, float(j["t0"]) - MARGEM_S), min(duracao, float(j["t1"]) + MARGEM_S)) for j in dados):
        if juntas and a <= juntas[-1][1]:
            juntas[-1][1] = max(juntas[-1][1], b)
        else:
            juntas.append([a, b])
    dentro = [(a, b) for a, b in juntas if b > a]
    if dados and not dentro:
        raise ErroDeRevisao(f"todas as janelas de {arquivo} caem depois do fim do vídeo ({duracao:.1f} s)")
    return dentro


def cortar(video, janelas, pasta):
    Path(pasta).mkdir(parents=True, exist_ok=True)
    feitos = []
    for n, (a, b) in enumerate(janelas, 1):
        destino = Path(pasta) / f"trecho-{n:02d}.mp4"
        comando = ["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(video), "-c", "copy", str(destino)]
        if subprocess.run(comando, check=False).returncode or not destino.is_file():
            raise ErroDeRevisao(f"o ffmpeg não cortou {a:.1f}–{b:.1f} s de {video}")
        feitos.append(destino)
    return feitos


def notas_das_janelas(notas_antes, janelas):
    lidas = ler_json(notas_antes) if notas_antes else []
    return [n for n in lidas if any(a <= ia.segundos(n.get("t")) <= b for a, b in janelas)]


@dataclass
class Rodada:
    video: str
    pasta: str
    roteiro: str = None
    conferir: str = None
    mudou_json: str = None
    notas_antes: str = None
    o_que_mudou: str = None
    previa: str = None


def pedido(r, janelas=(), trechos=(), notas_antes=()):
    entradas = [f"- guia de estilo e travas: {REPO}/docs/video/estilo.md e {REPO}/docs/video/travas/ (leia o que tocar o que você ver)"]
    entradas += [f"- roteiro: {r.roteiro} (leia só as cenas que cobrem o que você vai ver)"] if r.roteiro else []
    entradas += [f"- relatório do conferir (o que a máquina já mediu; não repita): {r.conferir}"] if r.conferir else []
    if trechos:
        corpo = [f"Este é um segundo passe. Só mudaram estes trechos de {Path(r.video).name}, cortados sem recodificar:"]
        corpo += [f"- {t} = {a:.1f}–{b:.1f} s do vídeo novo" for t, (a, b) in zip(trechos, janelas)]
        corpo += [f"O que mudou: {r.o_que_mudou}"] if r.o_que_mudou else []
        corpo += ["Notas do passe anterior nesses minutos (diga se cada uma foi resolvida ou segue valendo):", json.dumps(list(notas_antes), ensure_ascii=False)] if notas_antes else []
        corpo += ["O resto do vídeo ficou igual e já foi revisado: não comente fora desses trechos. As horas das notas são do vídeo novo, não do trecho."]
    else:
        corpo = [f"Assista e ouça {r.previa or r.video} inteiro."]
    saida = Path(r.pasta) / "notas.json"
    fim = f"Grave em {saida} só uma lista JSON de até 20 notas, as mais graves, cada uma com t (MM:SS.s), o_que, conserto, gravidade (alta, media, baixa) e tipo. Lista vazia se está limpo."
    return "\n".join(["Você é o revisor por IA deste vídeo (docs/video/processo.md, etapa 7). Entradas:", *entradas, "", *corpo, "", fim])


def comando_do_agy(r, texto, casa):
    pasta = Path(r.pasta)
    return [agy(casa), "-p", texto, "--model", MODELO, "--dangerously-skip-permissions", "--add-dir", str(pasta), "--add-dir", str(Path(r.video).parent), "--add-dir", str(REPO), "--output-format", "stream-json"]


def rodar(r):
    pasta = Path(r.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / "notas.json"
    saida.unlink(missing_ok=True)
    (pasta / ".rc").unlink(missing_ok=True)
    fixa = os.environ.get("AGY_HOME")
    if not fixa and not Path(agy_contas.CONTAS[0], "bin", "agy").is_file():
        fixa = next((h for h in agy_contas.CONTAS[1:] if Path(h, "bin", "agy").is_file()), os.path.expanduser("~/video-dados/agy-home"))
    agy(fixa or agy_contas.CONTAS[0])
    janelas, trechos = (), ()
    if r.mudou_json is not None:
        janelas = janelas_de(r.mudou_json, entrada.sondar(r.video)["duracao"])
        if not janelas:
            return None
        trechos = cortar(r.video, janelas, pasta / "trechos")
    texto = pedido(r, janelas, trechos, notas_das_janelas(r.notas_antes, janelas))

    def tentar(casa, log):
        return subprocess.run(comando_do_agy(r, texto, casa), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=agy_contas.ambiente(casa), check=False).returncode

    try:
        codigo = agy_contas.neon(pasta, tentar, fixa)
    except agy_contas.SemCota as erro:
        raise ErroDeRevisao(str(erro)) from erro
    (pasta / ".rc").write_text(f"rc={codigo}\n", encoding="utf-8")
    if not saida.is_file():
        raise ErroDeRevisao(f"o Neon terminou (código {codigo}) sem gravar {saida}; veja {pasta / 'rodada.jsonl'}")
    ia.ler(saida, entrada.sondar(r.video)["duracao"])
    return saida


def disparar(video, pasta, extras=()):
    Path(pasta).mkdir(parents=True, exist_ok=True)
    comando = ["nice", "-n", "19", sys.executable, "-m", "scripts.video.revisar.neon", str(video), "--pasta", str(pasta), *extras]
    with open(Path(pasta) / "neon.log", "w", encoding="utf-8") as log:
        return subprocess.Popen(comando, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)


def encerrar(processo):
    if processo.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(processo.pid, signal.SIGTERM)
        processo.wait()


def como_terminou(processo, pasta):
    codigo = processo.wait()
    return f"conferir: o Neon terminou com código {codigo}; notas e log em {pasta}"


def construir_parser():
    p = argparse.ArgumentParser(prog="python -m scripts.video neon", description="Revisão do Neon (agy): o vídeo inteiro, ou só os trechos mudados")
    p.add_argument("video")
    p.add_argument("--pasta", required=True, help="onde ficam notas.json, rodada.jsonl e os trechos cortados")
    p.add_argument("--roteiro", help="o roteiro da parte (JSON)")
    p.add_argument("--conferir", help="o relatório do conferir deste vídeo (.md ou .json)")
    p.add_argument("--mudou", help="JSON [{\"t0\",\"t1\"}] com as janelas mudadas (a saída de `scripts.video mudou`): revisa só elas, ±2 s")
    p.add_argument("--notas-antes", help="as notas do Neon na versão anterior (JSON); as que caem nas janelas vão no pedido")
    p.add_argument("--o-que-mudou", help="uma frase sobre o que mudou, para o pedido")
    p.add_argument("--previa", help="a prévia leve do vídeo (--rascunho), mandada no lugar do final na primeira revisão")
    return p


def main(argv):
    a = construir_parser().parse_args(argv)
    try:
        saida = rodar(Rodada(a.video, a.pasta, a.roteiro, a.conferir, a.mudou, a.notas_antes, a.o_que_mudou, a.previa))
    except ErroDeRevisao as erro:
        sys.stderr.write(f"neon: {erro}\n")
        return 2
    sys.stdout.write(f"neon: notas em {saida}\n" if saida else "neon: nada mudou; não há o que revisar\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
