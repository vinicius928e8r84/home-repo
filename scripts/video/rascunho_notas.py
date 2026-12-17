import argparse
import json
import os
import re
import shutil
import subprocess
import sys

AUDIOS = (".wav", ".m4a", ".mp3", ".mp4", ".ogg", ".flac", ".webm", ".mkv")
CARIMBO = re.compile(r"^\s*\[[\d:.\s-]+\]\s*")
FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
MINIMO_DE_PALAVRAS = 4
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TETO_DO_WHISPER = ("systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "nice", "-n", "19")
MAXIMO_DE_THREADS = 2


class ErroDeNotas(Exception):
    pass


def texto_do_json(dados):
    if isinstance(dados, dict):
        dados = dados.get("frases", dados.get("palavras"))
    if not isinstance(dados, list) or not dados:
        raise ErroDeNotas("o JSON de notas precisa ser uma lista (ou {frases: [...]}) de textos, frases com texto ou palavras")
    pedacos = []
    for item in dados:
        pedacos.append(item if isinstance(item, str) else str(item.get("texto", item.get("palavra", ""))))
    return "\n".join(pedacos) if any(" " in p for p in pedacos) else " ".join(pedacos)


def comando_do_whisper(caminho, faixa, threads):
    return [*TETO_DO_WHISPER, sys.executable, "-m", "scripts.video.rascunho_notas", caminho, "--faixa", str(faixa), "--threads", str(min(threads, MAXIMO_DE_THREADS))]


def transcrever(caminho, faixa, threads):
    if not shutil.which("systemd-run"):
        raise ErroDeNotas("sem systemd-run: o Whisper só roda com teto de 2 GB de memória; transcreva o áudio em outra máquina e passe o texto das notas")
    feito = subprocess.run(comando_do_whisper(caminho, faixa, threads), capture_output=True, text=True, cwd=RAIZ, check=False)
    if feito.returncode:
        raise ErroDeNotas(f"o Whisper falhou (saída {feito.returncode}): {feito.stderr.strip()[-300:]}")
    return feito.stdout.strip()


def transcrever_aqui(caminho, faixa, threads):
    from scripts.video import audio, transcricao

    try:
        motor = transcricao.carregar_modelo(min(threads, MAXIMO_DE_THREADS))
        with audio.pasta_de_trabalho() as pasta:
            wav = audio.extrair(caminho, os.path.join(pasta, "voz.wav"), faixa)
            palavras = transcricao.transcrever(motor, wav)
    except (audio.ErroDeAudio, transcricao.ErroDeTranscricao) as erro:
        raise ErroDeNotas(str(erro)) from erro
    return " ".join(p["palavra"] for p in palavras)


def ler_texto(caminho, faixa=0, threads=2):
    if not os.path.isfile(caminho):
        raise ErroDeNotas(f"o arquivo {caminho} não existe")
    extensao = os.path.splitext(caminho)[1].lower()
    if extensao in AUDIOS:
        return transcrever(caminho, faixa, threads)
    with open(caminho, encoding="utf-8") as arquivo:
        bruto = arquivo.read()
    if extensao == ".json":
        return texto_do_json(json.loads(bruto))
    return bruto


def normalizar(texto):
    return " ".join(re.findall(r"[a-z0-9']+", texto.lower()))


def frases_das_notas(texto):
    candidatas = []
    for linha in texto.splitlines():
        linha = CARIMBO.sub("", linha).strip()
        candidatas += [f.strip() for f in FIM_DE_FRASE.split(linha) if f.strip()]
    vistas, saida = set(), []
    for frase in candidatas:
        chave = normalizar(frase)
        if len(chave.split()) >= MINIMO_DE_PALAVRAS and chave not in vistas:
            vistas.add(chave)
            saida.append(frase)
    chaves = [normalizar(f) for f in saida]
    return [f for f, c in zip(saida, chaves) if not any(c != outra and c in outra for outra in chaves)]


def main(argv):
    parser = argparse.ArgumentParser(prog="python -m scripts.video.rascunho_notas", description="Transcreve o áudio do dono (roda sob systemd-run pelo rascunho)")
    parser.add_argument("audio")
    parser.add_argument("--faixa", type=int, default=0)
    parser.add_argument("--threads", type=int, default=MAXIMO_DE_THREADS)
    args = parser.parse_args(argv)
    try:
        sys.stdout.write(transcrever_aqui(args.audio, args.faixa, args.threads) + "\n")
    except ErroDeNotas as erro:
        sys.stderr.write(f"rascunho_notas: {erro}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
