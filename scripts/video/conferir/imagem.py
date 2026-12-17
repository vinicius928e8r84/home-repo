import subprocess

import numpy as np

from scripts.video.conferir.base import FF, LIMITES, ErroDeConferencia

LARGURA, ALTURA = 480, 270
COLUNAS, LINHAS = LIMITES["parada"]["grade"]


def provas_da_parte(P):
    if P is None:
        return LIMITES["imagem"]["provas_padrao"]
    return {n: x["prova"] for n, x in P.telas.items() if x.get("prova")}


def classificar(q, provas):
    notas = {}
    for n, pv in provas.items():
        x0, y0, x1, y1 = [v // 4 for v in pv.get("caixa", LIMITES["imagem"]["caixa_padrao"])]
        alvo = np.array(pv["rgb"])
        notas[n] = (float((np.abs(q[y0:y1, x0:x1].astype(int) - alvo).max(axis=2) <= pv.get("tol", 2)).mean()),
                    float((np.abs(q.astype(int) - alvo).max(axis=2) <= pv.get("tol", 2)).mean()))
    achado = max(notas, key=lambda n: notas[n][0], default=None)
    if achado is not None and notas[achado][0] >= provas[achado].get("min", 0.3):
        return achado
    cheio = max(notas, key=lambda n: notas[n][1], default=None)
    if cheio is not None and notas[cheio][1] >= LIMITES["imagem"]["fracao_minima"]:
        return cheio
    return "camera"


def fracoes_da_grade(g, anterior):
    mudou = np.abs(g - anterior) > LIMITES["parada"]["celula_nivel"]
    return mudou.reshape(LINHAS, ALTURA // LINHAS, COLUNAS, LARGURA // COLUNAS).mean(axis=(1, 3))


def amostrar(video, provas, taxa):
    cmd = FF + ["-i", str(video), "-an", "-vf", f"fps={taxa},scale={LARGURA}:{ALTURA}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tamanho = LARGURA * ALTURA * 3
    classes, mudou, celulas, escuro, canto, anterior = [], [], [], [], [], None
    y0, x0 = int(ALTURA * LIMITES["imagem"]["canto_y"]), int(LARGURA * LIMITES["imagem"]["canto_x"])
    while True:
        b = p.stdout.read(tamanho)
        if len(b) < tamanho:
            break
        q = np.frombuffer(b, np.uint8).reshape(ALTURA, LARGURA, 3)
        g = q.mean(axis=2).astype(np.int16)
        classes.append(classificar(q, provas))
        mudou.append(0.0 if anterior is None else float((np.abs(g - anterior) > 20).mean()))
        celulas.append(np.zeros((LINHAS, COLUNAS)) if anterior is None else fracoes_da_grade(g, anterior))
        escuro.append(float(g.mean()))
        canto.append(float(g[y0:, x0:].std()))
        anterior = g
    p.stdout.close()
    p.wait()
    if not classes:
        raise ErroDeConferencia(f"não consegui ler as imagens de {video}")
    return {"taxa": taxa, "classes": classes, "mudou": np.array(mudou), "celulas": np.array(celulas, dtype=np.float32), "brilho": np.array(escuro), "canto": np.array(canto)}


def corridas(mascara, taxa):
    achadas, ini = [], None
    for i, v in enumerate(list(mascara) + [False]):
        if v and ini is None:
            ini = i
        if not v and ini is not None:
            achadas.append((ini / taxa, i / taxa))
            ini = None
    return achadas


def quadros_ruins(imagem):
    lim = LIMITES["imagem"]
    t = imagem["taxa"]
    com_rosto = [c == "camera" or (c in lim["classes_com_rosto"] and imagem["canto"][i] >= lim["rosto_no_canto_dp"]) for i, c in enumerate(imagem["classes"])]
    quieto = [com_rosto[i] and imagem["mudou"][i] < lim["fracao_congelado"] for i in range(len(com_rosto))]
    congelado = [(a, b) for a, b in corridas(quieto, t) if b - a >= lim["parado_s"]]
    preto = [(a, b) for a, b in corridas(imagem["brilho"] < lim["brilho_preto"], t) if b - a >= lim["preto_s"]]
    return preto, congelado

