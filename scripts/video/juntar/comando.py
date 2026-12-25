import argparse
import contextlib
import json
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path

from scripts.video import log_etapas
from scripts.video.juntar import textos
from scripts.video.montar.base import FF, ErroDeMontagem, caminho_de, dizer, mmss
from scripts.video.montar.padrao import carregar

PAUSA_MINIMA_S = 0.5
LIMITE_S = 900
USO = "python -m scripts.video juntar"
DO_VIDEO = ("codec_name", "profile", "width", "height", "pix_fmt", "r_frame_rate", "time_base")


class ErroDeJuntar(Exception):
    pass


def filho(cmd, o_que):
    try:
        feito = subprocess.run(cmd, capture_output=True, text=True, timeout=LIMITE_S)
    except subprocess.TimeoutExpired as erro:
        raise ErroDeJuntar(f"{o_que}: passou de {LIMITE_S} s e foi parado") from erro
    if feito.returncode:
        raise ErroDeJuntar(f"{o_que}: o processo morreu (saida {feito.returncode}): {feito.stderr.strip()[-400:]}")
    return feito.stdout


def sondar(video):
    campos = ",".join((*DO_VIDEO, "nb_frames"))
    achado = json.loads(filho(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", f"stream={campos}", "-of", "json", str(video)], f"ler {video.name}"))
    s = achado["streams"][0]
    cima, baixo = (int(k) for k in s["r_frame_rate"].split("/"))
    return {"formato": {k: s.get(k) for k in DO_VIDEO}, "quadros": int(s["nb_frames"]), "fps": cima / baixo}


def caminhos_da_parte(raiz, nome, sufixo):
    lista = raiz / "partes" / f"{nome}.json"
    if not lista.is_file():
        raise ErroDeJuntar(f"nao achei {lista}")
    cfg = json.loads(lista.read_text(encoding="utf-8"))
    if not cfg.get("musica"):
        raise ErroDeJuntar(f"{nome} nao tem musica propria na lista da parte (campo `musica`); o juntar precisa dela")
    saida = caminho_de(raiz, cfg["saida"])
    video, trab = saida.with_name(saida.stem + sufixo + ".mp4"), raiz / "trabalho" / nome
    parte = {"nome": nome, "cfg": cfg, "video": video, "trab": trab, "legendas": trab / "legendas.ass", "lista": lista_do(video)}
    precisa = [video, parte["legendas"], parte["lista"], *(trab / n for n in ("som.wav", "musica.wav", "voz-pronta.wav"))]
    faltam = [str(p) for p in precisa if not p.is_file()]
    if faltam:
        raise ErroDeJuntar(f"{nome} nao esta montada por inteiro; faltam: {', '.join(faltam)}")
    return parte


def ler_partes(raiz, nomes, sufixo):
    from scripts.video.juntar import som

    partes = [caminhos_da_parte(raiz, n, sufixo) for n in nomes]
    for p in partes:
        p.update(sondar(p["video"]))
        if p["formato"] != partes[0]["formato"]:
            raise ErroDeJuntar(f"{p['nome']} tem outro formato de video que {partes[0]['nome']}: {p['formato']} e {partes[0]['formato']}")
        p["amostras"], p["cortes"] = som.conferir_pecas(p), p["lista"].read_text(encoding="utf-8")
        textos.conferir_cortes(p["nome"], p["cortes"], p["quadros"] / p["fps"])
    if len({p["cfg"]["musica"] for p in partes}) > 1:
        dizer(f"aviso: as partes tem musicas diferentes; vale a de {partes[0]['nome']}")
    return partes


def comecos(partes):
    antes, saida = 0, []
    for p in partes:
        saida.append(antes / p["fps"])
        antes += p["quadros"]
    return saida


def fazer_som(partes, args, destino):
    from scripts.video.juntar import som

    prontas = [som.medir(p["trab"], p["amostras"], args.timbre.get(p["nome"])) for p in partes]
    precisa, aberta = sum(p.n for p in prontas) + round(args.adianta_musica * som.SR), destino.with_name("musica-aberta.wav")
    filho(FF + ["-threads", "2", "-i", str(caminho_de(args.raiz, partes[0]["cfg"]["musica"])), "-vn", "-ac", "2", "-ar", str(som.SR), "-c:a", "pcm_s16le", str(aberta)], "abrir a musica")
    with som.Musica(aberta, precisa) as musica:
        pico = som.misturar(prontas, musica, args.adianta_musica, destino)
    aberta.unlink()
    return pico, som.pausas(prontas)


def fazer_video(partes, som, tmp, trab):
    lista = trab / "lista.txt"
    lista.write_text("".join(f"file '{p['video'].resolve()}'\n" for p in partes), encoding="utf-8")
    filho(FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-i", str(som), "-map", "0:v", "-map", "1:a", "-c:v", "copy", *carregar().codificacao.final_audio,
                "-movflags", "+faststart", str(tmp)], "juntar os videos")
    esperados, feitos = sum(p["quadros"] for p in partes), sondar(tmp)["quadros"]
    if feitos != esperados:
        raise ErroDeJuntar(f"o video junto tem {feitos} quadros e as partes somam {esperados}")


def avisar_pausas(pausas, onde):
    for pausa, t in zip(pausas, onde[1:]):
        dizer(f"{'aviso: ' if pausa < PAUSA_MINIMA_S else ''}emenda em {mmss(t)}: {pausa:.2f} s de pausa na fala (minimo {PAUSA_MINIMA_S:g} s)")


def lista_do(video):
    return video.with_name(video.stem + "-lista-de-cortes.md")


def juntar(args):
    sufixo = "-rascunho" if args.rascunho else ""
    fim, trab = args.raiz / f"{args.saida}{sufixo}.mp4", args.raiz / "trabalho" / args.saida
    if existe := [p for p in (fim, lista_do(fim), trab) if p.exists()]:
        so_a_pasta = " (sem video pronto: pode ser sobra de uma juncao que morreu)" if existe == [trab] else ""
        raise ErroDeJuntar(f"{args.saida} ja existe: {existe[0]}{so_a_pasta}; de outro nome a versao nova")
    partes = ler_partes(args.raiz, args.partes, sufixo)
    onde = comecos(partes)
    trab.mkdir(parents=True)
    try:
        pico, pausas = gravar(args, partes, onde, fim)
    except BaseException:
        shutil.rmtree(trab)
        raise
    avisar_pausas(pausas, onde)
    dizer(f"{fim}: {sum(p['quadros'] for p in partes)} quadros, pico {pico:.2f}")


def gravar(args, partes, onde, fim):
    trab = args.raiz / "trabalho" / args.saida
    pico, pausas = fazer_som(partes, args, trab / "som.wav")
    (trab / "legendas.ass").write_text(textos.legendas([p["legendas"].read_text(encoding="utf-8") for p in partes], onde), encoding="utf-8")
    tmp = trab / "video.tmp.mp4"
    fazer_video(partes, trab / "som.wav", tmp, trab)
    cortes = trab / "lista-de-cortes.md"
    cortes.write_text(textos.lista_de_cortes(fim.stem, args.partes, [p["cortes"] for p in partes], onde), encoding="utf-8")
    cortes.rename(lista_do(fim))
    try:
        tmp.rename(fim)
    except BaseException:
        lista_do(fim).unlink()
        raise
    return pico, pausas


def ler_timbre(texto):
    nome, _, valores = texto.partition("=")
    try:
        agudo, grave = (float(v) for v in valores.split(","))
    except ValueError as erro:
        raise argparse.ArgumentTypeError(f"{texto!r} nao e PARTE=AGUDO,GRAVE, em dB") from erro
    return nome, (agudo, grave)


def segundos_positivos(texto):
    valor = float(texto)
    if not 0 <= valor <= 600:
        raise argparse.ArgumentTypeError("o adiantamento vai de 0 a 600 s")
    return valor


def ler_args(argv):
    p = argparse.ArgumentParser(prog=USO, description="junta partes ja montadas num video so, com a musica continua, as legendas e a lista de cortes do video inteiro")
    p.add_argument("saida", help="nome do video junto, por exemplo video-completo-v5")
    p.add_argument("partes", nargs="+", help="nomes das partes, na ordem, por exemplo parte-1-v8.4 parte-2-v5.6")
    p.add_argument("--raiz", type=Path, default=Path("."))
    p.add_argument("--rascunho", action="store_true", help="junta os rascunhos das partes")
    p.add_argument("--adianta-musica", type=segundos_positivos, default=0.0, metavar="S", help="comeca a musica S segundos adiante, para a emenda nao cair numa pausa dela (padrao 0)")
    p.add_argument("--timbre", type=ler_timbre, action="append", default=[], metavar="PARTE=AGUDO,GRAVE", help="dB na voz da parte acima de 6 kHz e abaixo de 110 Hz (padrao: nada)")
    args = p.parse_args(argv)
    if len(args.partes) < 2:
        p.error("de pelo menos duas partes")
    args.timbre = dict(args.timbre)
    if sobra := set(args.timbre) - set(args.partes):
        p.error(f"--timbre de parte que nao esta na lista: {', '.join(sorted(sobra))}")
    return args


@contextlib.contextmanager
def sigterm_limpa():
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    antes = signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, antes)


def main(argv):
    args = ler_args(argv)
    log_etapas.anotar(versao=args.saida)
    try:
        with sigterm_limpa():
            juntar(args)
    except (ErroDeJuntar, ErroDeMontagem, OSError, ValueError, KeyError) as erro:
        sys.stderr.write(f"juntar: {erro}\n")
        return 1
    return 0
