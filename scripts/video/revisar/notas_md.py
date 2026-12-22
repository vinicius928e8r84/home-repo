import re

ITEM = re.compile(r"^(\d+)\.\s+(.*)$")
ADENDO = re.compile(r"^[-*]\s+(\d+)\b\s*[(:\-–—]?\s*(.*?)\)?\s*$")
TITULO = re.compile(r"^#{1,6}\s+(.*)$")
HORA_NO_INICIO = re.compile(r"^~?\s*(\d+):(\d\d(?:\.\d+)?)(?:\s*[–-]\s*~?\s*(\d+):(\d\d(?:\.\d+)?))?[\s,:.]*")
PREFIXO_EXPORTADO = re.compile(r"^(?:\d+\s*)?\(frame \d+\)\s*·\s*(fix|taste|praise)\s*·\s*", re.I)
LINHA_DE_APOIO = re.compile(r"^\s+(on \S+\.\w+|spot x |words “|carried from )")
HORA_NO_MEIO = re.compile(r"(?<![\d:.])(\d{1,2}):([0-5]\d)(?![\d:])")
CITACAO = re.compile(r"\"([^\"]+)\"|“([^”]+)”")
DO_TITULO = (("taste", "taste"), ("praise", "praise"), ("liked", "praise"), ("good", "praise"))
DO_FIM = ("end", "last")
PERTO_S = 10.0
ACERTO_MINIMO = 0.7
FOLGA_DA_JANELA = 3


def tipo_do_titulo(titulo):
    baixo = titulo.lower()
    return next((tipo for marca, tipo in DO_TITULO if marca in baixo), "fix")


def juntar_adendo(itens, linha):
    achou = ADENDO.match(linha)
    if not achou:
        return False
    alvo = next((i for i in itens if i["numero"] == int(achou.group(1))), None)
    if alvo is None:
        return False
    alvo["text"] += " (" + achou.group(2).strip() + ")"
    return True


def itens_do_markdown(texto):
    itens, tipo = [], "fix"
    for linha in texto.splitlines():
        if linha.startswith("```"):
            break
        if LINHA_DE_APOIO.match(linha):
            continue
        titulo, item = TITULO.match(linha), ITEM.match(linha)
        if titulo:
            tipo = tipo_do_titulo(titulo.group(1))
        elif item:
            itens.append({"numero": int(item.group(1)), "kind": tipo, "text": item.group(2).strip()})
        elif juntar_adendo(itens, linha):
            continue
        elif itens and linha.startswith(("  ", "\t")) and linha.strip():
            itens[-1]["text"] += " " + linha.strip()
    return itens


def normal(palavra):
    letras = re.sub(r"[^a-z0-9]", "", palavra.lower())
    return letras[:-1] if len(letras) > 3 and letras.endswith("s") else letras


def comum(a, b):
    linha = [0] * (len(b) + 1)
    for x in a:
        anterior = 0
        for j, y in enumerate(b, 1):
            guardado = linha[j]
            linha[j] = anterior + 1 if x == y else max(linha[j], linha[j - 1])
            anterior = guardado
    return linha[-1]


def fim_da_frase(janela, alvo):
    ultimas = [k for k, dita in enumerate(janela) if dita == alvo[-1]]
    return ultimas[-1] if ultimas else min(len(janela), len(alvo)) - 1


def achados_da_frase(frase, palavras):
    alvo = [normal(p) for p in frase.split() if normal(p)]
    if not alvo:
        return []
    ditas = [normal(p["w"]) for p in palavras]
    largura = len(alvo) + FOLGA_DA_JANELA
    achados = []
    for i, dita in enumerate(ditas):
        if dita != alvo[0]:
            continue
        janela = ditas[i:i + largura]
        acerto = comum(alvo, janela) / len(alvo)
        if acerto >= ACERTO_MINIMO:
            fim = fim_da_frase(janela, alvo) + i
            achados.append({"start": palavras[i]["s"], "end": palavras[fim]["e"], "text": " ".join(p["w"] for p in palavras[i:fim + 1])})
    return achados


def citacoes(texto):
    return [a or b for a, b in CITACAO.findall(texto)]


def cena_citada(texto, cenas):
    nomes = {c["nome"].lower(): c for c in cenas}
    return next((nomes[c.lower()] for c in citacoes(texto) if c.lower() in nomes), None)


def escolher(achados, t, do_fim):
    if t is not None:
        perto = [a for a in achados if a["start"] - PERTO_S <= t <= a["end"] + PERTO_S]
        return min(perto, key=lambda a: abs(a["start"] - t)) if perto else None
    if not achados:
        return None
    return achados[-1] if do_fim else achados[0]


def palavras_citadas(texto, t, palavras):
    do_fim = texto.lower().startswith(DO_FIM)
    for frase in citacoes(texto):
        achado = escolher(achados_da_frase(frase, palavras), t, do_fim)
        if achado:
            return achado
    return None


def tirar_prefixo(nota):
    primeiro = True
    while (achou := PREFIXO_EXPORTADO.match(nota["text"])) and nota["text"][achou.end():].strip():
        if primeiro:
            nota["kind"] = achou.group(1).lower()
        primeiro = False
        nota["text"] = nota["text"][achou.end():].strip()


def hora_do_texto(nota):
    inicio = HORA_NO_INICIO.match(nota["text"])
    if inicio:
        nota["text"] = nota["text"][inicio.end():].strip() or nota["text"]
        nota["t"] = int(inicio.group(1)) * 60 + float(inicio.group(2))
        if inicio.group(3):
            nota["end"] = int(inicio.group(3)) * 60 + float(inicio.group(4))
        tirar_prefixo(nota)
        return
    meio = HORA_NO_MEIO.search(nota["text"])
    if meio:
        nota["t"] = int(meio.group(1)) * 60 + int(meio.group(2))


def nota_do_item(item, palavras, cenas):
    nota = {"id": f"n{item['numero']:02d}", "kind": item["kind"], "text": item["text"], "t": None}
    hora_do_texto(nota)
    cena = None if nota["t"] is not None else cena_citada(nota["text"], cenas)
    if cena:
        nota["t"] = cena["t"]
        return nota
    achado = palavras_citadas(nota["text"], nota["t"], palavras)
    if achado:
        nota["words"] = achado
        nota["t"] = achado["start"] if nota["t"] is None else nota["t"]
    return nota


def do_markdown(texto, palavras=(), cenas=()):
    return [nota_do_item(item, list(palavras), list(cenas)) for item in itens_do_markdown(texto)]
