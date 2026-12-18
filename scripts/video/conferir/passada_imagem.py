import re
import subprocess

import numpy as np

from scripts.video.conferir.base import FF, LIMITES

LARGURA, ALTURA = 640, 360
JANELA_S = 0.1
FOLGA_S = 1e-6
CASCATA = "haarcascade_frontalface_default.xml"


def detector():
    import cv2

    cascata = cv2.CascadeClassifier(cv2.data.haarcascades + CASCATA)

    def achar(cinza):
        rostos = cascata.detectMultiScale(cinza, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24))
        if len(rostos) == 0:
            return None
        x, y, w, h = max(rostos, key=lambda r: r[2] * r[3])
        return (float(x + w / 2), float(y + h / 2), float(w))

    return achar


def recorte_do_canto(cinza):
    lim = LIMITES["imagem"]
    return cinza[int(ALTURA * lim["canto_y"]):, int(LARGURA * lim["canto_x"]):]


def instantes_do_registro(texto):
    return [float(v) for v in re.findall(r"pts_time:\s*(-?[0-9.]+)", texto)]


def quadros_da_janela(video, ini, fim):
    cmd = [a if a != "error" else "info" for a in FF] + ["-ss", f"{ini:.3f}", "-i", str(video), "-t", f"{fim - ini:.3f}", "-an", "-vf", f"showinfo,scale={LARGURA}:{ALTURA}:flags=area,format=gray", "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    feito = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    tamanho = LARGURA * ALTURA
    n = len(feito.stdout) // tamanho
    tempos = [ini + t for t in instantes_do_registro(feito.stderr.decode("utf-8", "replace"))]
    return [(tempos[i], np.frombuffer(feito.stdout, np.uint8, tamanho, i * tamanho).reshape(ALTURA, LARGURA)) for i in range(min(n, len(tempos)))]


def quadros_do_lado(video, ts):
    ts = [round(max(t, 0.0), 3) for t in ts]
    achados = quadros_da_janela(video, min(ts), max(ts) + JANELA_S)
    return [next((q for t_q, q in achados if t_q >= t - FOLGA_S), None) for t in ts]


def rosto_do_lado(video, ts, classe, achar):
    achados = []
    for q in quadros_do_lado(video, ts):
        if q is None:
            continue
        r = achar(q if classe == "camera" else recorte_do_canto(q))
        if r is not None:
            achados.append(r)
    if not achados:
        return None
    return tuple(float(np.median([r[i] for r in achados])) for i in range(3))


def classe_em(imagem, t):
    classes = imagem["classes"]
    return classes[min(max(int(t * imagem["taxa"]), 0), len(classes) - 1)]


def julgar_rosto(antes, depois):
    lim = LIMITES["passada"]
    if antes is None or depois is None:
        lado = "antes" if antes is None else "depois"
        return [f"sem rosto detectado {lado} do corte, não dá para comparar o enquadramento"]
    larg = (antes[2] + depois[2]) / 2
    desvio = float(np.hypot(depois[0] - antes[0], depois[1] - antes[1])) / larg
    escala = abs(depois[2] / antes[2] - 1)
    achados = []
    if desvio > lim["rosto_desvio"] + 1e-9:
        achados.append(f"o rosto muda de lugar {desvio:.2f} largura de rosto, no máximo {lim['rosto_desvio']:.2f}")
    if escala > lim["rosto_escala"] + 1e-9:
        achados.append(f"o rosto muda de tamanho {escala:.0%}, no máximo {lim['rosto_escala']:.0%}")
    return achados


def enquadramento_da_emenda(video, imagem, e, achar):
    classe = classe_em(imagem, e["t"] - 0.1)
    if classe != classe_em(imagem, e["t"] + 0.1) or classe not in LIMITES["imagem"]["classes_com_rosto"]:
        return None
    af = LIMITES["passada"]["rosto_afastamentos_s"]
    antes = rosto_do_lado(video, [e["t"] - d for d in af], classe, achar)
    depois = rosto_do_lado(video, [e["t"] + d for d in af], classe, achar)
    return julgar_rosto(antes, depois)
