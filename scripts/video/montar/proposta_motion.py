import json

from scripts.video.montar.base import mmss
from scripts.video.montar.texto import fim_de_frase
from scripts.video.montar.tempo import deixa, palavras_em
from scripts.video.montar.velocidade import saida

PALAVRAS_DA_DEIXA = 3
PALAVRAS_DA_ETIQUETA = 6
COLUNA = {"x": 1300, "y": 250, "passo": 80}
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


def _etiqueta(i, frase, na):
    texto = " ".join(w["w"] for w in frase[:PALAVRAS_DA_ETIQUETA]).strip(",;:.!?")
    return {"tipo": "etiqueta", "texto": texto, "cor": CORES[i % len(CORES)], "x": COLUNA["x"], "y": COLUNA["y"] + COLUNA["passo"] * i, "na": na, "efeito": "pop", "dur": 0.32}


def propor(P, segs, buraco):
    cena, a, b = buraco["cena"], buraco["a"], buraco["b"]
    pal = palavras_em(P, segs)
    elementos, quando = [], []
    for frase in frases_do_buraco(P, segs, cena, (a, b)):
        na = _deixa_da(pal, cena, frase)
        if na:
            elementos.append(_etiqueta(len(elementos), frase, na))
            quando.append((mmss(saida(P, frase[0]["t"])), " ".join(w["w"] for w in frase)))
    nome = f"proposto: cena {cena}, {mmss(saida(P, a))}"
    return {"nome": nome, "cena": cena, "ancora": "mapa", "de": {"na": elementos[0]["na"]} if elementos else None, "ate": {"na": elementos[-1]["na"], "fim": True} if elementos else None, "elementos": elementos}, quando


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
