import os
import statistics

import cv2

from scripts.pesquisa import coleta, folha
from scripts.pesquisa.quadros import detector_de_rosto, maior_rosto

ROSTO_NA_MINIATURA = 0.12


def medir(caminho, detector):
    imagem = cv2.imread(caminho)
    if imagem is None:
        return None
    hsv = cv2.cvtColor(imagem, cv2.COLOR_BGR2HSV)
    bordas = cv2.Canny(cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY), 100, 200)
    return {"rosto": round(maior_rosto(imagem, detector), 3), "brilho": round(float(hsv[:, :, 2].mean()) / 255, 2),
            "saturacao": round(float(hsv[:, :, 1].mean()) / 255, 2), "bordas": round(float((bordas > 0).mean()), 3)}


def resumir(medidas):
    medidas = [m for m in medidas if m]
    if not medidas:
        return None
    return {"n": len(medidas), "com_rosto_pct": round(100 * sum(1 for m in medidas if m["rosto"] >= ROSTO_NA_MINIATURA) / len(medidas)),
            "brilho_mediano": round(statistics.median(m["brilho"] for m in medidas), 2),
            "saturacao_mediana": round(statistics.median(m["saturacao"] for m in medidas), 2),
            "bordas_medianas": round(statistics.median(m["bordas"] for m in medidas), 3)}


def estudar(estudo, pasta):
    pasta_img = os.path.join(pasta, "miniaturas")
    os.makedirs(pasta_img, exist_ok=True)
    detector = detector_de_rosto()
    saida = {}
    for grupo in ("melhores", "piores"):
        medidas = []
        for video in estudo[grupo]:
            destino = os.path.join(pasta_img, video["id"] + ".jpg")
            if not os.path.exists(destino):
                coleta.baixar_miniatura(video["id"], destino)
            medidas.append(medir(destino, detector) if os.path.exists(destino) else None)
        folha.folha_de_miniaturas(estudo[grupo], pasta_img, os.path.join(pasta, f"folha-{grupo}.jpg"))
        saida[grupo] = resumir(medidas)
    return saida
