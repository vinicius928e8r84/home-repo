import subprocess

import numpy as np

from scripts.video.conferir.base import FF, LIMITES, ErroDeConferencia

LARGURA, ALTURA = 480, 270
COLUNAS, LINHAS = LIMITES["parada"]["grade"]


def provas_da_parte(P):
    if P is None:
        return LIMITES["imagem"]["provas_padrao"]
    return {n: x["prova"] for n, x in P.telas.items() if x.get("prova")}


def acerto(q, pv):
    tol = pv.get("tol", 2)
    alvo = np.array(pv["rgb"])
    baixo = np.clip(alvo - tol, 0, 255).astype(np.uint8)
    alto = np.clip(alvo + tol, 0, 255).astype(np.uint8)
    return ((q >= baixo) & (q <= alto)).all(axis=2)


def nota_da_caixa(q, pv):
    x0, y0, x1, y1 = [v // 4 for v in pv.get("caixa", LIMITES["imagem"]["caixa_padrao"])]
    return float(acerto(q[y0:y1, x0:x1], pv).mean())


def classificar(q, provas):
    caixas = {n: nota_da_caixa(q, pv) for n, pv in provas.items()}
    achado = max(caixas, key=lambda n: caixas[n], default=None)
    if achado is not None and caixas[achado] >= provas[achado].get("min", 0.3):
        return achado
    cheias = {n: float(acerto(q, pv).mean()) for n, pv in provas.items()}
    cheio = max(cheias, key=lambda n: cheias[n], default=None)
    if cheio is not None and cheias[cheio] >= LIMITES["imagem"]["fracao_minima"]:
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
        g = q.sum(axis=2, dtype=np.int16) // 3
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

