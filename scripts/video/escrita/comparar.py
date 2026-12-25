import argparse
import json
import os
import sys
from pathlib import Path
from typing import NamedTuple

from scripts.freios import saida_utf8
from scripts.video.escrita import leitura, revisor

RAIZ = Path(__file__).resolve().parents[3]
PLANTADOS = Path(__file__).with_name("plantados.json")
MODELOS = ("claude-opus-5-6", "claude-fable-5-2")
AJUDA = "compara revisores de copy nas mesmas falas, com erros plantados: acertos, avisos falsos e tempo"


class Nota(NamedTuple):
    acertos: list
    outra_regra: list
    perdidos: list
    falsos: list


def plantar(caso):
    texto = "\n".join(f.texto for f in leitura.ler(RAIZ / caso["arquivo"], "roteiro"))
    for planta in caso["plantas"]:
        if texto.count(planta["fala"]) != 1:
            raise ValueError(f"{caso['arquivo']}: a fala precisa aparecer uma vez: “{planta['fala']}”")
        novo = f"{planta['fala']}\n{planta['erro']}" if planta.get("junta") else planta["erro"]
        texto = texto.replace(planta["fala"], novo)
    return texto


def _mesma(frase, erro):
    return frase in erro or erro in frase


def corrigir(plantas, revisao):
    acertos, outra, perdidos = [], [], []
    for planta in plantas:
        regras = {a.regra for a in revisao.achados if _mesma(a.frase, planta["erro"])}
        (acertos if planta["regra"] in regras else outra if regras else perdidos).append(planta)
    falsos = [f"[{a.regra}] {a.frase}" for a in revisao.achados if not any(_mesma(a.frase, p["erro"]) for p in plantas)]
    return Nota(acertos, outra, perdidos, falsos + revisao.recusados)


def comparar(casos, modelos, persona, vezes):
    for modelo in modelos:
        for vez in range(1, vezes + 1):
            for caso in casos:
                revisao = revisor.revisar(plantar(caso), "roteiro", modelo, persona)
                nota = corrigir(caso["plantas"], revisao)
                yield {
                    "modelo": modelo, "vez": vez, "arquivo": caso["arquivo"], "segundos": round(revisao.segundos, 1), "plantados": len(caso["plantas"]),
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
    parser = argparse.ArgumentParser(prog="python -m scripts.video comparar-revisores", description=AJUDA + ". Usa só a assinatura ligada no claude; nenhuma API paga.")
    parser.add_argument("--modelo", action="append", help=f"repita para cada revisor (padrão: {' e '.join(MODELOS)})")
    parser.add_argument("--persona", help=f"arquivo da persona; padrão: a chave {revisor.CHAVE_DA_PERSONA} da pasta pessoal")
    parser.add_argument("--vezes", type=int, default=1, help="rodadas por revisor (padrão: 1)")
    parser.add_argument("--saida", help="grava cada rodada neste .json")
    args = parser.parse_args(argv)
    destino = Path(args.saida) if args.saida else None
    if destino and not destino.parent.is_dir():
        sys.stderr.write(f"comparar-revisores: a pasta de --saida não existe: {destino.parent}\n")
        return 2
    rodadas, codigo = [], 0
    persona, aviso = revisor.ler_persona(args.persona)
    sys.stdout.write(aviso + "\n")
    try:
        casos = json.loads(PLANTADOS.read_text(encoding="utf-8"))
        for rodada in comparar(casos, args.modelo or MODELOS, persona, args.vezes):
            rodadas.append(rodada)
            if destino:
                gravar(destino, rodadas)
    except (OSError, ValueError, revisor.ErroDoRevisor) as erro:
        sys.stderr.write(f"comparar-revisores: {erro}\n")
        codigo = 2
    if rodadas:
        sys.stdout.write("\n".join(tabela(rodadas)) + "\n")
    return codigo
