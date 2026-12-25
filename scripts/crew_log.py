import json
import os

crew = None

PRECOS_US_POR_MILHAO_EM_ORDEM_DE_BUSCA = (("opus", 4, 20), ("sonnet", 3, 15), ("astra", 8, 40), ("neon", 3, 15), ("helium", 1.5, 7.5))
PESO_CACHE_LIDO, PESO_CACHE_ESCRITO = 0.1, 1.25
ETAPAS = os.environ.get("VIDEO_LOG_ETAPAS") or os.path.expanduser("~/video-dados/log/etapas.jsonl")


def custo(linha):
    modelo = (linha.get("modelo") or "").lower()
    for nome, entra, sai in PRECOS_US_POR_MILHAO_EM_ORDEM_DE_BUSCA:
        if nome in modelo:
            total = (linha.get("entrada") or 0) * entra + (linha.get("saida") or 0) * sai
            total += (linha.get("cache_lido") or 0) * entra * PESO_CACHE_LIDO + (linha.get("cache_escrito") or 0) * entra * PESO_CACHE_ESCRITO
            return round(total / 1e6, 4)
    return None


def linha_json(bruta):
    try:
        linha = json.loads(bruta)
    except ValueError:
        return None
    return linha if isinstance(linha, dict) else None


def linhas(caminho, desde, campo):
    try:
        with open(caminho, encoding="utf-8") as f:
            brutas = f.read().splitlines()
    except OSError:
        return []
    achadas = [linha_json(bruta) for bruta in brutas]
    return [linha for linha in achadas if linha and (linha.get(campo) or "")[:10] >= (desde or "")]


def tabela(titulos, filas):
    filas = [titulos] + filas
    largura = [max(len(str(f[i])) for f in filas) for i in range(len(titulos))]
    return "\n".join("  ".join(str(v).ljust(largura[i]) if i == 0 else str(v).rjust(largura[i]) for i, v in enumerate(f)) for f in filas)


def por_modelo(desde):
    grupos = {}
    for linha in linhas(crew.module("crew_metricas").arquivo(), desde, "aberto"):
        g = grupos.setdefault(linha.get("modelo") or "sem modelo", [0, 0, 0, 0, 0.0, 0])
        valor = custo(linha)
        for i, v in enumerate((1, linha.get("minutos"), linha.get("turnos"), (linha.get("entrada") or 0) + (linha.get("saida") or 0))):
            g[i] += int(v or 0)
        g[4] += valor or 0
        g[5] += valor is None
    filas = [[m, g[0], g[1], g[2], g[3], "%.2f" % g[4] + (" (+%d sem preço)" % g[5] if g[5] else "")] for m, g in sorted(grupos.items())]
    if not filas:
        return "workers: nenhum fechado desde essa data"
    return "WORKERS por modelo\n" + tabela(["modelo", "workers", "minutos", "turnos", "tokens in+out", "custo US$"], filas)


def por_etapa(desde):
    grupos = {}
    for linha in linhas(ETAPAS, desde, "inicio"):
        g = grupos.setdefault(linha.get("etapa") or "?", [0, 0.0, 0.0, 0, None])
        g[0] += 1
        g[1] += linha.get("relogio_s") or 0
        g[2] += linha.get("cpu_s") or 0
        g[3] = max(g[3], linha.get("pico_filho_mb") or 0)
        if linha.get("refeitos") is not None:
            g[4] = (g[4] or 0) + linha["refeitos"]
    filas = [[e, g[0], round(g[1]), round(g[2]), g[3], "—" if g[4] is None else g[4]] for e, g in sorted(grupos.items())]
    if not filas:
        return "etapas do vídeo: nenhuma desde essa data"
    return "ETAPAS do vídeo\n" + tabela(["etapa", "rodadas", "relógio s", "CPU s", "pico de 1 processo MB", "blocos refeitos"], filas)


def comando(a):
    if a.ciclo or a.reconstruir:
        return crew.module("crew_ciclo").comando(a)
    return por_modelo(a.desde) + "\n\n" + por_etapa(a.desde)


def registrar(sub):
    s = sub.add_parser("log", help="resume, por modelo (tokens, minutos e custo estimado em US$) e por etapa do vídeo (relógio, CPU, pico de memória), o que ficou logado")
    s.add_argument("--desde", help="só desde este dia (AAAA-MM-DD)")
    crew.module("crew_ciclo").argumentos(s)
    s.set_defaults(fn=lambda a: crew.show(comando(a)))
