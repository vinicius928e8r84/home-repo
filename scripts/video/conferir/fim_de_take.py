import functools
import math
import statistics

from scripts.video.conferir import cinza, janelas
from scripts.video.conferir.base import LIMITES, SEM, mmss
from scripts.video.conferir.cortes import trechos_no_video

NOME = "fim de take: o dono não vira o rosto nem relaxa antes da emenda (aviso, não trava)"
GRUPO = "dono"
TRAVA = "fim-de-take"
SEM_ROSTO = {"tipo": "nenhum", "caixa": None}


@functools.lru_cache(maxsize=1)
def cascatas():
    import cv2

    cv2.setNumThreads(2)
    pasta = cv2.data.haarcascades
    return cv2.CascadeClassifier(pasta + "haarcascade_frontalface_default.xml"), cv2.CascadeClassifier(pasta + "haarcascade_profileface.xml")


def maior(achados, tipo, deslocamento=(0, 0), largura=None):
    if not len(achados):
        return None
    x, y, w, h = max(achados, key=lambda r: r[2] * r[3])
    dx, dy = deslocamento
    x = x + dx if largura is None else largura - x - w + dx
    return {"tipo": tipo, "caixa": [int(x), int(y + dy), int(w), int(h)]}


def achar_rosto(y, regiao):
    import cv2

    lim = LIMITES["fim_de_take"]
    x0, y0, x1, y1 = regiao
    cinza = y[y0:y1, x0:x1]
    frontal, perfil = cascatas()
    minimo = (lim["rosto_minimo_px"],) * 2
    achado = maior(frontal.detectMultiScale(cinza, 1.1, 5, minSize=minimo), "frontal", (x0, y0))
    achado = achado or maior(perfil.detectMultiScale(cinza, 1.1, 4, minSize=minimo), "perfil", (x0, y0))
    espelhada = cv2.flip(cinza, 1)
    return achado or maior(perfil.detectMultiScale(espelhada, 1.1, 4, minSize=minimo), "perfil", (x0, y0), cinza.shape[1]) or SEM_ROSTO


def centro(caixa):
    return caixa[0] + caixa[2] / 2, caixa[1] + caixa[3] / 2


def medir(base, cauda):
    lim = LIMITES["fim_de_take"]
    com_rosto = [r["caixa"] for r in base if r["caixa"]]
    if len(com_rosto) < lim["base_minima"]:
        return None
    cx = statistics.median(centro(c)[0] for c in com_rosto)
    cy = statistics.median(centro(c)[1] for c in com_rosto)
    largura = statistics.median(c[2] for c in com_rosto)
    vistos = [r for r in cauda if r["caixa"]]
    desvio = statistics.median(math.hypot(centro(r["caixa"])[0] - cx, centro(r["caixa"])[1] - cy) / largura for r in vistos) if vistos else None
    return {"desvio": None if desvio is None else round(desvio, 2), "sem_rosto": len(cauda) - len(vistos), "perfil": sum(1 for r in vistos if r["tipo"] == "perfil"), "base": len(com_rosto)}


def suspeito(m):
    lim = LIMITES["fim_de_take"]
    return m["desvio"] is None or m["desvio"] >= lim["desvio_minimo"] or m["sem_rosto"] >= lim["sem_rosto_minimo"] or m["perfil"] >= lim["perfil_minimo"]


def quadros_do_meio(t0, t1):
    lim = LIMITES["fim_de_take"]
    taxa = lim["taxa"]
    de, ate = math.ceil((t0 + lim["meio_depois_s"]) * taxa), math.floor((t1 - lim["meio_antes_s"]) * taxa)
    todos = list(range(de, ate + 1))
    n = lim["base_amostras"]
    if len(todos) <= n:
        return todos
    return [todos[round(i * (len(todos) - 1) / (n - 1))] for i in range(n)]


def quadros_da_cauda(t1):
    lim = LIMITES["fim_de_take"]
    ultimo = round(t1 * lim["taxa"]) - 1
    return list(range(ultimo - lim["cauda_quadros"], ultimo))


def plano_de_quadros(trechos):
    return [{"num": t["num"], "t0": t["t0"], "t1": t["t1"], "tela": t["tela"], "meio": quadros_do_meio(t["t0"], t["t1"]), "cauda": quadros_da_cauda(t["t1"])} for t in trechos]


