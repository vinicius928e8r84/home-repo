import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.video import log_etapas
from scripts.video.juntar import textos
from scripts.video.montar.base import FF, caminho_de, dizer, mmss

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
    saida = caminho_de(raiz, cfg["saida"])
    video, trab = saida.with_name(saida.stem + sufixo + ".mp4"), raiz / "trabalho" / nome
    parte = {"nome": nome, "cfg": cfg, "video": video, "trab": trab, "legendas": trab / "legendas.ass", "lista": video.with_name(video.stem + "-lista-de-cortes.md")}
    precisa = [video, parte["legendas"], parte["lista"], *(trab / n for n in ("som.wav", "musica.wav", "voz-pronta.wav"))]
    faltam = [str(p) for p in precisa if not p.is_file()]
    if faltam:
        raise ErroDeJuntar(f"{nome} nao esta montada por inteiro; faltam: {', '.join(faltam)}")
    return parte


def ler_partes(raiz, nomes, sufixo):
    partes = [caminhos_da_parte(raiz, n, sufixo) for n in nomes]
    for p in partes:
        p.update(sondar(p["video"]))
        if p["formato"] != partes[0]["formato"]:
            raise ErroDeJuntar(f"{p['nome']} tem outro formato de video que {partes[0]['nome']}: {p['formato']} e {partes[0]['formato']}")
    return partes


def comecos(partes):
    antes, saida = 0, []
    for p in partes:
        saida.append(antes / p["fps"])
        antes += p["quadros"]
    return saida


def fazer_som(partes, args, destino):
    from scripts.video.juntar import som

    prontas = [som.sem_a_musica(p["trab"], round(p["quadros"] * som.SR / p["fps"]), args.timbre.get(p["nome"])) for p in partes]
    limpos, volumes, vozes = zip(*prontas)
    musica = som.musica_inteira(caminho_de(args.raiz, partes[0]["cfg"]["musica"]), sum(map(len, limpos)), args.adianta_musica)
    return som.misturar(limpos, volumes, musica, destino), som.pausas(vozes)


def fazer_video(partes, som, tmp, trab):
    lista = trab / "lista.txt"
    lista.write_text("".join(f"file '{p['video'].resolve()}'\n" for p in partes), encoding="utf-8")
    filho(FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-i", str(som), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(tmp)], "juntar os videos")
    esperados, feitos = sum(p["quadros"] for p in partes), sondar(tmp)["quadros"]
    if feitos != esperados:
        raise ErroDeJuntar(f"o video junto tem {feitos} quadros e as partes somam {esperados}")


def avisar_pausas(pausas, onde):
    for pausa, t in zip(pausas, onde[1:]):
        dizer(f"{'aviso: ' if pausa < PAUSA_MINIMA_S else ''}emenda em {mmss(t)}: {pausa:.2f} s de pausa na fala (minimo {PAUSA_MINIMA_S:g} s)")


def juntar(args):
    sufixo = "-rascunho" if args.rascunho else ""
    fim, trab = args.raiz / f"{args.saida}{sufixo}.mp4", args.raiz / "trabalho" / args.saida
    if fim.exists() or trab.exists():
        raise ErroDeJuntar(f"{args.saida} ja existe ({fim if fim.exists() else trab}); de outro nome a versao nova")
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
    cortes = textos.lista_de_cortes(fim.stem, args.partes, [p["lista"].read_text(encoding="utf-8") for p in partes], onde)
    tmp.rename(fim)
    fim.with_name(fim.stem + "-lista-de-cortes.md").write_text(cortes, encoding="utf-8")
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


def main(argv):
    args = ler_args(argv)
    log_etapas.anotar(versao=args.saida)
    try:
        juntar(args)
    except (ErroDeJuntar, OSError, ValueError, KeyError) as erro:
        sys.stderr.write(f"juntar: {erro}\n")
        return 1
    return 0
