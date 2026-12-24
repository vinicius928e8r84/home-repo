import json
import subprocess
import sys

import cv2
import numpy as np

LARGURA, ALTURA = 1920, 1080
LADRILHO_X, LADRILHO_Y = 120, 60
MUDOU = 18
PIXELS_QUE_MUDARAM = 12
CADA_S = 1.0


def quadros(video):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2", "-i", video, "-an", "-vf", f"fps=1/{CADA_S:g}:round=down,scale={LARGURA}:{ALTURA}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    processo = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tamanho = LARGURA * ALTURA * 3
    while len(lido := processo.stdout.read(tamanho)) == tamanho:
        yield np.frombuffer(lido, np.uint8).reshape(ALTURA, LARGURA, 3)
    if processo.wait():
        raise SystemExit(f"o ffmpeg não leu {video} inteiro")


def regioes_que_mudaram(antes, agora):
    if antes is None:
        return [(0, 0, LARGURA, ALTURA)]
    mudou = (cv2.absdiff(antes, agora).max(axis=2) > MUDOU).astype(np.uint16)
    linhas, colunas = ALTURA // LADRILHO_Y, LARGURA // LADRILHO_X
    conta = mudou.reshape(linhas, LADRILHO_Y, colunas, LADRILHO_X).sum(axis=(1, 3))
    quantas, _, caixas, _ = cv2.connectedComponentsWithStats((conta > PIXELS_QUE_MUDARAM).astype(np.uint8), connectivity=8)
    return [(max(0, (x - 1) * LADRILHO_X), max(0, (y - 1) * LADRILHO_Y), min(LARGURA, (x + w + 1) * LADRILHO_X), min(ALTURA, (y + h + 1) * LADRILHO_Y))
            for x, y, w, h, _ in caixas[1:quantas]]


def dentro(caixa, regiao):
    x, y = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    return regiao[0] <= x < regiao[2] and regiao[1] <= y < regiao[3]


class Leitor:
    def __init__(self, motor):
        self.motor, self.vistos = motor, {}
        self.reconhecidas = 0

    def _chave(self, recorte):
        pequeno = cv2.resize(cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY), (max(8, recorte.shape[1] // 3), 12), interpolation=cv2.INTER_AREA)
        return pequeno.shape[1], (pequeno // 24).tobytes()

    def __call__(self, imagem):
        achadas, _ = self.motor.text_det(imagem)
        if achadas is None or not len(achadas):
            return []
        recortes = self.motor.get_crop_img_list(imagem, achadas)
        chaves = [self._chave(r) for r in recortes]
        novos = {c: r for c, r in zip(chaves, recortes) if c not in self.vistos}
        if novos:
            lidos, _ = self.motor.text_rec(list(novos.values()))
            self.vistos.update({c: texto for c, (texto, _) in zip(novos, lidos)})
            self.reconhecidas += len(novos)
        return [(self.vistos[c], [int(b[:, 0].min()), int(b[:, 1].min()), int(b[:, 0].max()), int(b[:, 1].max())]) for c, b in zip(chaves, achadas)]


def ler(imagens, leitor):
    abertas, fechadas, antes, t = [], [], None, 0.0
    for i, imagem in enumerate(imagens):
        t = i * CADA_S
        for regiao in regioes_que_mudaram(antes, imagem):
            x, y, x2, y2 = regiao
            novas = [(texto, [c[0] + x, c[1] + y, c[2] + x, c[3] + y]) for texto, c in leitor(imagem[y:y2, x:x2]) if texto.strip()]
            iguais = [a for a in abertas if any(a["texto"] == texto and dentro(c, a["caixa"]) for texto, c in novas)]
            saem = [a for a in abertas if dentro(a["caixa"], regiao) and a not in iguais]
            fechadas += [{**a, "ate": t} for a in saem]
            abertas = [a for a in abertas if a not in saem]
            abertas += [{"texto": texto, "caixa": c, "de": max(0.0, t - CADA_S)} for texto, c in novas if not any(a["texto"] == texto and dentro(c, a["caixa"]) for a in iguais)]
        antes = imagem
    return sorted(fechadas + [{**a, "ate": t + CADA_S} for a in abertas], key=lambda a: (a["de"], a["caixa"][1]))


def main(video, saida):
    from rapidocr_onnxruntime import RapidOCR

    cv2.setNumThreads(1)
    leitor = Leitor(RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1))
    linhas = ler(quadros(video), leitor)
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(linhas, arquivo, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
