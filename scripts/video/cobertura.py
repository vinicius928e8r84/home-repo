import argparse
import json
import os
import re
import sys

from scripts.video.prototipo_kit import marcas

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prototipo_kit")


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def kit_da_cena(cena, pasta=KIT):
    kit = ler_json(os.path.join(pasta, f"cena_{cena}.json"))
    frases = [{"id": f["id"], "frase": marcas.simples(f["linhas"])} for p in kit["pontos"] for f in p["frases"]]
    return frases, [c["id"] for c in kit.get("cobrir", [])]


def ids_no_texto(texto, ids):
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    return {i for i in ids if any(re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", linha) for linha in linhas)}


def ids_com_peca(tabela):
    return {f["id"] for f in tabela["frases"] if f["pecas"]}


def ids_da_escolha(garimpo):
    escolhidas = {f["id"] for f in garimpo["frases"] if f.get("melhor")}
    regravar = {f["id"] for f in garimpo["frases"] if f.get("regravar")}
    return escolhidas, regravar


def frases_sem_cobertura(frases, com_tomada, regravar=frozenset()):
    return [f for f in frases if f["id"] not in com_tomada and f["id"] not in regravar]


def itens_sem_cobertura(itens, garimpo, regravar):
    dados = {c["id"]: c for c in garimpo.get("cobrir", [])}
    return [i for i in itens if i not in regravar and not (dados.get(i, {}).get("frases") or dados.get(i, {}).get("regravar"))]


def linha_da_frase(frase):
    return f"frase sem tomada escolhida nem linha em regravar.md: {frase['id']} “{frase['frase']}”"


def sem_peca_na_tabela(cena, caminho, pasta=KIT):
    frases, _ = kit_da_cena(cena, pasta)
    faltam = frases_sem_cobertura(frases, ids_com_peca(ler_json(caminho)))
    return [f"frase sem peça gravada: {f['id']} “{f['frase']}”" for f in faltam]


def verificar(cena, garimpo, texto_regravar="", pasta=KIT):
    frases, itens = kit_da_cena(cena, pasta)
    escolhidas, regravar = ids_da_escolha(garimpo)
    regravar |= ids_no_texto(texto_regravar, [f["id"] for f in frases] + itens)
    faltas = [linha_da_frase(f) for f in frases_sem_cobertura(frases, escolhidas, regravar)]
    return faltas + [f"item cobrir sem pedaço escolhido nem linha em regravar.md: {i}" for i in itens_sem_cobertura(itens, garimpo, regravar)]


def main(argv=None):
    leitor = argparse.ArgumentParser(prog="checar", description="toda frase do kit da cena tem tomada escolhida ou linha em regravar.md")
    leitor.add_argument("--cena", type=int, required=True)
    leitor.add_argument("--garimpo", required=True, help="garimpo-B.json")
    leitor.add_argument("--regravar", help="regravar.md da cena")
    leitor.add_argument("--kit", default=KIT)
    opcoes = leitor.parse_args(argv)
    texto = open(opcoes.regravar, encoding="utf-8").read() if opcoes.regravar and os.path.isfile(opcoes.regravar) else ""
    faltas = verificar(opcoes.cena, ler_json(opcoes.garimpo), texto, opcoes.kit)
    for linha in faltas:
        sys.stderr.write(linha + "\n")
    sys.stdout.write(f"cena {opcoes.cena}: {'reprovada, ' + str(len(faltas)) + ' faltas' if faltas else 'toda frase tem tomada escolhida ou regravar'}\n")
    return 1 if faltas else 0
