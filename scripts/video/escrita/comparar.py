import argparse
import json
import os
import sys
from pathlib import Path
from typing import NamedTuple

from scripts.freios import saida_utf8
from scripts.video.escrita import leitura, neon, revisor

RAIZ = Path(__file__).resolve().parents[3]
PLANTADOS = Path(__file__).with_name("plantados.json")
MODELOS = (neon.MODELO,)
AJUDA = "compara revisores de copy nas mesmas falas, com erros plantados: acertos, avisos falsos e tempo"


class Nota(NamedTuple):
    acertos: list
    outra_regra: list
    perdidos: list
    falsos: list


def plantar(caso):
    if "texto" in caso:
        return caso["texto"]
    texto = "\n".join(f.texto for f in leitura.ler(RAIZ / caso["arquivo"], "roteiro"))
    for planta in caso["plantas"]:
        if texto.count(planta["fala"]) != 1:
            raise ValueError(f"{caso['arquivo']}: a fala precisa aparecer uma vez: “{planta['fala']}”")
        novo = f"{planta['fala']}\n{planta['erro']}" if planta.get("junta") else planta["erro"]
        texto = texto.replace(planta["fala"], novo)
    return texto


def _mesma(frase, erro):
    return erro in frase or (frase in erro and 2 * len(frase.split()) >= len(erro.split()))


def corrigir(plantas, revisao):
    nao = [revisor.Achado(r.pergunta, r.frase, r.porque, r.melhor) for r in revisao.respostas if r.resposta == "nao"]
    revisao = revisao._replace(achados=[*revisao.achados, *nao])
    acertos, outra, perdidos = [], [], []
    for planta in plantas:
        regras = {a.regra for a in revisao.achados if _mesma(a.frase, planta["erro"])}
        (acertos if planta["regra"] in regras else outra if regras else perdidos).append(planta)
    falsos = [f"[{a.regra}] {a.frase}" for a in {a.frase: a for a in reversed(revisao.achados)}.values() if not any(_mesma(a.frase, p["erro"]) for p in plantas)]
    return Nota(acertos, outra, perdidos, falsos + revisao.recusados)


def _nome(caso):
    return caso.get("nome") or caso["arquivo"]


def _dos_dois_lados(texto, modelo, material):
    copy, funcao = (revisor.revisar(lado, texto, modelo, material) for lado in revisor.LADOS[1:])
    return revisor.Revisao(*(a + b for a, b in zip(copy, funcao, strict=True)))


def comparar(casos, modelos, material, vezes):
    for modelo in modelos:
        for vez in range(1, vezes + 1):
            for caso in casos:
                revisao = _dos_dois_lados(plantar(caso), modelo, material._replace(tipo=caso.get("tipo", "roteiro")))
                nota = corrigir(caso["plantas"], revisao)
                yield {
                    "modelo": modelo, "vez": vez, "arquivo": _nome(caso), "segundos": round(revisao.segundos, 1), "plantados": len(caso["plantas"]),
                    "acertos": [p["regra"] for p in nota.acertos], "outra_regra": [p["regra"] for p in nota.outra_regra],
                    "perdidos": [f"[{p['regra']}] {p['erro']}" for p in nota.perdidos], "falsos": nota.falsos,
                }


def tabela(rodadas):
    saida = ["| Revisor | Acertos | Frase certa, outra regra | Avisos falsos | Tempo total | Por texto |", "|---|---|---|---|---|---|"]
    for modelo in dict.fromkeys(r["modelo"] for r in rodadas):
        suas = [r for r in rodadas if r["modelo"] == modelo]
        soma = {c: sum(len(r[c]) for r in suas) for c in ("acertos", "outra_regra", "falsos")}
        tempo = sum(r["segundos"] for r in suas)
        saida.append(f"| {modelo} | {soma['acertos']} de {sum(r['plantados'] for r in suas)} | {soma['outra_regra']} | {soma['falsos']} | {tempo:.0f} s | {tempo / len(suas):.0f} s |")
    for r in rodadas:
        saida += [f"perdeu ({r['modelo']}, {Path(r['arquivo']).name}): {p}" for p in r["perdidos"]]
        saida += [f"falso? ({r['modelo']}, {Path(r['arquivo']).name}): {f}" for f in r["falsos"]]
    return saida


def gravar(caminho, rodadas):
    parcial = caminho.with_name(f"{caminho.name}.{os.getpid()}.parcial")
    parcial.write_text(json.dumps(rodadas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(parcial, caminho)


def main(argv):
    saida_utf8.configurar()
    parser = argparse.ArgumentParser(prog="python -m scripts.video comparar-revisores", description=AJUDA + ". Usa só as assinaturas ligadas; nenhuma API paga.")
    parser.add_argument("--modelo", action="append", help=f"repita para cada revisor (padrão: {' e '.join(MODELOS)})")
    parser.add_argument("--persona", help=f"arquivo da persona; padrão: a chave {revisor.CHAVE_DA_PERSONA} da pasta pessoal")
    parser.add_argument("--falas", help=f"arquivo com falas reais dele; padrão: a chave {revisor.CHAVE_DAS_FALAS} da pasta pessoal")
    parser.add_argument("--banco", default=str(PLANTADOS), help="JSON com os textos e os erros marcados (padrão: o do repositório)")
    parser.add_argument("--vezes", type=int, default=1, help="rodadas por revisor (padrão: 1)")
    parser.add_argument("--saida", help="grava cada rodada neste .json")
    args = parser.parse_args(argv)
    destino = Path(args.saida) if args.saida else None
    if destino and not destino.parent.is_dir():
        sys.stderr.write(f"comparar-revisores: a pasta de --saida não existe: {destino.parent}\n")
        return 2
    rodadas, codigo = [], 0
    (persona, da_persona), (falas, das_falas) = revisor.ler_persona(args.persona), revisor.ler_falas(args.falas)
    sys.stdout.write(f"{da_persona}\n{das_falas}\n")
    try:
        casos = json.loads(Path(args.banco).read_text(encoding="utf-8"))
        for rodada in comparar(casos, args.modelo or MODELOS, revisor.Material("roteiro", persona, falas), args.vezes):
            rodadas.append(rodada)
            if destino:
                gravar(destino, rodadas)
    except (OSError, ValueError, revisor.ErroDoRevisor) as erro:
        sys.stderr.write(f"comparar-revisores: {erro}\n")
        codigo = 2
    if rodadas:
        sys.stdout.write("\n".join(tabela(rodadas)) + "\n")
    return codigo
