import difflib
import re

from scripts.video.montar.base import norm

PARADAS = set("""a an the and or but so to of in on at for with by from into is are was were be been it its it's this that these those i you he she we they
my your me him them us our do does did not no yes as if then than there here have has had will would can could just very really also okay ok now well
what which who when where why how all one's let let's i'll i'm you're that's there's don't doesn't isn't about up out down over some any each every
more most much many few lot little thing things something say says said means mean like get gets got go goes going want need know see look show should must""".split())
UNIDADES = dict(zip("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(1, 20)))
DEZENAS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))


def fim_de_frase(w):
    return bool(re.search(r"[.?!][\"')\]]*$", w))


def _espalhar(saida, toks, janela, faixa):
    s, e = janela
    j1, j2 = faixa
    pesos = [len(t) + 2 for t in toks[j1:j2]]
    tot, acc = sum(pesos), 0
    for k, j in enumerate(range(j1, j2)):
        ini = s + (e - s) * acc / tot
        acc += pesos[k]
        saida.append({"s": ini, "e": s + (e - s) * acc / tot, "w": toks[j]})


def _inserir(saida, toks, janela, faixa):
    antes, depois = janela
    j1, j2 = faixa
    if depois - antes < 0.12 * (j2 - j1):
        if saida:
            ult = saida.pop()
            antes, j1 = ult["s"], j1 - 1
        else:
            depois = antes + 0.12 * (j2 - j1)
    _espalhar(saida, toks, (antes, depois), (j1, j2))


def _aplicar(saida, toks, ws, op):
    tag, i1, i2, j1, j2 = op[0], op[1], op[2], op[3], op[4]
    if tag == "equal":
        saida.extend({"s": ws[i1 + k]["s"], "e": ws[i1 + k]["e"], "w": toks[j1 + k]} for k in range(i2 - i1))
    elif tag == "replace":
        _espalhar(saida, toks, (ws[i1]["s"], ws[i2 - 1]["e"]), (j1, j2))


def _em_ordem(saida):
    for i in range(1, len(saida)):
        j = i
        while j and saida[j - 1]["s"] >= saida[i]["s"]:
            j -= 1
        if j < i:
            nova = []
            _espalhar(nova, [w["w"] for w in saida], (saida[j]["s"], max(saida[i]["e"], saida[j]["s"] + 0.12 * (i + 1 - j))), (j, i + 1))
            saida[j:i + 1] = nova
    return saida


def texto_no_tempo(ws, texto, a0, b0):
    toks = texto.split()
    if not ws or not toks:
        return ws
    saida = []
    ops = difflib.SequenceMatcher(None, [norm(w["w"]) for w in ws], [norm(t) for t in toks], autojunk=False).get_opcodes()
    for op in ops:
        if op[0] == "insert":
            antes = saida[-1]["e"] if saida else a0
            depois = ws[op[1]]["s"] if op[1] < len(ws) else b0
            _inserir(saida, toks, (antes, depois), (op[3], op[4]))
        else:
            _aplicar(saida, toks, ws, op)
    return _em_ordem(saida)


def _junta_dezena(toks, i, w):
    v = DEZENAS[w]
    if i < len(toks) and toks[i] in UNIDADES and UNIDADES[toks[i]] < 10:
        return str(v + UNIDADES[toks[i]]), i + 1
    return str(v), i


def _radical(w):
    w = re.sub(r"'s$", "", w)
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w[:5]


def conteudo(texto):
    toks = re.findall(r"[a-z0-9']+", texto.lower().replace("-", " ").replace("’", "'"))
    out, i = [], 0
    while i < len(toks):
        w = toks[i].strip("'")
        i += 1
        if w in DEZENAS:
            w, i = _junta_dezena(toks, i, w)
        elif w in UNIDADES:
            w = str(UNIDADES[w])
        if w in PARADAS:
            continue
        w = _radical(w)
        if w:
            out.append(w)
    return out


def _marcas(alvo, fluxo):
    return [(i, c) for i, cs in enumerate(fluxo) for c in cs if c in alvo]


def melhor_janela(alvo, fluxo, janela):
    marcas = _marcas(alvo, fluxo)
    melhor, a = (0.0, 0, 0), 0
    for b in range(len(marcas)):
        while marcas[b][0] - marcas[a][0] >= janela:
            a += 1
        cob = len({c for _, c in marcas[a:b + 1]}) / len(alvo)
        if cob > melhor[0]:
            melhor = (cob, marcas[a][0], marcas[b][0] + 1)
    return melhor