def regiao_da_tela(P, tela):
    lim = LIMITES["fim_de_take"]
    if P.telas[tela].get("conta_como", tela) == "camera":
        return [0, 0, *lim["quadro"]]
    return lim["regiao_do_canto"]


def detectar(fluxo, plano, regiao_de, achar=achar_rosto):
    donos = {}
    for i, p in enumerate(plano):
        for papel in ("meio", "cauda"):
            for k in p[papel]:
                donos.setdefault(k, []).append((i, papel))
    achados = [{"meio": {}, "cauda": {}} for _ in plano]
    restante = len(donos)
    for k, y in fluxo:
        if k not in donos:
            continue
        for i, papel in donos[k]:
            achados[i][papel][k] = achar(y, regiao_de(plano[i]["tela"]))
        restante -= 1
        if not restante:
            break
    return [{p: [a[p].get(k, SEM_ROSTO) for k in item[p]] for p in ("meio", "cauda")} for a, item in zip(achados, plano)]


def texto_do_trecho(p, m):
    motivos = []
    lim = LIMITES["fim_de_take"]
    if m["desvio"] is None:
        motivos.append("nenhum dos 4 quadros do fim tem rosto")
    elif m["desvio"] >= lim["desvio_minimo"]:
        motivos.append(f"o rosto está {m['desvio']:.2f} largura de rosto longe do lugar do meio")
    if m["desvio"] is not None and m["sem_rosto"] >= lim["sem_rosto_minimo"]:
        motivos.append(f"{m['sem_rosto']} dos 4 quadros do fim sem rosto")
    if m["perfil"] >= lim["perfil_minimo"]:
        motivos.append(f"{m['perfil']} dos 4 quadros do fim de perfil")
    return f"trecho {p['num']} (fim em {mmss(p['t1'])}): " + "; ".join(motivos) + "; o dono olhou de lado ou relaxou antes da emenda"


def julgar(plano, achados):
    problemas, sem = [], []
    for p, a in zip(plano, achados):
        m = medir(a["meio"], a["cauda"])
        if m is None:
            sem.append(p["num"])
        elif suspeito(m):
            problemas.append(texto_do_trecho(p, m))
    return problemas, sem


def detalhes_dos_sem_medida(plano, sem):
    lim = LIMITES["fim_de_take"]
    por_num = {p["num"]: p for p in plano}
    return [f"trecho {n} ({mmss(por_num[n]['t0'])} a {mmss(por_num[n]['t1'])}): menos de {lim['base_minima']} quadros com rosto no meio, não mediu" for n in sem]


def conferir_fim_de_take(c):
    lim = LIMITES["fim_de_take"]
    if c.parte is None:
        c.rel.sem_medida(GRUPO, NOME, "passe --parte e --raiz: sem a lista de cortes não sei onde cada trecho começa e termina")
        return
    largura, altura = cinza.tamanho_do_video(c.sonda())
    if (largura, altura) != tuple(lim["quadro"]):
        c.rel.sem_medida(GRUPO, NOME, f"o vídeo é {largura}x{altura}: as regiões do rosto valem para {lim['quadro'][0]}x{lim['quadro'][1]}")
        return
    todos = trechos_no_video(c.parte)
    plano = plano_de_quadros([t for t in todos if janelas.mede(c, t["t0"], t["t1"])])
    faixas = janelas.faixas(c, [(p["t0"], p["t1"]) for p in plano])
    achados = detectar(cinza.quadros_do(c, lim["taxa"], faixas=faixas), plano, lambda tela: regiao_da_tela(c.parte, tela)) if plano else []
    problemas, sem = julgar(plano, achados)
    medidos = (len(todos) if getattr(c, "janelas", None) is not None else len(plano)) - len(sem)
    c.rel.aviso(GRUPO, NOME, problemas, f"{medidos} fins de trecho medidos, nenhum com o rosto fora do lugar")
    if sem:
        c.rel.anotar(GRUPO, "fim de take: trechos que não deu para medir", (SEM, f"{len(sem)} trechos sem medida", detalhes_dos_sem_medida(plano, sem)))
