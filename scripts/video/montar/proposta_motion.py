import json

from scripts.video.montar.base import mmss
from scripts.video.montar.texto import fim_de_frase
from scripts.video.montar.tempo import deixa, deixa_fim, palavras_em
from scripts.video.montar.velocidade import duracao, saida

PALAVRAS_DA_DEIXA = 3
PALAVRAS_DA_ETIQUETA = 6
COLUNA = {"x": 1300, "y": 250, "passo": 80}
MARGEM_DO_QUADRO = 90
FOLGA_DA_ULTIMA = 0.1
CORES = ("roxo", "laranja", "verde")


def frases_do_buraco(P, segs, cena, janela):
    a, b = janela
    ws = [w for w in palavras_em(P, segs) if w["cena"] == cena and a - 1e-6 <= w["t"] < b]
    frases, atual = [], []
    for w in ws:
        atual.append(w)
        if fim_de_frase(w["w"]):
            frases.append(atual)
            atual = []
    return frases + ([atual] if atual else [])


def _deixa_da(pal, cena, frase):
    for n in range(PALAVRAS_DA_DEIXA, len(frase) + 1):
        na = " ".join(w["w"] for w in frase[:n])
        if deixa(pal, cena, na) == frase[0]["t"]:
            return na
    return None


def medida_da_etiqueta(texto, cor):
    from scripts.video.montar import motion
    return motion.etiqueta(texto, cor).size


def linhas_da_coluna(P):
    alto = medida_da_etiqueta("A", CORES[0])[1]
    return int((P.pd.quadro.altura - MARGEM_DO_QUADRO - alto - COLUNA["y"]) // COLUNA["passo"]) + 1


def _x_da_etiqueta(P, largura):
    return max(MARGEM_DO_QUADRO, min(COLUNA["x"], P.pd.quadro.largura - MARGEM_DO_QUADRO - largura))


def _etiqueta(P, i, frase, na):
    texto = " ".join(w["w"] for w in frase[:PALAVRAS_DA_ETIQUETA]).strip(",;:.!?")
    y = COLUNA["y"] + COLUNA["passo"] * (i % linhas_da_coluna(P))
    cor = CORES[i % len(CORES)]
    x = _x_da_etiqueta(P, medida_da_etiqueta(texto, cor)[0])
    return {"tipo": "etiqueta", "texto": texto, "cor": cor, "x": x, "y": y, "na": na, "efeito": "pop", "dur": 0.32}


def _cauda_da(pal, cena, frase):
    fim = frase[-1]["e"]
    for n in range(min(PALAVRAS_DA_DEIXA, len(frase)), len(frase) + 1):
        cauda = " ".join(w["w"] for w in frase[-n:])
        for vez in range(1, 6):
            achou = deixa_fim(pal, cena, cauda, vez)
            if achou is None:
                break
            if achou == fim:
                return cauda, vez
    return None, 1


def _depois_da_ultima(P, frase, cena_fim):
    mp = P.pd.motion
    fim_da_frase = frase[-1]["e"]
    inicio = frase[0]["t"] - mp.adianto
    janela = fim_da_frase + mp.depois
    em_tela = duracao(P, inicio, janela - mp.saida)
    falta = max(0.0, P.pd.regras.ultima_peca + FOLGA_DA_ULTIMA - em_tela)
    cabe = max(0.0, duracao(P, janela, cena_fim)) if cena_fim is not None else falta
    return round(min(falta, cabe), 2)


def _ate(P, pal, frase, cena_fim):
    cauda, vez = _cauda_da(pal, frase[0]["cena"], frase)
    if cauda is None:
        return None
    ate = {"na": cauda, "fim": True}
    if vez > 1:
        ate["vez"] = vez
    depois = _depois_da_ultima(P, frase, cena_fim)
    if depois:
        ate["depois"] = depois
    return ate


def _saidas(P, elementos):
    linhas = linhas_da_coluna(P)
    for i, e in enumerate(elementos[:-linhas]):
        e["sai"] = {"na": elementos[i + linhas]["na"]}
    return elementos


def propor(P, segs, buraco):
    cena, a, b = buraco["cena"], buraco["a"], buraco["b"]
    pal = palavras_em(P, segs)
    cena_fim = max((s["t"] + s["n"] / P.pd.quadro.fps for s in segs if s["cena"] == cena), default=None)
    elementos, quando, ultima = [], [], None
    for frase in frases_do_buraco(P, segs, cena, (a, b)):
        na = _deixa_da(pal, cena, frase)
        if na:
            elementos.append(_etiqueta(P, len(elementos), frase, na))
            quando.append((mmss(saida(P, frase[0]["t"])), " ".join(w["w"] for w in frase)))
            ultima = frase
    ate = _ate(P, pal, ultima, cena_fim) if ultima else None
    if ate is None:
        elementos, quando = [], []
    nome = f"proposto: cena {cena}, {mmss(saida(P, a))}"
    return {"nome": nome, "cena": cena, "ancora": "mapa", "de": {"na": elementos[0]["na"]} if elementos else None, "ate": ate, "elementos": _saidas(P, elementos)}, quando


def texto_da_proposta(P, segs, buracos):
    motions, linhas = [], []
    for buraco in buracos:
        motion, quando = propor(P, segs, buraco)
        if not motion["elementos"]:
            continue
        motions.append(motion)
        linhas.append(f"- Proposta para o buraco da cena {buraco['cena']} ({motion['nome']}): uma etiqueta por frase dita nele, com o texto e a deixa tirados da fala:")
        linhas += [f"    - {hora}: “{frase}”" for hora, frase in quando]
    if not motions:
        return []
    P.trab.mkdir(parents=True, exist_ok=True)
    (P.trab / "motions-propostos.json").write_text(json.dumps(motions, ensure_ascii=False, indent=1), encoding="utf-8")
    return linhas + [f"- Os {len(motions)} motions estão em {P.trab / 'motions-propostos.json'}: cole em `motions` da lista de cortes e mexa só em `x` e `y` se cobrirem o mapa."]
