import json
import re
from collections import Counter, namedtuple

from scripts.aprender import barrar, fontes, regras
from scripts.coletor import filtro

FILTRO = "ditado.json"
ORIGEM = "wispr"
LOTES_POR_DIA = 3
APP_FORA = "app de senha, banco ou saúde"
SEM_DATA = "sem data legível"
OUTRA = "dado de outra pessoa"
PUXAM = (barrar.INTIMO, barrar.SEGREDO, barrar.CONTATO, barrar.RESERVADO)
Peneira = namedtuple("Peneira", "apps motivos puxam trocar")


def carregar(persona, trocar):
    try:
        lido = json.loads((persona / FILTRO).read_text(encoding="utf-8"))
        motivos = {nome: re.compile(padrao) for nome, padrao in lido["motivos"].items()}
        return Peneira(re.compile(lido["apps"]), motivos, (*PUXAM, *lido["puxam"]), trocar)
    except (OSError, ValueError, KeyError, re.error) as erro:
        raise barrar.SemListas(f"falta ou está ilegível o {FILTRO}") from erro


def motivo(registro, peneira):
    texto = registro["texto"]
    if peneira.apps.search(registro["app"]):
        return APP_FORA
    try:
        barrar.momento(registro["data"])
    except ValueError:
        return SEM_DATA
    if achado := barrar.motivo(texto, de_conversa=True):
        return achado
    simples = filtro.dobrar(texto)
    if achado := next((nome for nome, padrao in peneira.motivos.items() if padrao.search(simples)), ""):
        return achado
    return OUTRA if barrar.de_terceiro(texto) or peneira.trocar(texto) != texto else ""


def filtrar(linhas, peneira):
    for r in linhas:
        r["app"], r["data"] = r["app"] or "", str(r["data"] or "").replace(" +", "+").replace(" -", "-")
    motivos = [motivo(r, peneira) for r in linhas]
    focos = [(r["app"], barrar.momento(r["data"])) for r, m in zip(linhas, motivos) if m in peneira.puxam]
    for i, r in enumerate(linhas):
        if not motivos[i] and any(app == r["app"] and abs(barrar.momento(r["data"]) - quando) <= barrar.VIZINHANCA for app, quando in focos):
            motivos[i] = barrar.PERTO
    return [r for r, m in zip(linhas, motivos) if not m], Counter(m for m in motivos if m)


def apagados(pasta):
    arquivo = pasta / "apagados.txt"
    return set(arquivo.read_text(encoding="utf-8").split()) if arquivo.exists() else set()


def unidades(persona, limpar):
    pasta = persona / "wispr"
    linhas = [r for arquivo in sorted(pasta.glob("ficaram-*.jsonl")) for r in regras.ler(arquivo)]
    if not linhas:
        return []
    peneira = carregar(persona, filtro.trocador(fontes.nomes(persona)))
    fora = apagados(pasta)
    passaram = filtrar([r for r in linhas if r["id"] not in fora], peneira)[0]
    brutas = [
        fontes.unidade(ORIGEM, f"{ORIGEM}:{r['data'][:10]}", r["data"][:10], [r["texto"]])
        for r in sorted(passaram, key=lambda r: r["data"], reverse=True)
    ]
    return [u for u in fontes.preparar(brutas, limpar) if fontes.aberta(u)]
