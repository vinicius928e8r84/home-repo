import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.video.revisar import entrada, ia
from scripts.video.revisar.entrada import ErroDeRevisao, ler_json

MODELO = "gemini-4-neon-medium"
MARGEM_S = 2.0
HOMES_DO_AGY = ("/tmp/agy-home", "/home/factory/video-dados/agy-home")
REPO = Path(__file__).resolve().parents[3]


def agy():
    home = os.environ.get("AGY_HOME") or next((h for h in HOMES_DO_AGY if Path(h, "bin", "agy").is_file()), None)
    if not home:
        raise ErroDeRevisao("não achei o agy (AGY_HOME/bin/agy); sem ele o Neon não roda")
    return home, str(Path(home, "bin", "agy"))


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
    return [(a, b) for a, b in juntas if b > a]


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


def pedido(video, saida, roteiro=None, janelas=(), trechos=(), notas_antes=(), mudou=None, conferir=None):
    entradas = [f"- guia de estilo e travas: {REPO}/docs/video/estilo.md e {REPO}/docs/video/travas/ (leia o que tocar o que você ver)"]
    entradas += [f"- roteiro: {roteiro} (leia só as cenas que cobrem o que você vai ver)"] if roteiro else []
    entradas += [f"- relatório do conferir (o que a máquina já mediu; não repita): {conferir}"] if conferir else []
    if trechos:
        corpo = [f"Este é um segundo passe. Só mudaram estes trechos de {Path(video).name}, cortados sem recodificar:"]
        corpo += [f"- {t} = {a:.1f}–{b:.1f} s do vídeo novo" for t, (a, b) in zip(trechos, janelas)]
        corpo += [f"O que mudou: {mudou}"] if mudou else []
        corpo += ["Notas do passe anterior nesses minutos (diga se cada uma foi resolvida ou segue valendo):", json.dumps(list(notas_antes), ensure_ascii=False)] if notas_antes else []
        corpo += ["O resto do vídeo ficou igual e já foi revisado: não comente fora desses trechos. As horas das notas são do vídeo novo, não do trecho."]
    else:
        corpo = [f"Assista e ouça {video} inteiro."]
    return "\n".join([f"Você é o revisor por IA deste vídeo (docs/video/processo.md, etapa 7). Entradas:", *entradas, "", *corpo, "",
                      f"Grave em {saida} só uma lista JSON de até 20 notas, as mais graves, cada uma com t (MM:SS.s), o_que, conserto, gravidade (alta, media, baixa) e tipo. Lista vazia se está limpo."])


def rodar(video, pasta, roteiro=None, mudou_json=None, notas_antes=None, mudou=None, conferir=None, previa=None):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / "notas.json"
    saida.unlink(missing_ok=True)
    home, binario = agy()
    janelas, trechos = (), ()
    if mudou_json:
        janelas = janelas_de(mudou_json, entrada.sondar(video)["duracao"])
        trechos = cortar(video, janelas, pasta / "trechos")
    texto = pedido(previa or video, saida, roteiro, janelas, trechos, notas_das_janelas(notas_antes, janelas), mudou, conferir)
    comando = [binario, "-p", texto, "--model", MODELO, "--dangerously-skip-permissions", "--add-dir", str(pasta), "--add-dir", str(Path(video).parent), "--add-dir", str(REPO), "--output-format", "stream-json"]
    with open(pasta / "rodada.jsonl", "w", encoding="utf-8") as log:
        codigo = subprocess.run(comando, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env={**os.environ, "HOME": home}, check=False).returncode
    (pasta / ".rc").write_text(f"rc={codigo}\n", encoding="utf-8")
    if not saida.is_file():
        raise ErroDeRevisao(f"o Neon terminou (código {codigo}) sem gravar {saida}; veja {pasta / 'rodada.jsonl'}")
    ia.ler(saida, entrada.sondar(video)["duracao"])
    return saida


def disparar(video, pasta, *extras):
    Path(pasta).mkdir(parents=True, exist_ok=True)
    comando = ["nice", "-n", "19", sys.executable, "-m", "scripts.video.revisar.neon", str(video), "--pasta", str(pasta), *extras]
    return subprocess.Popen(comando, stdout=open(Path(pasta) / "neon.log", "w", encoding="utf-8"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)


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
        saida = rodar(a.video, a.pasta, a.roteiro, a.mudou, a.notas_antes, a.o_que_mudou, a.conferir, a.previa)
    except ErroDeRevisao as erro:
        sys.stderr.write(f"neon: {erro}\n")
        return 2
    sys.stdout.write(f"neon: notas em {saida}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
