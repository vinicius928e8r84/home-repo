import re
import statistics
from datetime import UTC, datetime

VIZINHOS = 12
LIMITE_OUTLIER = 3.0
DIA_S = 86400
FAIXAS_MIN = ((0, 5), (5, 10), (10, 20), (20, 40), (40, 10000))

TRACOS = {
    "numero": lambda t: bool(re.search(r"\d", t)),
    "pergunta": lambda t: "?" in t,
    "dois_pontos_ou_barra": lambda t: bool(re.search(r"[:|—–-]\s", t)),
    "palavra_em_caixa_alta": lambda t: bool(re.search(r"\b[A-Z]{4,}\b", t)),
    "eu_ou_meu": lambda t: bool(re.search(r"\b(i|i'm|i've|my|me|we|our)\b", t, re.IGNORECASE)),
    "voce": lambda t: bool(re.search(r"\b(you|your|you're)\b", t, re.IGNORECASE)),
    "negativo": lambda t: bool(re.search(r"\b(stop|don'?t|never|worst|dead|wrong|kill\w*|broken|bad|hate|sucks?|stupid|problem|mistake\w*|fail\w*|lie|scam|trap)\b", t, re.IGNORECASE)),
    "novo_ou_melhor": lambda t: bool(re.search(r"\b(best|new|favorite|insane|crazy|better|fastest|ultimate|finally|just)\b", t, re.IGNORECASE)),
    "versus": lambda t: bool(re.search(r"\bvs\.?\b|\bversus\b", t, re.IGNORECASE)),
    "ferramenta_nomeada": lambda t: bool(re.search(r"claude|gpt|cursor|codex|gemini|openai|anthropic|copilot|deepseek|grok|llama|opus|sonnet|devin|mcp|n8n|typescript|python|cloud\s?code|t3", t, re.IGNORECASE)),
    "entre_parenteses": lambda t: bool(re.search(r"[\(\[]", t)),
    "como_fazer": lambda t: bool(re.match(r"\s*(how|why|what|the|build|make|create|stop)\b", t, re.IGNORECASE)),
    "curto_ate_6_palavras": lambda t: len(t.split()) <= 6,
}


def mediana(valores):
    valores = [v for v in valores if v is not None]
    return statistics.median(valores) if valores else None


def e_curto(video):
    return video.get("aba") == "shorts"


def e_longo(video):
    return video.get("aba", "videos") == "videos"


def datar(video):
    carimbo = video.get("data_aprox")
    return int(carimbo) if carimbo else None


def mediana_do_periodo(indice, longos):
    inicio = max(0, indice - VIZINHOS)
    vizinhos = longos[inicio:indice] + longos[indice + 1: indice + 1 + VIZINHOS]
    return mediana([v["views"] for v in vizinhos]) or mediana([v["views"] for v in longos])


def anotar(videos):
    longos = [v for v in videos if e_longo(v) and v.get("views") is not None and v.get("duracao_s")]
    saida = []
    for indice, video in enumerate(longos):
        base = mediana_do_periodo(indice, longos)
        item = dict(video)
        item["ordem"] = indice
        item["mediana_do_periodo"] = base
        item["relativo"] = round(video["views"] / base, 3) if base else None
        saida.append(item)
    return saida


def correlacao_de_postos(xs, ys):
    if len(xs) < 5:
        return None

    def postos(valores):
        ordem = sorted(range(len(valores)), key=lambda i: valores[i])
        resultado = [0.0] * len(valores)
        for posto, indice in enumerate(ordem):
            resultado[indice] = posto
        return resultado

    px, py = postos(xs), postos(ys)
    media_x, media_y = statistics.mean(px), statistics.mean(py)
    cima = sum((a - media_x) * (b - media_y) for a, b in zip(px, py))
    baixo = (sum((a - media_x) ** 2 for a in px) * sum((b - media_y) ** 2 for b in py)) ** 0.5
    return round(cima / baixo, 3) if baixo else None


def faixas_de_duracao(anotados):
    saida = []
    for minimo, maximo in FAIXAS_MIN:
        grupo = [v for v in anotados if minimo <= v["duracao_s"] / 60 < maximo and v["relativo"] is not None]
        saida.append({"faixa_min": [minimo, maximo], "n": len(grupo), "relativo_mediano": round(mediana([v["relativo"] for v in grupo]), 2) if grupo else None,
                      "views_medianas": mediana([v["views"] for v in grupo])})
    return saida


def cadencia(videos, agora=None):
    agora = agora or datetime.now(UTC).timestamp()
    datas = sorted(d for d in (datar(v) for v in videos if e_longo(v)) if d and d >= agora - 365 * DIA_S)
    por_mes = {}
    for d in datas:
        chave = datetime.fromtimestamp(d, UTC).strftime("%Y-%m")
        por_mes[chave] = por_mes.get(chave, 0) + 1
    return {"longos_12_meses": len(datas), "por_semana": round(len(datas) / 52, 2),
            "ultimos_90_dias": len([d for d in datas if d >= agora - 90 * DIA_S]), "por_mes": dict(sorted(por_mes.items()))}


def efeito_dos_tracos(anotados):
    saida = {}
    validos = [v for v in anotados if v["relativo"] is not None]
    for nome, regra in TRACOS.items():
        com = [v["relativo"] for v in validos if regra(v["titulo"])]
        sem = [v["relativo"] for v in validos if not regra(v["titulo"])]
        if len(com) >= 3 and len(sem) >= 3:
            a, b = statistics.median(com), statistics.median(sem)
            saida[nome] = {"n_com": len(com), "relativo_com": round(a, 2), "relativo_sem": round(b, 2), "efeito": round(a / b, 2) if b else None}
    return saida


def resumir_curtos(videos, longos):
    curtos = [v for v in videos if e_curto(v) and v.get("views") is not None]
    ao_vivo = [v for v in videos if v.get("aba") == "streams"]
    total_curtos = len([v for v in videos if e_curto(v)])
    return {"n_curtos_na_aba": total_curtos, "n_ao_vivo": len(ao_vivo), "n_curtos": len(curtos), "n_longos": len(longos), "views_medianas_curtos": mediana([v["views"] for v in curtos]),
            "views_medianas_longos": mediana([v["views"] for v in longos]),
            "parte_de_curtos": round(total_curtos / (total_curtos + len(longos)), 3) if total_curtos or longos else None}


def estudar(lista, agora=None):
    anotados = anotar(lista["videos"])
    ordem = sorted((v for v in anotados if v["relativo"] is not None), key=lambda v: v["relativo"], reverse=True)
    pontos = [v for v in anotados if v["relativo"] is not None]
    return {
        "canal": lista.get("channel"), "url": lista.get("url"), "n_longos": len(anotados),
        "views_medianas": mediana([v["views"] for v in anotados]),
        "duracao_mediana_min": round((mediana([v["duracao_s"] for v in anotados]) or 0) / 60, 1),
        "outliers": [v for v in ordem if v["relativo"] >= LIMITE_OUTLIER],
        "melhores": ordem[:10], "piores": ordem[-10:][::-1],
        "medianos": sorted(ordem, key=lambda v: abs(v["relativo"] - 1))[:3],
        "correlacao_duracao_relativo": correlacao_de_postos([v["duracao_s"] for v in pontos], [v["relativo"] for v in pontos]),
        "faixas_de_duracao": faixas_de_duracao(anotados), "cadencia": cadencia(lista["videos"], agora),
        "tracos_do_titulo": efeito_dos_tracos(anotados), "curtos": resumir_curtos(lista["videos"], anotados),
        "todos": anotados,
    }
