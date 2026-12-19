import argparse
import json
import os
import shutil
import subprocess
import sys
import wave

from scripts.freios import saida_utf8

TETO_DO_WHISPER = ("systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "nice", "-n", "19")
MAXIMO_DE_THREADS = 2
PAUSA_S = 1.0
CLIPS_POR_LOTE = 8
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
USO = """Põe em cada frase do dados.json do treino o campo "whisper": o tempo de cada palavra que o Whisper ouve no áudio modelo.

É a medida que a trava das fatias usa para saber onde as palavras estão, diferente da que o gerador dos cortes usa (as marcas da voz sintética).
Os áudios próprios das fatias (voz/fatias/*.mp3) levam o campo "whisper" no arquivo .json ao lado. Só mede o que ainda não tem o campo (ou tudo, com --refazer). Roda sob systemd-run com teto de 4 GB, nice 19 e 2 threads, uma frase por vez."""


class ErroDeMedida(Exception):
    pass


def _frases(dados):
    for cena in dados.get("cenas", []):
        for ponto in cena.get("pontos", []):
            yield from ponto.get("frases", [])


def palavra_medida(palavra):
    return {"t": palavra["palavra"], "inicio": palavra["inicio"], "fim": palavra["fim"]}


def medir_frase(motor, caminho):
    from scripts.video import audio, transcricao

    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(caminho, os.path.join(pasta, "frase.wav"), faixa=0)
        return [palavra_medida(p) for p in transcricao.transcrever(motor, wav)]


def _clips(dados):
    vistos = []
    for frase in _frases(dados):
        for grupo in (frase.get("fatias") or {}).values():
            vistos += [f["audio"] for f in grupo if f.get("audio")]
    return list(dict.fromkeys(vistos))


def _lateral(pasta, relativo):
    with open(os.path.join(pasta, relativo + ".json"), encoding="utf-8") as arquivo:
        return json.load(arquivo)


def _guardar_lateral(pasta, relativo, lateral):
    with open(os.path.join(pasta, relativo + ".json"), "w", encoding="utf-8") as arquivo:
        json.dump(lateral, arquivo, ensure_ascii=False)


def _juntar(caminhos, destino):
    inicios, quadros, parametros = [], [], None
    for caminho in caminhos:
        with wave.open(caminho) as arquivo:
            parametros = parametros or arquivo.getparams()
            inicios.append(sum(len(q) for q in quadros) / parametros.sampwidth / parametros.framerate)
            quadros.append(arquivo.readframes(arquivo.getnframes()))
            quadros.append(bytes(int(PAUSA_S * parametros.framerate) * parametros.sampwidth))
    with wave.open(destino, "wb") as saida:
        saida.setparams(parametros)
        saida.writeframes(b"".join(quadros))
    return inicios


def medir_lote(motor, pasta, relativos):
    from scripts.video import audio, transcricao

    with audio.pasta_de_trabalho() as trabalho:
        wavs = [audio.extrair(os.path.join(pasta, r), os.path.join(trabalho, f"{k}.wav"), faixa=0) for k, r in enumerate(relativos)]
        inicios = _juntar(wavs, os.path.join(trabalho, "lote.wav"))
        palavras = transcricao.transcrever(motor, os.path.join(trabalho, "lote.wav"))
    fins = [*inicios[1:], float("inf")]
    return [
        [
            {**palavra_medida(p), "inicio": round(p["inicio"] - de, 3), "fim": round(p["fim"] - de, 3)}
            for p in palavras
            if de <= (p["inicio"] + p["fim"]) / 2 < ate - PAUSA_S / 2
        ]
        for de, ate in zip(inicios, fins)
    ]


def medir_clips(dados, pasta, motor, refazer=False):
    faltam = [r for r in _clips(dados) if refazer or not _lateral(pasta, r).get("whisper")]
    for k in range(0, len(faltam), CLIPS_POR_LOTE):
        lote = faltam[k:k + CLIPS_POR_LOTE]
        for relativo, palavras in zip(lote, medir_lote(motor, pasta, lote)):
            palavras = palavras or medir_lote(motor, pasta, [relativo])[0]
            _guardar_lateral(pasta, relativo, {**_lateral(pasta, relativo), "whisper": palavras})
    return len(faltam)


def medir(dados, pasta, motor, opcoes=(False, None)):
    refazer, gravar = opcoes
    feitas = 0
    for frase in _frases(dados):
        if frase.get("whisper") and not refazer:
            continue
        frase["whisper"] = medir_frase(motor, os.path.join(pasta, frase["audio"]))
        feitas += 1
        if gravar:
            gravar(dados)
    return feitas + medir_clips(dados, pasta, motor, refazer)


def comando(caminho, refazer):
    return [*TETO_DO_WHISPER, sys.executable, "-m", "scripts.video.fatias_whisper", "--aqui", caminho, *(["--refazer"] if refazer else [])]


def guardar(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False)


def rodar_aqui(caminho, refazer):
    from scripts.video import transcricao

    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    motor = transcricao.carregar_modelo(MAXIMO_DE_THREADS)
    feitas = medir(dados, os.path.dirname(os.path.abspath(caminho)), motor, (refazer, lambda d: guardar(caminho, d)))
    sys.stdout.write(f"{feitas} áudios medidos pelo Whisper\n")
    return 0


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="fatias_whisper", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("dados", help="dados.json do treino (os áudios ficam ao lado dele)")
    analisador.add_argument("--refazer", action="store_true", help="mede de novo também as frases que já têm o campo")
    analisador.add_argument("--aqui", action="store_true", help="roda neste processo, sem o teto de memória (uso interno)")
    argumentos = analisador.parse_args(argv)
    if argumentos.aqui:
        return rodar_aqui(argumentos.dados, argumentos.refazer)
    if not shutil.which("systemd-run"):
        sys.stderr.write("fatias_whisper: sem systemd-run; o Whisper só roda com teto de memória\n")
        return 2
    return subprocess.run(comando(argumentos.dados, argumentos.refazer), cwd=RAIZ, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
