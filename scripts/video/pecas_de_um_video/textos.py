import re

from scripts.video.montar.base import mmss

REDES = ("youtube", "shorts", "tiktok", "instagram", "x", "linkedin")
LIMITES = {
    "youtube": {"titulo": 100, "texto": 5000},
    "shorts": {"titulo": 100, "texto": 5000},
    "tiktok": {"texto": 2200, "etiquetas": 5},
    "instagram": {"texto": 2200, "etiquetas": 5},
    "x": {"texto": 280, "etiquetas": 1},
    "linkedin": {"texto": 3000, "etiquetas": 3},
}
PESO_DO_LINK_NO_X = 23
FRASES = {
    "en": {"inteiro": "Full video", "fonte": "Source", "momentos": "Chapters", "comeco": "Start", "salvar": "Save this one for later.",
           "trechos": "Moments worth your time", "veja": "Watch the whole conversation", "bio": "Full video: link in bio."},
    "pt": {"inteiro": "Vídeo completo", "fonte": "Fonte", "momentos": "Capítulos", "comeco": "Começo", "salvar": "Salve para ver depois.",
           "trechos": "Momentos que valem o seu tempo", "veja": "Veja a conversa inteira", "bio": "Vídeo completo: link na bio."},
}


def encurtar(texto, limite):
    texto = " ".join(texto.split())
    if len(texto) <= limite:
        return texto
    return texto[:_fim_da_palavra(texto, limite - 1)].rstrip(" ,;:.") + "…"


def _fim_da_palavra(texto, limite):
    corte = texto.rfind(" ", 0, limite + 1)
    return corte if corte > 0 else limite


def tamanho_no_x(texto):
    sem_link = re.sub(r"https?://\S+", "", texto)
    links = len(re.findall(r"https?://\S+", texto))
    return links * PESO_DO_LINK_NO_X + sum(1 if ord(c) < 0x1100 or 0x2000 <= ord(c) <= 0x201F or 0x2032 <= ord(c) <= 0x2037 else 2 for c in sem_link)


def _etiquetas(ficha, corte, quantas):
    todas = list(dict.fromkeys((corte or {}).get("hashtags", []) + ficha.get("hashtags", [])))
    return " ".join("#" + h.lstrip("#") for h in todas[:quantas])


def _credito(ficha, f):
    return f"{f['fonte']}: {ficha['autor']}, {ficha['licenca']}. {ficha['endereco']}"


def _juntar(*partes):
    return "\n\n".join(p.strip() for p in partes if p and p.strip())


def _marca(s):
    return mmss(int(s)).split(".")[0]


def capitulos(ficha, cortes, f):
    cortes = sorted(cortes, key=lambda c: c["inicio"])
    marcos = [(0, f["comeco"])] if cortes[0]["inicio"] >= 10 else []
    marcos += [(0 if not marcos and k == 0 else c["inicio"], c["titulo"]) for k, c in enumerate(cortes)]
    return "\n".join(f"{_marca(t)} {nome}" for t, nome in marcos)


def youtube(ficha, cortes, f):
    return [{"titulo": encurtar(ficha["titulo"], 100), "texto": _juntar(
        ficha["resumo"], f["momentos"] + ":\n" + capitulos(ficha, cortes, f), ficha.get("pergunta"), _credito(ficha, f), _etiquetas(ficha, None, 3))}]


def shorts(ficha, cortes, f):
    return [{"corte": c["nome"], "titulo": encurtar(c["titulo"], 90) + " #Shorts", "texto": _juntar(
        c["resumo"], f"{f['inteiro']}: {ficha['link']}", _credito(ficha, f), _etiquetas(ficha, c, 3))} for c in cortes]


def tiktok(ficha, cortes, f):
    return [{"corte": c["nome"], "texto": _juntar(f"{c['titulo']} {_etiquetas(ficha, c, 4)}", f"{f['fonte']}: {ficha['autor']}, {ficha['licenca']}.")} for c in cortes]


def instagram(ficha, cortes, f):
    return [{"corte": c["nome"], "texto": _juntar(
        encurtar(c["titulo"], 120), c["resumo"], f["salvar"] + " " + f["bio"], f"{f['fonte']}: {ficha['autor']}, {ficha['licenca']}.", _etiquetas(ficha, c, 5))} for c in cortes]


def x(ficha, cortes, f):
    saida = []
    for c in cortes:
        fim = "\n\n" + ficha["link"]
        resumo = encurtar(c["resumo"], 280 - tamanho_no_x(c["titulo"] + "\n\n" + fim) - 4)
        saida.append({"corte": c["nome"], "texto": f"{c['titulo']}\n\n{resumo}{fim}"})
    return saida


def linkedin(ficha, cortes, f):
    lista = "\n\n".join(f"→ {c['titulo']}\n{c['resumo']}" for c in cortes)
    return [{"corte": cortes[0]["nome"], "texto": _juntar(
        ficha.get("gancho") or cortes[0]["titulo"], ficha["resumo"], f["trechos"] + ":\n\n" + lista, ficha.get("pergunta"),
        f"{f['veja']}: {ficha['link']}", _credito(ficha, f), _etiquetas(ficha, None, 3))}]


def problemas(rede, peca):
    limite, achados = LIMITES[rede], []
    medir = tamanho_no_x if rede == "x" else len
    if len(peca.get("titulo", "")) > limite.get("titulo", 0):
        achados.append(f"{rede}: título com {len(peca['titulo'])} letras, máximo {limite['titulo']}")
    if medir(peca["texto"]) > limite["texto"] or (rede in ("youtube", "shorts") and len(peca["texto"].encode("utf-8")) > 5000):
        achados.append(f"{rede}: texto com {medir(peca['texto'])} letras, máximo {limite['texto']}")
    if len(re.findall(r"(?<!\S)#\w", peca["texto"])) > limite.get("etiquetas", 15):
        achados.append(f"{rede}: hashtags demais")
    if rede in ("youtube", "shorts") and re.search(r"[<>]", peca.get("titulo", "") + peca["texto"]):
        achados.append(f"{rede}: o YouTube não aceita < nem >")
    return achados


def escrever(ficha, cortes, pasta):
    f = FRASES["pt" if ficha["idioma"] == "pt" else "en"]
    pasta.mkdir(parents=True, exist_ok=True)
    achados, feitas = [], {}
    for rede in REDES:
        pecas = globals()[rede](ficha, cortes, f)
        feitas[rede] = pecas
        linhas = []
        for p in pecas:
            achados += problemas(rede, p)
            linhas.append((f"=== {p['corte']}.mp4 ===\n\n" if p.get("corte") else "") + (p["titulo"] + "\n\n" if p.get("titulo") else "") + p["texto"])
        (pasta / f"{rede}.txt").write_text("\n\n\n".join(linhas) + "\n", encoding="utf-8")
    return feitas, achados
