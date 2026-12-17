import numpy as np

from scripts.video.conferir.base import LIMITES, TAXA, decodificar_som, mmss
from scripts.video.conferir.cortes import trechos_no_video

PASSO = 0.01
N = int(PASSO * TAXA)
NOME_BURACO = "sem buraco de silêncio digital no corte"
NOME_PAUSA = "buraco de silêncio digital na pausa (aviso)"
NOME_SECO = "corte seco: fala forte dos dois lados (experimental)"


def niveis(x):
    k = len(x) // N
    return 10 * np.log10(np.mean(np.square(x[:k * N].astype(np.float64)).reshape(k, N), axis=1) + 1e-12)


def cortes(trs):
    achados = [(b["t0"], b["num"], "emenda") for a, b in zip(trs, trs[1:]) if not a["continua"]]
    achados += [(t, tr["num"], "interno") for tr in trs for t, _ in tr["internos"]]
    return sorted(achados)


def medir(x, lv, t):
    lim = LIMITES["corte_seco"]
    i = int(round(t * TAXA))
    passos = int(round(lim["janela_s"] / PASSO))
    if i < passos * N or i + passos * N > len(x):
        return None
    antes = niveis(x[i - passos * N:i])
    depois = niveis(x[i:i + passos * N])
    centro = int(round(t / PASSO))
    lado = int(round(lim["referencia_s"] / PASSO))
    forte = float(np.percentile(lv[max(0, centro - lado):centro + lado], lim["percentil"]))
    return {
        "forte": forte,
        "fim_alto": float(antes[-1] - forte), "ini_alto": float(depois[0] - forte),
        "queda": float(antes.max() - antes[-1]), "subida": float(depois.max() - depois[0]),
        "fim": float(antes[-1]), "ini": float(depois[0]),
    }


def seco(m):
    lim = LIMITES["corte_seco"]
    if m is None or m["forte"] < lim["fala_db"] or min(m["fim"], m["ini"]) < lim["fala_db"]:
        return False
    return min(m["fim_alto"], m["ini_alto"]) >= -lim["nivel_db"] and max(m["queda"], m["subida"]) < lim["queda_db"]


def corridas(lv, limite):
    d = np.diff(np.concatenate([[0], (lv <= limite).astype(np.int8), [0]]))
    return [(float(a) * PASSO, float(b) * PASSO) for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0])]


def distancia(buraco, tempos):
    a, b = buraco
    return min((max(a - t, t - b, 0.0) for t in tempos), default=float("inf"))


def buracos(lv, pontos):
    lim = LIMITES["corte_seco"]
    tempos = [p[0] for p in pontos]
    graves, leves = [], []
    for a, b in corridas(lv, lim["buraco_db"]):
        if b - a < lim["buraco_minimo_s"] - 1e-9:
            continue
        perto = distancia((a, b), tempos)
        onde = f"a {perto:.2f} s de um corte" if perto < float("inf") else "sem corte na lista"
        linha = f"{mmss(a)}: {b - a:.2f} s de silêncio digital (nível ≤ {lim['buraco_db']:.0f} dB), {onde}"
        grave = b - a >= lim["buraco_grave_s"] - 1e-9 and perto <= lim["buraco_perto_s"]
        (graves if grave else leves).append(linha)
    return graves, leves


def tons_mudos(lv, trs):
    lim = LIMITES["corte_seco"]
    achados = []
    for tr in trs:
        folga = tr.get("enxerto")
        if not folga or folga < lim["tom_minimo_s"]:
            continue
        trecho = lv[int(round((tr["t1"] - folga) / PASSO)):int(round(tr["t1"] / PASSO))]
        if len(trecho) and trecho.max() <= lim["buraco_db"]:
            achados.append(f"trecho {tr['num']} ({mmss(tr['t1'])}): o tom de sala do fim ({folga:.2f} s) é mudo, silêncio digital em vez de ruído de sala")
    return achados


def julgar(x, trs):
    lv = niveis(x)
    pontos = cortes(trs)
    graves, leves = buracos(lv, pontos)
    mudos = tons_mudos(lv, trs)
    secos = []
    for t, num, tipo in pontos:
        m = medir(x, lv, t)
        if seco(m):
            secos.append(f"{mmss(t)} (trecho {num}, {tipo}): termina a {m['fim_alto']:.1f} dB do forte (queda {m['queda']:.1f} dB) e recomeça a {m['ini_alto']:.1f} dB (subida {m['subida']:.1f} dB), sem cauda nem ataque")
    return {"graves": graves + mudos, "leves": leves, "secos": secos, "cortes": len(pontos)}


def carregar(c):
    caminho = c.parte.trab / "voz-pronta.wav"
    if not caminho.is_file():
        return None, caminho
    return decodificar_som(caminho, 1)[:, 0], caminho


def conferir_corte_seco(c):
    x, caminho = carregar(c)
    if x is None:
        c.rel.sem_medida("som", NOME_BURACO, f"não achei {caminho}: o som final da voz (feito pelo montar) é onde o buraco e o corte seco aparecem")
        return
    r = julgar(x, trechos_no_video(c.parte))
    c.rel.trava("som", NOME_BURACO, r["graves"], f"{r['cortes']} cortes medidos em {len(x) / TAXA:.0f} s de voz, nenhum com buraco de silêncio digital nem tom de sala mudo")
    c.rel.aviso("som", NOME_PAUSA, r["leves"], "nenhum buraco de silêncio digital na pausa")
    c.rel.aviso("som", NOME_SECO, r["secos"], f"nenhum dos {r['cortes']} cortes tem fala forte dos dois lados sem cauda nem ataque")
