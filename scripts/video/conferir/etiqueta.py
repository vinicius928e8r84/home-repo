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


def caixa_da_assinatura(a):
    larg = LIMITES["imagem"]["assinatura_largura"]
    return [a.x - 3, a.y + a.distancia - 4, larg, a.traco + 8]


def cor_do_traco(a):
    c = a.cor_traco[-6:]
    return [int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16)]


def fracao_roxa(video, t, caixa=None, rgb=None):
    lim = LIMITES["imagem"]
    x, y, larg, alt = caixa or lim["etiqueta_caixa"]
    cmd = FF + ["-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"crop={larg}:{alt}:{x}:{y}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    r = rodar(cmd, capture_output=True)
    if len(r.stdout) < larg * alt * 3:
        raise ErroDeConferencia(f"não consegui ler o quadro de {mmss(t)} para a etiqueta")
    q = np.frombuffer(r.stdout[:larg * alt * 3], np.uint8).reshape(alt, larg, 3).astype(int)
    return float((np.abs(q - np.array(rgb or lim["etiqueta_rgb"])).max(axis=2) <= lim["etiqueta_tolerancia"]).mean())


ROTA_MINIMO = 0.003


def _como_medir(et):
    modo = getattr(et, "modo", "caixa")
    if modo == "rota":
        return ("8 rota do capítulo no rodapé, em toda cena", [70, 880, 500, 70], [77, 171, 247],
                ROTA_MINIMO, "a rota azul do capítulo na caixa [70, 880, 500, 70]")
    if modo != "assinatura":
        return "8 etiqueta de cena no canto, em toda cena", None, None, LIMITES["imagem"]["etiqueta_minima"], "a caixa roxa da etiqueta no canto"
    a = et.assinatura
    return ("8 assinatura do capítulo no rodapé, na mesma caixa em toda cena", caixa_da_assinatura(a), cor_do_traco(a),
            LIMITES["imagem"]["assinatura_minima"], f"o traço azul da assinatura na caixa {caixa_da_assinatura(a)}")


def conferir_etiqueta(c):
    nome, caixa, rgb, minimo, o_que = _como_medir(c.parte.pd.etiqueta) if c.parte is not None else _como_medir(None)
    if c.parte is None:
        c.rel.sem_medida("estilo", nome, "sem a lista de cortes (--parte) não sei onde cada cena começa")
        return
    et = c.parte.pd.etiqueta
    meio = 2.0 if getattr(et, "modo", "caixa") == "rota" else (et.entra_depois + et.sai_depois) / 2
    faltam = []
    esperadas = cenas_com_etiqueta(c.parte)
    for cena, t, texto in esperadas:
        f = fracao_roxa(c.video, t + meio, caixa, rgb)
        if f < minimo:
            lim_txt = f"{minimo:.1%}" if minimo < 0.01 else f"{minimo:.0%}"
            faltam.append(f"cena {cena}, “{texto}”: sem {o_que} em {mmss(t + meio)} ({f:.1%} da caixa, mínimo {lim_txt})")
    c.rel.trava("estilo", nome, faltam, f"{len(esperadas)} cenas com {o_que}, vista no quadro de cada uma")
