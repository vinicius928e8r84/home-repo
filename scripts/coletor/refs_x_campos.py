import re

LINK = re.compile(r"^/(\w{1,15})/status/(\d{5,20})$")
FIXADO = re.compile(r"^(Pinned|Fixado)")
REPOSTOU = re.compile(r"(reposted|repostou)$")
NUMERO = re.compile(r"(\d[\d.,]*)\s*(?:(K|M|B|mil|mi)\b)?")
PARTE = re.compile(r"^\s*(\d{1,2})/(?:\d{1,2})?(?=\s)")
MILHARES = {"K": 1_000, "mil": 1_000, "M": 1_000_000, "mi": 1_000_000, "B": 1_000_000_000}
METRICAS = (
    ("respostas", re.compile(r"repl|resposta", re.IGNORECASE)),
    ("reposts", re.compile(r"repost", re.IGNORECASE)),
    ("curtidas", re.compile(r"like|curtida", re.IGNORECASE)),
    ("salvos", re.compile(r"bookmark|salvo", re.IGNORECASE)),
    ("visualizacoes", re.compile(r"view|visualiza", re.IGNORECASE)),
)


def numero(texto):
    achado = NUMERO.match(texto.strip())
    if not achado:
        return None
    algarismos, sufixo = achado.groups()
    if sufixo:
        return round(float(algarismos.replace(",", ".")) * MILHARES[sufixo])
    return int(re.sub(r"[.,]", "", algarismos))


def numeros(rotulo):
    achados = dict.fromkeys(nome for nome, _ in METRICAS)
    for pedaco in rotulo.split(", "):
        nome = next((nome for nome, palavra in METRICAS if palavra.search(pedaco)), None)
        if nome:
            achados[nome] = numero(pedaco)
    return achados


def _formato(bruto, fio):
    ordem = (
        ("artigo", bruto["artigo"] is not None),
        ("thread", fio),
        ("enquete", bruto["enquete"]),
        ("video", bruto["video"]),
        ("imagem", bruto["alts"]),
        ("citacao", bruto["citado"]),
        ("cartao-de-link", bruto["cartao"]),
    )
    return next((nome for nome, vale in ordem if vale), "texto")


def post(bruto, perfil, lido_em):
    achado = LINK.match(bruto["link"] or "")
    if not achado or not bruto["data"]:
        return None
    autor, identificador = achado.groups()
    escrita = PARTE.match(bruto["texto"])
    parte = int(escrita.group(1)) if escrita else None
    fio = bruto["fio"] or parte == 1
    link = f"https://x.com{bruto['link']}"
    return {
        "id": f"x-ref:{identificador}",
        "fonte": "x-ref",
        "perfil": perfil,
        "autor": autor,
        "link": link,
        "data": bruto["data"],
        "texto": bruto["texto"],
        "texto_inteiro": not bruto["cortado"],
        "formato": _formato(bruto, fio),
        "titulo": bruto["artigo"],
        "thread": {"parte": parte, "primeira": link if fio and parte in (None, 1) else None} if fio else None,
        "resposta": bruto["resposta"],
        "repost": bool(REPOSTOU.search(bruto["contexto"])) or autor.lower() != perfil.lower(),
        "fixado": bool(FIXADO.match(bruto["contexto"])),
        "citado": bruto["citado"],
        "duracao": bruto["duracao"] or None,
        "imagens": {"quantas": len(bruto["alts"]), "alts": [a for a in bruto["alts"] if a not in ("", "Image", "Imagem")]},
        "numeros": numeros(bruto["metricas"]),
        "lido_em": lido_em,
    }


def proprio(item):
    return not (item["repost"] or item["resposta"] or item["fixado"])


def com_midia(item):
    return bool(item["imagens"]["quantas"]) or item["formato"] in ("video", "artigo", "enquete", "cartao-de-link")
