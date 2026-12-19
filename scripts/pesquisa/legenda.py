import re
from itertools import pairwise

JANELA_DO_GANCHO_S = 30

CHAMADAS = {
    "inscrever_ou_curtir": r"\b(subscribe|smash (the )?like|hit (the )?like|like (and|&) subscribe|like the video|notification bell)\b",
    "link_na_descricao": r"\b(link (is )?(in|below)|in the description|description below|down below|linked below)\b",
    "patrocinio": r"\b(sponsor\w*|brought to you by|use (the )?code|promo code|discount|% off|affiliate)\b",
    "comunidade_ou_curso": r"\b(join (my|our|the)|community|discord|newsletter|skool|course|workshop|school|waitlist|sign up|free guide)\b",
    "comentar": r"\b(let me know in the comments|comment below|drop a comment|leave a comment|in the comments)\b",
    "proximo_video": r"\b(next video|watch (this|my) next|check out (this|my|the) (other|previous|last)|video (on|about) this)\b",
}

GANCHOS = {
    "pergunta": r"\?",
    "promessa": r"\b(in this video|i('m| am) going to|i'll show|let me show|you('ll| will) (learn|see)|by the end|today (i|we)|here('s| is) how|how to)\b",
    "numero": r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion)\b",
    "novidade": r"\b(just (released|dropped|announced|launched)|new|brand new|released|announced|launched|this week|yesterday|today)\b",
    "contra_a_corrente": r"\b(wrong|stop|don't|do not|never|myth|lie|mistake|nobody|no one|everyone|most people|actually|but)\b",
    "exagero": r"\b(insane|crazy|incredible|game.?changer|best|worst|biggest|changed everything|blew my mind|massive)\b",
    "historia_pessoal": r"\b(i (was|had|spent|used|built|tried|made|just|have been)|my (team|company|friend|week|day))\b",
    "voce": r"\b(you|your|you're)\b",
    "mostra_a_coisa": r"\b(let me show|here (is|we have)|look at|check this out|as you can see|this is|watch)\b",
}

PAGAMENTO = r"\b(so that('s| is)|in summary|to recap|in conclusion|the takeaway|takeaway|the key (thing|point)|to wrap up|that's it|that's all|thanks for watching|see you)\b"


def duracao_efetiva(trechos):
    saida = []
    for i, trecho in enumerate(trechos):
        proximo = trechos[i + 1]["start"] if i + 1 < len(trechos) else trecho["start"] + trecho["duration"]
        saida.append(max(0.1, min(trecho["duration"], proximo - trecho["start"])))
    return saida


def palavras_dos_trechos(trechos):
    palavras = []
    for trecho, duracao in zip(trechos, duracao_efetiva(trechos)):
        partes = [p for p in trecho["text"].replace("\n", " ").split() if not (p.startswith("[") and p.endswith("]"))]
        for i, parte in enumerate(partes):
            palavras.append({"t": round(trecho["start"] + duracao * i / len(partes), 2), "p": parte})
    return palavras


def ritmo(trechos, duracao_s):
    palavras = palavras_dos_trechos(trechos)
    if len(palavras) < 20 or not duracao_s:
        return {"palavras": len(palavras), "ppm_bruto": None, "ppm_de_fala": None, "fala_s": None}
    fala = sum(duracao_efetiva(trechos))
    return {"palavras": len(palavras), "ppm_bruto": round(len(palavras) / (duracao_s / 60)),
            "ppm_de_fala": round(len(palavras) / (fala / 60)), "fala_s": round(fala, 1)}


def texto_do_trecho(palavras, inicio_s, fim_s):
    return " ".join(p["p"] for p in palavras if inicio_s <= p["t"] < fim_s)


def gancho(palavras, titulo):
    texto = texto_do_trecho(palavras, 0, JANELA_DO_GANCHO_S)
    marcas = [nome for nome, regra in GANCHOS.items() if re.search(regra, texto, re.IGNORECASE)]
    significativas = {w for w in re.findall(r"[a-z0-9]{4,}", titulo.lower())} - {"this", "that", "with", "from", "your", "what", "have", "about"}
    ditas = set(re.findall(r"[a-z0-9]{4,}", texto.lower()))
    return {"texto": texto, "marcas": marcas, "palavras": len(texto.split()),
            "repete_o_titulo": round(len(significativas & ditas) / len(significativas), 2) if significativas else None}


def chamadas(palavras, duracao_s):
    if not palavras or not duracao_s:
        return []
    corrido = " ".join(p["p"] for p in palavras)
    achadas = []
    for tipo, regra in CHAMADAS.items():
        for achado in re.finditer(regra, corrido, re.IGNORECASE):
            indice = min(len(corrido[: achado.start()].split()), len(palavras) - 1)
            achadas.append({"tipo": tipo, "t_s": round(palavras[indice]["t"]), "pos_pct": round(100 * palavras[indice]["t"] / duracao_s)})
    return sorted(achadas, key=lambda c: c["t_s"])


def fechamento(palavras, duracao_s):
    if not palavras or not duracao_s:
        return {"texto": "", "tem_resumo": False}
    texto = texto_do_trecho(palavras, max(0, duracao_s - 45), duracao_s + 5)
    return {"texto": texto, "tem_resumo": bool(re.search(PAGAMENTO, texto, re.IGNORECASE))}


def estrutura(capitulos, duracao_s):
    if not capitulos:
        return {"n_capitulos": 0, "primeiro_capitulo_s": None, "capitulo_mediano_s": None}
    inicios = [c["inicio_s"] or 0 for c in capitulos] + [duracao_s]
    tamanhos = sorted(b - a for a, b in pairwise(inicios))
    return {"n_capitulos": len(capitulos), "primeiro_capitulo_s": round(inicios[1] - inicios[0]) if len(inicios) > 2 else None,
            "capitulo_mediano_s": round(tamanhos[len(tamanhos) // 2])}


def analisar(trechos, detalhes):
    palavras = palavras_dos_trechos(trechos)
    duracao = detalhes.get("duracao_s")
    return {"ritmo": ritmo(trechos, duracao), "gancho": gancho(palavras, detalhes.get("titulo") or ""),
            "chamadas": chamadas(palavras, duracao), "fechamento": fechamento(palavras, duracao),
            "estrutura": estrutura(detalhes.get("capitulos") or [], duracao or 0)}
