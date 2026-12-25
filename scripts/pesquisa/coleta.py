import glob
import json
import os
import re
import subprocess
import time
import urllib.request

from scripts.pesquisa import pagina

YTDLP = os.environ.get("PESQUISA_YTDLP", os.path.expanduser("~/video-venv/bin/yt-dlp"))
PAUSA_S = float(os.environ.get("PESQUISA_PAUSA_S", "1.5"))
ABAS = ("videos", "shorts", "streams")
TEMPO_LIMITE_S = 900
PAUSA_DA_LEGENDA_S = float(os.environ.get("PESQUISA_PAUSA_DA_LEGENDA_S", "20"))


BLOQUEIO_DA_LISTA = re.compile(r"sign in to confirm you.{1,3}re not a bot", re.IGNORECASE)


class ErroDeLista(Exception):
    pass


class ListaBloqueada(ErroDeLista):
    pass


class SemVideos(ErroDeLista):
    pass


def base_da_url(url):
    url = url.strip().rstrip("/")
    for aba in ABAS:
        if url.endswith("/" + aba):
            return url[: -len(aba) - 1]
    return url


def rodar(argumentos, tempo=TEMPO_LIMITE_S):
    comando = ["nice", "-n", "19", YTDLP, "--no-cookies", "--ignore-config", "--sleep-requests", "1"] + argumentos
    resposta = subprocess.run(comando, capture_output=True, text=True, timeout=tempo, check=False)
    time.sleep(PAUSA_S)
    return resposta


def listar_aba(url, aba):
    try:
        resposta = rodar(["--flat-playlist", "--extractor-args", "youtubetab:approximate_date", "-J", f"{base_da_url(url)}/{aba}"])
    except subprocess.TimeoutExpired:
        return {"entries": [], "erro": "tempo esgotado", "bloqueado": False}
    bloqueado = bool(BLOQUEIO_DA_LISTA.search(resposta.stderr))
    if not resposta.stdout.strip():
        return {"entries": [], "erro": resposta.stderr.strip()[-300:], "bloqueado": bloqueado}
    try:
        dados = json.loads(resposta.stdout)
    except ValueError:
        return {"entries": [], "erro": "resposta que não é JSON", "bloqueado": bloqueado}
    if not isinstance(dados, dict):
        return {"entries": [], "erro": "aba vazia ou sem acesso", "bloqueado": bloqueado}
    dados["erro"] = None
    dados["bloqueado"] = bloqueado
    return dados


def resumir_entrada(entrada, aba):
    return {
        "id": entrada.get("id"),
        "titulo": entrada.get("title") or "",
        "views": entrada.get("view_count"),
        "duracao_s": entrada.get("duration"),
        "data_aprox": entrada.get("timestamp"),
        "aba": aba,
    }


def listar_canal(url):
    saida = {"url": base_da_url(url), "videos": [], "erros": []}
    for aba in ABAS:
        dados = listar_aba(url, aba)
        if dados.get("bloqueado"):
            raise ListaBloqueada(f"o YouTube bloqueou a lista da aba {aba}: {dados['erro']}")
        if dados.get("erro"):
            saida["erros"].append({"aba": aba, "erro": dados["erro"]})
        for chave in ("channel", "channel_id", "uploader_id", "description"):
            if dados.get(chave) and not saida.get(chave):
                saida[chave] = dados[chave]
        saida["videos"] += [resumir_entrada(e, aba) for e in dados.get("entries") or [] if e.get("id")]
    if not saida["videos"]:
        raise SemVideos("a lista não trouxe nenhum vídeo" + (f" ({saida['erros'][0]['erro']})" if saida["erros"] else ""))
    return saida


ESTADO = {"bloqueado": False}


def legenda_do_video(video_id):
    if ESTADO["bloqueado"]:
        return None, "RequestBlocked (já bloqueado nesta rodada; sem insistir)"
    try:
        from youtube_transcript_api import (
            RequestBlocked,
            YouTubeTranscriptApi,
            YouTubeTranscriptApiException,
        )
    except ImportError:
        return None, "ImportError"
    try:
        trechos = YouTubeTranscriptApi().fetch(video_id, languages=["en"]).to_raw_data()
    except RequestBlocked as bloqueio:
        ESTADO["bloqueado"] = True
        return None, type(bloqueio).__name__
    except (YouTubeTranscriptApiException, OSError) as falha:
        return None, type(falha).__name__
    time.sleep(PAUSA_DA_LEGENDA_S)
    return trechos, None


def baixar_video_pequeno(video_id, pasta):
    os.makedirs(pasta, exist_ok=True)
    modelo = os.path.join(pasta, "video.%(ext)s")
    resposta = rodar(["-f", "worstvideo[height>=360]+worstaudio/worst[height>=360]/worst", "--no-playlist", "--no-part",
                      "-o", modelo, f"https://www.youtube.com/watch?v={video_id}"], tempo=1800)
    achados = [c for c in glob.glob(os.path.join(pasta, "video.*")) if not c.endswith(".part")]
    return (achados[0], None) if achados else (None, resposta.stderr.strip().splitlines()[-1][:200] if resposta.stderr.strip() else "sem arquivo")


def baixar_quadros_do_youtube(video_id, pasta):
    os.makedirs(pasta, exist_ok=True)
    achados = []
    for numero in (1, 2, 3):
        destino = os.path.join(pasta, f"q{numero}.jpg")
        try:
            dados = baixar_bytes(f"https://i.ytimg.com/vi/{video_id}/maxres{numero}.jpg")
        except OSError:
            continue
        with open(destino, "wb") as arquivo:
            arquivo.write(dados)
        achados.append(destino)
    return achados


def baixar_bytes(url):
    with urllib.request.urlopen(url, timeout=30) as resposta:
        dados = resposta.read()
    time.sleep(0.3)
    return dados


def baixar_miniatura(video_id, destino):
    for nome in ("maxresdefault", "hqdefault"):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{video_id}/{nome}.jpg", timeout=30) as resposta:
                dados = resposta.read()
        except OSError:
            continue
        if len(dados) > 5000:
            with open(destino, "wb") as arquivo:
                arquivo.write(dados)
            time.sleep(0.3)
            return destino
    return None


def completar_curtos(videos, conhecidos, maximo=40):
    feitos = 0
    for video in videos:
        if video["aba"] != "shorts":
            continue
        antigo = conhecidos.get(video["id"])
        if antigo and antigo.get("views") is not None:
            video.update({c: antigo[c] for c in ("views", "duracao_s", "data_aprox") if c in antigo})
            continue
        if feitos >= maximo:
            continue
        try:
            info = pagina.ler(video["id"])
        except OSError:
            info = None
        feitos += 1
        if info:
            video.update({"views": info["views"], "data_aprox": time.mktime(time.strptime(info["data"], "%Y%m%d")) if info["data"] else None})
    return videos
