import json
import re

PARADAS = frozenset(
    "a about all an and are as at be but by can do for from has have how i if in is it its me my no not of on one or so that the "
    "then there they this to up was we what when which who will with you your".split()
)
PESO_MINIMO = 0.5


class ErroDePlano(Exception):
    pass


def ler_plano(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    cenas = dados.get("cenas") if isinstance(dados, dict) else dados
    if isinstance(cenas, dict):
        cenas = [{"cena": int(n), **c} for n, c in sorted(cenas.items(), key=lambda par: int(par[0]))]
    if not isinstance(cenas, list) or not cenas:
        raise ErroDePlano("o plano de cenas precisa ter uma lista de cenas (ou {cenas: {1: ...}}), cada uma com nome e tela")
    return [normalizar_cena(c, n) for n, c in enumerate(cenas, 1)]


def normalizar_cena(cena, ordem):
    nome = cena.get("nome") or cena.get("titulo")
    if not isinstance(nome, str) or not nome.strip():
        raise ErroDePlano(f"a cena {ordem} do plano não tem nome")
    falas = cena.get("falas") or [
        {"titulo": p.get("titulo", ""), "texto": " ".join(p.get("modelo", []))} for p in cena.get("pontos", [])
    ]
    return {
        "cena": cena.get("cena", ordem), "nome": nome.strip(), "tela": str(cena.get("tela", "")).strip(),
        "falas": falas, "ponte": cena.get("ponte"),
    }


def palavras_de_conteudo(texto):
    return {p for p in re.findall(r"[a-z0-9']+", texto.lower()) if p not in PARADAS and len(p) > 2}


def vocabulario(cena):
    partes = [cena["nome"], cena["tela"], str(cena.get("ponte") or "")]
    for fala in cena["falas"]:
        partes += [str(fala.get("titulo", "")), str(fala.get("texto", ""))]
    return palavras_de_conteudo(" ".join(partes))


def pesos(cenas):
    vocabularios = [vocabulario(c) for c in cenas]
    return vocabularios, {p: 1 / sum(p in v for v in vocabularios) for v in vocabularios for p in v}


def notas_da_frase(frase, vocabularios, peso):
    palavras = palavras_de_conteudo(frase)
    return [sum(peso[p] for p in palavras & v) for v in vocabularios]


def melhor_caminho(todas):
    n_cenas = len(todas[0])
    anterior, voltas = [0.0] * n_cenas, []
    for notas in todas:
        atual, volta, melhor, onde = [], [], None, 0
        for cena in range(n_cenas):
            if melhor is None or anterior[cena] >= melhor:
                melhor, onde = anterior[cena], cena
            atual.append(melhor + notas[cena])
            volta.append(onde)
        anterior = atual
        voltas.append(volta)
    cena = max(range(n_cenas), key=lambda c: (anterior[c], c))
    caminho = []
    for volta in reversed(voltas):
        caminho.append(cena)
        cena = volta[cena]
    return caminho[::-1]


def distribuir(frases, cenas):
    por_cena = [[] for _ in cenas]
    if not frases:
        return por_cena
    vocabularios, peso = pesos(cenas)
    todas = [[n if n >= PESO_MINIMO else 0.0 for n in notas_da_frase(f, vocabularios, peso)] for f in frases]
    for frase, cena in zip(frases, melhor_caminho(todas)):
        por_cena[cena].append(frase)
    return por_cena
