import json
import os
import sys
from datetime import datetime

ARQUIVO = "registro.jsonl"
LIMITE = 2
USO = "python -m scripts.video.rodadas"


def e_inteiro(valor):
    return isinstance(valor, int) and not isinstance(valor, bool)


def instante(valor):
    try:
        quando = datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None
    return quando if quando.tzinfo else None


def erros_da_rodada(linha):
    erros = []
    if not e_inteiro(linha.get("rodada")) or linha["rodada"] < 1:
        erros.append("rodada: número inteiro a partir de 1")
    if not e_inteiro(linha.get("comentarios")) or linha["comentarios"] < 0:
        erros.append("comentarios: número inteiro, zero ou mais")
    for campo in ("audio", "contexto"):
        if linha.get(campo) is not None and not (isinstance(linha[campo], str) and linha[campo].strip()):
            erros.append(f"{campo}: texto com o caminho ou o resumo de onde a rodada nasceu (o áudio e o contexto que o dono deu)")
    saiu, respondeu = instante(linha.get("saiu")), instante(linha.get("respondeu"))
    for campo, valor in (("saiu", saiu), ("respondeu", respondeu)):
        if valor is None:
            erros.append(f"{campo}: data ISO 8601 com fuso (a hora em que a página saiu e a hora da resposta do dono)")
    if saiu and respondeu and respondeu < saiu:
        erros.append("respondeu: o dono não responde antes de a página sair")
    return erros


def linhas_do_arquivo(caminho):
    if not os.path.exists(caminho):
        return []
    with open(caminho, encoding="utf-8") as arquivo:
        return [json.loads(linha) for linha in arquivo if linha.strip()]


def rodadas_da_parte(linhas, serie, parte):
    return [x for x in linhas if x.get("tipo") == "rodada" and x.get("serie") == serie and x.get("parte") == parte]


def erros_da_sequencia(caminho, linha):
    feitas = rodadas_da_parte(linhas_do_arquivo(caminho), linha.get("serie"), linha.get("parte"))
    rodada = linha.get("rodada")
    if not e_inteiro(rodada):
        return []
    if rodada > LIMITE:
        return [
            f"rodada {rodada}: o roteiro da parte {linha.get('parte')} só tem até {LIMITE} rodadas (o dono pediu em 15/12, D7); "
            "faça a retro da rodada (etapa retro, tipo mudanca) e traga o roteiro de volta nascido do áudio dele"
        ]
    if rodada != len(feitas) + 1:
        return [f"rodada {rodada}: a próxima é a {len(feitas) + 1} (já há {len(feitas)} no registro da parte)"]
    return []


def erros(caminho, linha):
    if linha.get("tipo") != "rodada":
        return []
    return erros_da_rodada(linha) or erros_da_sequencia(caminho, linha)


def minutos(linha):
    saiu, respondeu = instante(linha.get("saiu")), instante(linha.get("respondeu"))
    return round((respondeu - saiu).total_seconds() / 60, 1) if saiu and respondeu else 0.0


def painel(linhas):
    partes = {}
    for linha in linhas:
        if linha.get("tipo") == "rodada":
            partes.setdefault((linha.get("serie"), linha.get("parte")), []).append(linha)
    saida = []
    for (serie, parte), rodadas in sorted(partes.items(), key=lambda par: (str(par[0][0]), par[0][1] or 0)):
        total = sum(minutos(r) for r in rodadas)
        comentarios = sum(r["comentarios"] for r in rodadas)
        saida.append(f"{serie} parte {parte}: {len(rodadas)} de {LIMITE} rodadas, {comentarios} comentários, {total:.0f} min de leitura")
    return saida


def main(argv):
    if len(argv) != 1:
        sys.stderr.write(f"rodadas: diga a pasta da parte ou o registro.jsonl ({USO} <pasta|arquivo>)\n")
        return 2
    caminho = os.path.join(argv[0], ARQUIVO) if os.path.isdir(argv[0]) else argv[0]
    if not os.path.isfile(caminho):
        sys.stderr.write(f"rodadas: {caminho} não existe\n")
        return 2
    linhas = painel(linhas_do_arquivo(caminho))
    sys.stdout.write("\n".join(linhas or ["rodadas: nenhuma rodada de roteiro registrada"]) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
