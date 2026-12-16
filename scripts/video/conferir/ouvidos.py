from pathlib import Path

from scripts.video.conferir.base import FF, LIMITES, mmss, rodar

PESO = {"vermelha": 2, "amarela": 1, "verde": 0, None: 0}


def escolher_trechos(ouvido, duracao):
    lim = LIMITES["prosodia"]
    por_cor = sorted(ouvido["frases"], key=lambda f: (-PESO.get(f.get("cor"), 0), -(f.get("pontos") or 0), f["inicio"]))
    pegos = []
    for f in por_cor:
        if len(pegos) >= lim["trechos"] // 2 or not PESO.get(f.get("cor"), 0):
            break
        pegos.append(f)
    restantes = [f for f in sorted(ouvido["frases"], key=lambda f: f["inicio"]) if f not in pegos]
    faltam = lim["trechos"] - len(pegos)
    passo = max(1, len(restantes) // max(faltam, 1))
    pegos += restantes[passo // 2::passo][:faltam]
    if len(pegos) < lim["trechos"]:
        pegos += espalhados(ouvido, duracao, lim["trechos"] - len(pegos), pegos)
    return sorted(pegos, key=lambda f: f["inicio"])[:lim["trechos"]]


def espalhados(ouvido, duracao, n, ja):
    pal = ouvido["palavras"]
    if not pal:
        return []
    ocupados = [(f["inicio"], f["fim"]) for f in ja]
    saida = []
    for i in range(n):
        alvo = duracao * (i + 0.5) / n
        p = min(pal, key=lambda x: abs(x["inicio"] - alvo))
        if not any(a <= p["inicio"] <= b for a, b in ocupados):
            saida.append({"frase": "", "inicio": p["inicio"], "fim": p["inicio"] + LIMITES["prosodia"]["trecho_s"], "cor": None, "pontos": None})
    return saida


def linha_do_trecho(f):
    cor = f.get("cor") or "sem mapa"
    return f"{mmss(f['inicio'])} a {mmss(min(f['inicio'] + LIMITES['prosodia']['trecho_s'], f['fim'] if f['fim'] > f['inicio'] else f['inicio'] + 5))}: {cor}" + (f" — “{f['frase']}”" if f.get("frase") else "")


def cortar(video, trechos, pasta):
    Path(pasta).mkdir(parents=True, exist_ok=True)
    feitos = []
    for n, f in enumerate(trechos, 1):
        destino = Path(pasta) / f"trecho-{n:02d}-{int(f['inicio'] // 60):02d}m{int(f['inicio'] % 60):02d}s.wav"
        r = rodar(FF + ["-ss", f"{max(f['inicio'] - 0.2, 0):.2f}", "-t", str(LIMITES["prosodia"]["trecho_s"]), "-i", str(video), "-vn", "-map", "0:a:0", "-ac", "1", str(destino), "-y"], capture_output=True)
        if r.returncode == 0:
            feitos.append(str(destino))
    return feitos


def conferir_prosodia(c, ouvido, medidas, mapa):
    aviso = []
    for f in ouvido["frases"]:
        if f.get("cor") in ("amarela", "vermelha"):
            ruins = [campo for campo, nota in f["pontos_por_medida"].items() if nota]
            aviso.append(f"{f['cor']} em {mmss(f['inicio'])}: “{f['frase']}” ({', '.join(ruins) or 'sem medida'})")
    if not mapa:
        c.rel.sem_medida("prosodia", "relatório de prosódia", "sem o mapa congelado (--prosodia) e sem roteiro, não há o que comparar")
    else:
        resumo = {k: medidas.get(k) for k in ("enfase_pct", "pausas_no_lugar_pct", "contorno_pct", "tom_faixa_st", "ppm")}
        c.rel.aviso("prosodia", "prosódia contra o mapa (aviso, não trava, até a calibração do dono)", aviso, f"nenhuma frase amarela ou vermelha; medidas {resumo}")
    trechos = escolher_trechos(ouvido, c.duracao())
    achado = ("ok" if len(trechos) >= LIMITES["prosodia"]["trechos"] else "aviso" if trechos else "sem medida", f"{len(trechos)} trechos de {LIMITES['prosodia']['trecho_s']:.0f} s", [linha_do_trecho(f) for f in trechos])
    c.rel.anotar("prosodia", "10 trechos para o ouvido do dono", achado)
    return trechos
