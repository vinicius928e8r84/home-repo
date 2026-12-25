import json
import os
import subprocess
import sys

import cv2
import numpy as np

LARGURA, ALTURA = 1920, 1080
LADRILHO_X, LADRILHO_Y = 120, 60
MUDOU = 18
TINTA = 30
PIXELS_QUE_MUDARAM = 12
CADA_S = 1.0
FALTA_S = 1.5


def duracao(video):
    lida = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip()
    try:
        return float(lida)
    except ValueError:
        raise SystemExit("a gravação não diz quanto dura; ela pode estar incompleta") from None


def quadros(video):
    total, lidos, pai = duracao(video), 0, os.getppid()
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", "-threads", "2", "-i", video, "-an", "-vf", f"fps=1/{CADA_S:g}:round=down,scale={LARGURA}:{ALTURA}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    tamanho = LARGURA * ALTURA * 3
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as processo:
        while len(lido := processo.stdout.read(tamanho)) == tamanho:
            if os.getppid() != pai:
                raise SystemExit("quem pediu a leitura parou")
            lidos += 1
            yield np.frombuffer(lido, np.uint8).reshape(ALTURA, LARGURA, 3)
    if processo.returncode or not lidos or lidos * CADA_S + FALTA_S < total:
        raise SystemExit(f"só li {lidos * CADA_S:.0f} de {total:.0f} s; a gravação pode estar cortada ou estragada")


def regioes_que_mudaram(mudou):
    if mudou is None:
        return [(0, 0, LARGURA, ALTURA)]
    linhas, colunas = ALTURA // LADRILHO_Y, LARGURA // LADRILHO_X
    conta = mudou.reshape(linhas, LADRILHO_Y, colunas, LADRILHO_X).sum(axis=(1, 3))
    quantas, _, caixas, _ = cv2.connectedComponentsWithStats((conta > PIXELS_QUE_MUDARAM).astype(np.uint8), connectivity=8)
    return [(max(0, (x - 1) * LADRILHO_X), max(0, (y - 1) * LADRILHO_Y), min(LARGURA, (x + w + 1) * LADRILHO_X), min(ALTURA, (y + h + 1) * LADRILHO_Y))
            for x, y, w, h, _ in caixas[1:quantas].tolist()]


def aparar(cinza):
    fundo = np.median(cinza)
    tinta = np.abs(cinza.astype(np.int16) - fundo) > TINTA
    ys, xs = np.flatnonzero(tinta.any(axis=1)), np.flatnonzero(tinta.any(axis=0))
    return cinza[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1] if len(ys) and len(xs) else None


def caixa_de(pontos):
    return [int(pontos[:, 0].min()), int(pontos[:, 1].min()), int(pontos[:, 0].max()) + 1, int(pontos[:, 1].max()) + 1]


class Leitor:
    def __init__(self, motor):
        self.motor, self.vistos, self.reconhecidas = motor, {}, 0

    def _chave(self, recorte):
        tinta = aparar(cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY))
        if tinta is None:
            return None
        pequeno = cv2.resize(tinta, (max(8, round(tinta.shape[1] / 24) * 8), 12), interpolation=cv2.INTER_AREA)
        return pequeno.shape[1], ((pequeno.astype(np.int16) + 24) // 48).astype(np.uint8).tobytes()

    def __call__(self, imagem, ja_lida):
        achadas, _ = self.motor.text_det(imagem)
        pontos = [p for p in (() if achadas is None else achadas) if not ja_lida(caixa_de(p))]
        recortes = dict(enumerate(self.motor.get_crop_img_list(imagem, pontos))) if pontos else {}
        chaves = {i: self._chave(r) for i, r in recortes.items()}
        faltam = {c: recortes[i] for i, c in chaves.items() if c and c not in self.vistos}
        if faltam:
            lidos, _ = self.motor.text_rec(list(faltam.values()))
            self.vistos.update({c: texto for c, (texto, _) in zip(faltam, lidos)})
            self.reconhecidas += len(faltam)
        return [(self.vistos[chaves[i]], caixa_de(p)) for i, p in enumerate(pontos) if chaves[i]]


def mexeu(mudou, caixa):
    x, y, x2, y2 = caixa
    return int(mudou[y:y2, x:x2].sum()) > PIXELS_QUE_MUDARAM


def dentro(caixa, outra, x=0, y=0):
    meio_x, meio_y = (caixa[0] + caixa[2]) / 2 + x, (caixa[1] + caixa[3]) / 2 + y
    return outra[0] <= meio_x < outra[2] and outra[1] <= meio_y < outra[3]


def mascara(antes, agora):
    return None if antes is None else cv2.absdiff(antes, agora).max(axis=2) > MUDOU


def ler(imagens, leitor):
    abertas, fechadas, antes, t = [], [], None, 0.0
    for i, imagem in enumerate(imagens):
        t, mudou = i * CADA_S, mascara(antes, imagem)
        saem = [a for a in abertas if mexeu(mudou, a["caixa"])]
        fechadas += [{**a, "ate": t} for a in saem]
        abertas = [a for a in abertas if a not in saem]
        for x, y, x2, y2 in regioes_que_mudaram(mudou):
            paradas = [a["caixa"] for a in abertas]
            achadas = leitor(imagem[y:y2, x:x2], lambda c, x=x, y=y, paradas=paradas: any(dentro(c, p, x, y) for p in paradas))
            abertas += [{"texto": texto, "caixa": [c[0] + x, c[1] + y, c[2] + x, c[3] + y], "de": max(0.0, t - CADA_S)} for texto, c in achadas if texto.strip()]
        antes = imagem
    return sorted(fechadas + [{**a, "ate": t + CADA_S} for a in abertas], key=lambda a: (a["de"], a["caixa"][1]))


def main(video, saida):
    from rapidocr_onnxruntime import RapidOCR

    cv2.setNumThreads(1)
    leitor = Leitor(RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, det_limit_type="max", det_limit_side_len=LARGURA))
    linhas = ler(quadros(video), leitor)
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(linhas, arquivo, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
