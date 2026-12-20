import argparse
import contextlib
import json
import os
import sys

from scripts.video import candidatas, candidatas_divisao, candidatas_entrada, sujeira
from scripts.video.prototipo_kit import marcas

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prototipo_kit")
PAUSA_LONGA_S = 2.0
ACEITACAO = 0.05
COBERTURA_MINIMA = 0.05
SOLTA = "fora-do-roteiro"
PALAVRAS_SOLTAS = 5
REINICIOS = ("falso começo", "palavra repetida")
EXTRA = "fora do texto"


def frases_do_kit(cena, pasta=KIT):
    with open(os.path.join(pasta, f"cena_{cena}.json"), encoding="utf-8") as arquivo:
        kit = json.load(arquivo)
    achadas = [{"id": f["id"], "frase": marcas.simples(f["linhas"])} for p in kit["pontos"] for f in p["frases"]]
    return [{"cena": cena, **f} for f in achadas]


def palavras_da_sessao(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return [candidatas_entrada.palavra_da_transcricao(p) for p in json.load(arquivo)["palavras"]]


def pausas_longas(palavras):
    pares = zip(palavras, palavras[1:])
    return [{"tipo": "pausa longa", "s": a["fim"], "e": b["inicio"]} for a, b in pares if b["inicio"] - a["fim"] >= PAUSA_LONGA_S]


def reinicios(palavras, frase):
    achados = sujeira.achar(sujeira.do_ouvido(palavras), frase)
    return [{"tipo": a["tipo"], "s": a["s"], "e": a["e"], "texto": a["texto"]} for a in achados if a["tipo"] in REINICIOS]


def palavras_extras(palavras, frase):
    achados = sujeira.achar(sujeira.do_ouvido(palavras), frase)
    return sum(len(a["palavras"]) for a in achados if a["tipo"] == EXTRA)


@contextlib.contextmanager
def limiares_baixos():
    alvos = ((candidatas_divisao, "ACEITACAO", ACEITACAO), (candidatas_divisao, "COBERTURA_MINIMA", COBERTURA_MINIMA), (candidatas, "COBERTURA_MINIMA", COBERTURA_MINIMA))
    antes = [getattr(modulo, nome) for modulo, nome, _ in alvos]
    for modulo, nome, valor in alvos:
        setattr(modulo, nome, valor)
    try:
        yield
    finally:
        for (modulo, nome, _), valor in zip(alvos, antes):
            setattr(modulo, nome, valor)


def peca_de(sessao, frase, tentativa, palavras):
    dentro = [p for p in palavras if tentativa["inicio"] <= p["inicio"] and p["fim"] <= tentativa["fim"]]
    defeitos = pausas_longas(dentro) + reinicios(dentro, frase)
    return {
        "sessao": sessao,
        "inicio_s": tentativa["inicio"],
        "fim_s": tentativa["fim"],
        "texto_ouvido": tentativa["texto_transcrito"],
        "cobertura_pct": tentativa.get("cobertura_pct"),
        "estado": tentativa.get("estado", "ouvir"),
        "defeitos": defeitos,
        "tropecos": sum(d["tipo"] in REINICIOS for d in defeitos),
        "palavras_extras": palavras_extras(dentro, frase),
    }


def soltas(sessao, palavras, pecas):
    livres = [p for p in palavras if not any(x["inicio_s"] <= p["inicio"] and p["fim"] <= x["fim_s"] for x in pecas)]
    trechos = [t for t in candidatas.trechos_de_fala(livres) if len(t) >= PALAVRAS_SOLTAS]
    return [peca_de(sessao, "", {"inicio": t[0]["inicio"], "fim": t[-1]["fim"], "texto_transcrito": " ".join(p["palavra"] for p in t)}, palavras) for t in trechos]


def pecas_da_cena(frases, sessoes):
    por_frase = {f["id"]: [] for f in frases} | {SOLTA: []}
    for sessao, palavras in sessoes.items():
        with limiares_baixos():
            achadas = candidatas.encontrar(frases, palavras)["cenas"]
        for achada in achadas:
            por_frase[achada["id"]] += [peca_de(sessao, achada["frase"], t, palavras) for t in achada["tentativas"]]
        das_frases = [p for f in por_frase.values() for p in f if p["sessao"] == sessao]
        por_frase[SOLTA] += soltas(sessao, palavras, das_frases)
    return [{"id": f["id"], "frase": f["frase"], "pecas": por_frase[f["id"]]} for f in frases + [{"id": SOLTA, "frase": ""}]]


def gerar(cena, nomes, transcricoes, kit=KIT):
    sessoes = {n: palavras_da_sessao(os.path.join(transcricoes, f"{n}.json")) for n in nomes}
    return {"cena": cena, "frases": pecas_da_cena(frases_do_kit(cena, kit), sessoes)}


def main(argv=None):
    leitor = argparse.ArgumentParser(description="peças de cada frase da cena em cada sessão, sem descartar nenhuma")
    leitor.add_argument("--cena", type=int, required=True)
    leitor.add_argument("--sessoes", nargs="+", required=True)
    leitor.add_argument("--transcricoes", required=True)
    leitor.add_argument("--saida", required=True)
    opcoes = leitor.parse_args(argv)
    resultado = gerar(opcoes.cena, opcoes.sessoes, opcoes.transcricoes)
    candidatas.escrever(resultado, opcoes.saida)
    sys.stdout.write(f"cena {opcoes.cena}: {sum(len(f['pecas']) for f in resultado['frases'])} peças em {len(resultado['frases'])} frases\n")


if __name__ == "__main__":
    main()
