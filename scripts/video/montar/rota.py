import math

from scripts.video.montar.rodape import ass_t

AZUL = "&H00F7AB4D&"
TRILHA = "&H006E542C&"
FUTURO = "&H00705C46&"
FUNDO = "&H004E3A1E&"
VIAJANTE = "&H00FFE4BE&"
BRANCO = "&H00FFFFFF&"
ATRASO = 0.15
DURA = 4.50
FADE_SAI = 350


def _yy(i):
    return 915 + (-7 if i % 2 else 7)


def _caminho(xs, espessura, ate=None):
    fim = len(xs) - 1 if ate is None else ate
    pts = []
    for i in range(fim):
        for s in range(12):
            x = xs[i] + (xs[i + 1] - xs[i]) * s / 12
            y = _yy(i) + (_yy(i + 1) - _yy(i)) * (0.5 - 0.5 * math.cos(math.pi * s / 12))
            pts.append((x, y))
    pts.append((xs[fim], _yy(fim)))
    meio = espessura / 2
    cima = [(round(x, 1), round(y - meio, 1)) for x, y in pts]
    baixo = [(round(x, 1), round(y + meio, 1)) for x, y in reversed(pts)]
    return "m " + " l ".join(f"{x} {y}" for x, y in cima + baixo)


def _circulo(r, semente=0, n=20, amp=0.0):
    centro = r + amp
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        dr = amp * math.sin(a * 3 + semente) if amp else 0.0
        pts.append((round(centro + (r + dr) * math.cos(a), 1), round(centro + (r + dr) * math.sin(a), 1)))
    return "m " + " l ".join(f"{x} {y}" for x, y in pts)


def eventos(P, t0, texto, lugar):
    idx, total = lugar
    et = P.pd.etiqueta
    num = str(int(texto[0]))
    titulo = texto[1]
    passo = 62 if total <= 8 else max(28, 434 // max(1, total - 1))
    xs = [84 + i * passo for i in range(total)]
    ini = t0 + ATRASO
    fim = ini + DURA
    d = f"{ass_t(ini)},{ass_t(fim)}"
    x0, xf = xs[0], xs[-1]
    ev = [
        f"Dialogue: 1,{d},Rodape,,0,0,0,,{{\\an7\\pos(0,0)\\clip({x0 - 10},880,{x0 - 10},950)\\t(0,600,\\clip({x0 - 10},880,{xf + 10},950))"
        f"\\fad(0,{FADE_SAI})\\bord0\\shad0\\1c{TRILHA}\\p1}}{_caminho(xs, 3)}"
    ]
    if idx > 0:
        xa, xb = xs[idx - 1], xs[idx]
        ev.append(
            f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an7\\pos(0,0)\\clip({x0 - 10},880,{xa},950)"
            f"\\t(350,950,\\clip({x0 - 10},880,{xb + 4},950))\\fad(0,{FADE_SAI})"
            f"\\bord0\\shad0\\1c{AZUL}\\p1}}{_caminho(xs, 4, idx)}"
        )
    for i, xi in enumerate(xs):
        if i == idx:
            continue
        r, cor = (8, AZUL) if i < idx else (6, FUTURO)
        ev.append(
            f"Dialogue: 2,{ass_t(ini + i * 0.05)},{ass_t(fim)},Rodape,,0,0,0,,"
            f"{{\\an5\\pos({xi},{_yy(i)})\\fscx0\\fscy0\\t(0,250,\\fscx100\\fscy100)"
            f"\\fad(0,{FADE_SAI})\\bord0\\shad0\\1c{cor}\\p1}}{_circulo(r)}"
        )
    if idx > 0:
        ev.append(
            f"Dialogue: 3,{ass_t(ini + 0.35)},{ass_t(ini + 0.95)},Rodape,,0,0,0,,"
            f"{{\\an5\\move({xs[idx - 1]},{_yy(idx - 1)},{xs[idx]},{_yy(idx)})\\bord0\\shad0\\1c{VIAJANTE}\\p1}}{_circulo(9)}"
        )
    cx, cy = xs[idx], _yy(idx)
    dg = f"{ass_t(ini + 0.80)},{ass_t(fim)}"
    ev.append(
        f"Dialogue: 3,{dg},Rodape,,0,0,0,,{{\\an5\\pos({cx},{cy})\\fscx0\\fscy0"
        f"\\t(0,210,\\fscx112\\fscy112)\\t(210,350,\\fscx100\\fscy100)\\fad(0,{FADE_SAI})"
        f"\\bord3.5\\shad0\\1c{FUNDO}\\3c{AZUL}\\p1}}{_circulo(25, idx + 1, 24, 1.0)}"
    )
    ev.append(
        f"Dialogue: 4,{dg},Rodape,,0,0,0,,{{\\an5\\pos({cx},{cy})\\fn{et.fonte}\\fs52"
        f"\\1c{BRANCO}\\bord0\\shad0\\fad(80,{FADE_SAI})}}{num}"
    )
    ev.append(
        f"Dialogue: 4,{ass_t(ini + 0.85)},{ass_t(fim)},Rodape,,0,0,0,,{{\\an1\\move(74,861,74,851,0,300)"
        f"\\fn{et.fonte}\\fs86\\1c{BRANCO}\\bord2.5\\3c&H000C0C0C&\\shad0\\fad(300,{FADE_SAI})}}{titulo}"
    )
    return ev
