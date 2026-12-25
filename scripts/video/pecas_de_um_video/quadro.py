import json
import statistics
import subprocess

from scripts.video.montar.base import FF, par, rodar
from scripts.video.pecas_de_um_video.falado import ErroDePecas

LARGURA_DA_AMOSTRA = 960
FOLGA_DO_ROSTO = 0.12


def sondar(video):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", str(video)], capture_output=True, text=True)
    if r.returncode:
        raise ErroDePecas(f"não consegui abrir {video}: {r.stderr.strip()[:200]}")
    dados = json.loads(r.stdout)
    imagem = next((s for s in dados["streams"] if s["codec_type"] == "video"), None)
    if imagem is None or not any(s["codec_type"] == "audio" for s in dados["streams"]):
        raise ErroDePecas(f"{video} precisa ter imagem e som")
    return {"largura": imagem["width"], "altura": imagem["height"], "duracao": float(dados["format"]["duration"])}


def recorte(largura, altura, centro=0.5):
    w, h = min(largura, par(altura * 9 / 16)), min(altura, par(largura * 16 / 9))
    x = min(max(0, centro * largura - w / 2), largura - w)
    return {"w": par(w), "h": par(h), "x": par(x), "y": par((altura - h) / 2)}


def rostos(video, inicio, fim, sonda):
    try:
        import cv2
        import numpy
    except ImportError:
        return None
    altura = par(LARGURA_DA_AMOSTRA * sonda["altura"] / sonda["largura"])
    comando = [*FF, "-threads", "2", "-ss", f"{inicio:.3f}", "-t", f"{fim - inicio:.3f}", "-i", str(video),
               "-vf", f"fps=1,scale={LARGURA_DA_AMOSTRA}:{altura},format=gray", "-f", "rawvideo", "-"]
    r = rodar(comando, stdout=subprocess.PIPE)
    quadros = numpy.frombuffer(r.stdout, dtype=numpy.uint8).reshape(-1, altura, LARGURA_DA_AMOSTRA)
    leitor = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    minimo = altura // 9
    achados = []
    for k, q in enumerate(quadros):
        for x, _, w, _ in leitor.detectMultiScale(q, 1.1, 7, minSize=(minimo, minimo)):
            achados.append((k, float(x) / LARGURA_DA_AMOSTRA, float(x + w) / LARGURA_DA_AMOSTRA))
    return achados


def _meio(rosto):
    return (rosto[1] + rosto[2]) / 2


def assunto(achados, largura_do_corte):
    if not achados:
        return []
    perto = max(([b for b in achados if abs(_meio(b) - _meio(a)) <= largura_do_corte / 2] for a in achados), key=len)
    centro = statistics.median(_meio(b) for b in perto)
    por_segundo = {}
    for b in perto:
        if b[0] not in por_segundo or abs(_meio(b) - centro) < abs(_meio(por_segundo[b[0]]) - centro):
            por_segundo[b[0]] = b
    return sorted(por_segundo.values())


def enquadrar(achados, sonda, manual=None):
    fatia = recorte(sonda["largura"], sonda["altura"])["w"] / sonda["largura"]
    if manual is not None:
        return {"centro": manual, "modo": "centro escolhido à mão", "rostos": 0, "fora": 0}
    donos = assunto(achados or [], fatia)
    if not donos:
        return {"centro": 0.5, "modo": "meio da tela: nenhum rosto achado, confira", "rostos": 0, "fora": 0}
    centro = (min(b[1] for b in donos) + max(b[2] for b in donos)) / 2
    if max(b[2] for b in donos) - min(b[1] for b in donos) > fatia * (1 - FOLGA_DO_ROSTO):
        centro = statistics.median(_meio(b) for b in donos)
    esquerda = min(max(0.0, centro - fatia / 2), 1 - fatia)
    fora = sum(b[1] < esquerda or b[2] > esquerda + fatia for b in donos)
    return {"centro": round(centro, 4), "modo": "rosto", "rostos": len(donos), "fora": fora}
