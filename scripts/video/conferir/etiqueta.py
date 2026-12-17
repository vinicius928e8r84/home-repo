import numpy as np

from scripts.video.conferir.base import FF, LIMITES, ErroDeConferencia, mmss, rodar
from scripts.video.montar.plano import plano
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.velocidade import saida


def cenas_com_etiqueta(P):
    segs, _ = plano(P)
    base = int(P.cfg.get("etiqueta_base", 0))
    lista = []
    for n, (cena, t) in enumerate(sorted(inicio_das_cenas(segs).items())):
        if (n == 0 and P.cfg.get("primeira_sem_etiqueta", False)) or P.cenas[cena].get("sem_etiqueta"):
            continue
        lista.append((cena, saida(P, t), f"{base + cena:02d}  ·  {P.cenas[cena]['nome'].upper()}"))
    return lista


def fracao_roxa(video, t):
    lim = LIMITES["imagem"]
    x, y, larg, alt = lim["etiqueta_caixa"]
    cmd = FF + ["-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"crop={larg}:{alt}:{x}:{y}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    r = rodar(cmd, capture_output=True)
    if len(r.stdout) < larg * alt * 3:
        raise ErroDeConferencia(f"não consegui ler o quadro de {mmss(t)} para a etiqueta")
    q = np.frombuffer(r.stdout[:larg * alt * 3], np.uint8).reshape(alt, larg, 3).astype(int)
    return float((np.abs(q - np.array(lim["etiqueta_rgb"])).max(axis=2) <= lim["etiqueta_tolerancia"]).mean())


def conferir_etiqueta(c):
    nome = "8 etiqueta de cena no canto, em toda cena"
    if c.parte is None:
        c.rel.sem_medida("estilo", nome, "sem a lista de cortes (--parte) não sei onde cada cena começa")
        return
    et = c.parte.pd.etiqueta
    meio = (et.entra_depois + et.sai_depois) / 2
    faltam, minimo = [], LIMITES["imagem"]["etiqueta_minima"]
    esperadas = cenas_com_etiqueta(c.parte)
    for cena, t, texto in esperadas:
        f = fracao_roxa(c.video, t + meio)
        if f < minimo:
            faltam.append(f"cena {cena}, “{texto}”: sem a caixa roxa da etiqueta no canto em {mmss(t + meio)} ({f:.1%} do canto, mínimo {minimo:.0%})")
    c.rel.trava("estilo", nome, faltam, f"{len(esperadas)} cenas com etiqueta roxa no canto, vista no quadro de cada uma")
