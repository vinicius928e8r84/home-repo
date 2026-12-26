import hashlib
import json
import subprocess
import tempfile
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

VIDEO = ".mp4"
MAIOR_VIDEO = 512 * 1024 * 1024
MENOR_DURACAO, MAIOR_DURACAO = 0.5, 140
MENOR_LADO, LADO_CURTO, LADO_LONGO = 32, 1200, 1920
MAIOR_PROPORCAO = 2.39
MAIOR_FPS = 40
PRAZO = 60
SEM_MEDIDA = "não consegui ler o vídeo"
ARTIGO = "artigo"
ARTIGO_NAO_SAI = "O app ainda não manda artigo"
POR_CAMINHO = {
    "api": "a API do X aceita artigo, mas o app ainda não manda por ela",
    "site": "o Robô ainda não escreve artigo",
    "pc": "o Agente ainda não escreve artigo",
    "mao": "artigo se escreve em x.com, na aba Artigos, e o X só libera para quem assina",
}


def eh_video(nome):
    return bool(nome) and str(nome).endswith(VIDEO)


def eh_artigo(post):
    return post.get("tipo") == ARTIGO


def capa_de(nome):
    return nome.removesuffix(VIDEO) + ".jpg"


def _marca(arquivo):
    estado = arquivo.stat()
    return str(arquivo), estado.st_ino, estado.st_size, estado.st_mtime_ns, estado.st_ctime_ns


@lru_cache(maxsize=256)
def _sha_lido(caminho, *_):
    with open(caminho, "rb") as aberto:
        return hashlib.file_digest(aberto, "sha256").hexdigest()


def sha(arquivo):
    return _sha_lido(*_marca(arquivo))


def _rodar(comando):
    return subprocess.run(comando, capture_output=True, timeout=PRAZO, check=True).stdout


@lru_cache(maxsize=256)
def _lido(caminho, *_):
    comando = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", caminho]
    try:
        return json.loads(_rodar(comando))
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def _faixas(lido, tipo):
    return [f for f in lido.get("streams", []) if f.get("codec_type") == tipo and not f.get("disposition", {}).get("attached_pic")]


def duracao(arquivo):
    return float(_lido(*_marca(arquivo)).get("format", {}).get("duration", 0))


def _da_imagem(faixa):
    if faixa.get("codec_name") != "h264" or faixa.get("pix_fmt") != "yuv420p":
        return "a imagem precisa ser H264 com cor 4:2:0"
    if faixa.get("field_order", "progressive") not in ("progressive", "unknown"):
        return "a imagem é entrelaçada"
    if faixa.get("sample_aspect_ratio", "1:1") not in ("1:1", "0:1", "N/A"):
        return "os pontos da imagem não são quadrados"
    curto, longo = sorted((int(faixa["width"]), int(faixa["height"])))
    if curto < MENOR_LADO or curto > LADO_CURTO or longo > LADO_LONGO:
        return f"a imagem tem {faixa['width']}x{faixa['height']} e o limite é {LADO_LONGO}x{LADO_CURTO}"
    if longo > MAIOR_PROPORCAO * curto:
        return "a imagem é comprida demais, o limite é 2,39 para 1"
    return "passa de 40 quadros por segundo, o limite do site do X" if Fraction(faixa.get("avg_frame_rate", "0/1")) > MAIOR_FPS else ""


def _do_som(faixas):
    if len(faixas) > 1:
        return "tem mais de uma faixa de som"
    if faixas and (faixas[0].get("codec_name"), faixas[0].get("profile", "LC")) != ("aac", "LC"):
        return "o som precisa ser AAC LC"
    return "o som precisa ser mono ou estéreo" if faixas and int(faixas[0].get("channels", 0)) not in (1, 2) else ""


def _do_tempo(segundos):
    if segundos < MENOR_DURACAO:
        return "tem menos de meio segundo"
    return f"tem {tempo(segundos)}, e sem assinatura o X aceita até {tempo(MAIOR_DURACAO)}" if segundos > MAIOR_DURACAO else ""


def falha(arquivo):
    if arquivo.stat().st_size > MAIOR_VIDEO:
        return "passa de 512 MB"
    lido = _lido(*_marca(arquivo))
    faixas = _faixas(lido, "video")
    try:
        if len(faixas) != 1 or "mp4" not in lido["format"]["format_name"]:
            return SEM_MEDIDA
        return _do_tempo(duracao(arquivo)) or _da_imagem(faixas[0]) or _do_som(_faixas(lido, "audio"))
    except (KeyError, ValueError, ZeroDivisionError):
        return SEM_MEDIDA


def tempo(segundos):
    minutos, resto = divmod(max(round(segundos), 1), 60)
    if not minutos:
        return f"{resto} s"
    return f"{minutos} min {resto} s" if resto else f"{minutos} min"


def capa(pasta, nome):
    destino = pasta / nome
    video = destino.with_suffix(VIDEO)
    if destino.is_file() or not video.is_file():
        return destino
    with tempfile.TemporaryDirectory(dir=pasta) as rascunho:
        pronta = Path(rascunho) / nome
        try:
            _rodar(["ffmpeg", "-v", "error", "-nostdin", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(pronta)])
            pronta.chmod(0o600)
            pronta.replace(destino)
        except (OSError, subprocess.SubprocessError):
            return destino
    return destino


def _anexo(img, partes):
    videos = [img / p["imagem"] for p in partes if eh_video(p["imagem"])]
    if videos:
        segundos = duracao(videos[0]) if videos[0].is_file() else 0
        return f"vídeo de {tempo(segundos)}" if segundos else "vídeo"
    return "imagem" if any(p["imagem"] for p in partes) else ""


def tipo(img, post, partes):
    if eh_artigo(post):
        return "Artigo"
    anexo = _anexo(img, partes)
    if len(partes) > 1:
        return f"Thread de {len(partes)} posts{f', com {anexo}' if anexo else ''}"
    return f"Post com {anexo}" if anexo else "Post só de texto"
