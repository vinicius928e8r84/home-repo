import argparse
import os
import sys

from scripts import pessoal
from scripts.freios import saida_utf8
from scripts.video import (
    regras,
    roteiro_cenas,
    roteiro_exemplo,
    roteiro_mapa,
    roteiro_passos,
    roteiro_quem,
    roteiro_repete,
    roteiro_sintaxe,
    roteiro_termos,
)

USO = """Confere o roteiro de uma parte: termo explicado antes do uso, explicação que não se repete e um vídeo só.

  python -m scripts.video roteiro roteiro/parte-2.json --termos roteiro/termos.json

O glossário (--termos; padrão: parte-N-termos.json ou termos.json ao lado do roteiro) é {"termos": [{"termo": "callers", "formas": ["caller"], "definicao": "a frase do roteiro que o define"}]}.
A definição é a frase exata do roteiro; "ja_explicado": true marca o termo que um trecho anterior do vídeo já explicou.
O fecho da parte (cena marcada "fecho": true, ou de nome que começa com Recap) fica fora da conta de repetição.

Uma acusação de trava experimental (passo-novo-por-ponto, exemplo-concreto) sai em "experimental: reprovaria" e não muda o código de saída.

Sai com 0 sem nenhuma acusação e com 1 quando há alguma."""


TRAVAS = {"passo-novo": "passo-novo-por-ponto"}


def conferir(cenas, entradas, passos=(), passo=None):
    achados = roteiro_termos.conferir(cenas, entradas) + roteiro_repete.repetidos(cenas) + roteiro_repete.falas_em_partes(cenas)
    achados += roteiro_mapa.conferir(cenas, passos, passo)
    if roteiro_sintaxe.disponivel():
        achados += roteiro_quem.quem_faz(cenas) + roteiro_exemplo.exemplos(cenas)
    return achados + roteiro_passos.novos_por_ponto(cenas, entradas)


def separar(cenas, entradas, passos=(), passo=None):
    achados = conferir(cenas, entradas, passos, passo)
    experimental = [regras.experimental(TRAVAS.get(a.regra, a.regra)) for a in achados]
    return [a for a, e in zip(achados, experimental) if not e], [a for a, e in zip(achados, experimental) if e]


def glossario_ao_lado(roteiro):
    pasta, nome = os.path.split(os.path.abspath(roteiro))
    proprio = os.path.join(pasta, os.path.splitext(nome)[0] + "-termos.json")
    return proprio if os.path.exists(proprio) else os.path.join(pasta, "termos.json")


def glossario(argumentos):
    caminho = argumentos.termos or glossario_ao_lado(argumentos.roteiro)
    return roteiro_termos.ler_glossario(caminho) if argumentos.termos or os.path.exists(caminho) else []


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="roteiro", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("roteiro", help="roteiro/parte-N.json (cenas, falas) ou mapa_fala.json")
    analisador.add_argument("--termos", help="glossário da parte (termos.json)")
    analisador.add_argument("--mapa", help="o mapa dos passos da série (padrão: o mapa da série, na pasta pessoal)")
    analisador.add_argument("--passo", type=int, help="o passo do mapa que a cena fecha, quando ela não diz 'step N'")
    argumentos = analisador.parse_args(argv)
    try:
        mapa = argumentos.mapa or roteiro_mapa.mapa_padrao()
    except pessoal.Falta as erro:
        sys.stderr.write(f"{erro}\nPara outro tema, passe --mapa.\n")
        return 2
    cenas = roteiro_cenas.ler(argumentos.roteiro)
    entradas = glossario(argumentos)
    achados, experimentais = separar(cenas, entradas, roteiro_mapa.ler_passos(mapa), argumentos.passo)
    sys.stdout.write(f"{len(roteiro_cenas.frases_de(cenas))} frases; {len(entradas)} termos no glossário; ACUSAÇÕES: {len(achados)}\n")
    sys.stdout.write("".join(f"  {a.onde}: [{a.regra}] {a.detalhe}\n" for a in achados))
    if experimentais:
        sys.stdout.write(f"experimental: reprovaria: {len(experimentais)} acusações (não mudam o código de saída)\n")
        sys.stdout.write("".join(f"  {a.onde}: [{a.regra}] {a.detalhe}\n" for a in experimentais))
    if not roteiro_sintaxe.disponivel():
        sys.stdout.write("spaCy ou en_core_web_sm ausente: quem-faz e exemplo-concreto não rodaram (pip install -r scripts/video/requirements-montar.txt)\n")
    if not argumentos.mapa:
        sys.stdout.write(f"sem --mapa: usando o mapa da série de código, {mapa} (para outro tema, passe --mapa)\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
