import argparse
import sys
import tempfile

from scripts.fabrica.ensaio import ensaiar
from scripts.fabrica.etiqueta import (
    ETIQUETA, OFICIAL, commit_da_etiqueta, commit_inteiro, exigir_avanco, exigir_checks, exigir_main, mover, proteger_etiquetas,
)
from scripts.fabrica.ligar import ligar
from scripts.fabrica.ligar_agente import ensaiar_agente
from scripts.freios import saida_utf8
from scripts.freios.de_fora import ler_lista
from scripts.freios.instalar import Falha

USO = """A fábrica do home-repo nos outros repositórios.

  ligar <dono/repo>   põe o arquivo de chamada por PR e, depois do merge, protege a main; rodar de novo não muda nada
  ligar <dono/repo> --agente
                      só ensaio: mostra o arquivo que ligaria o agente por etiqueta e o que falta no repo; não muda nada
  ensaio              roda as travas de um commit contra todos os repos de lista.json; não muda nada
  andar               confere os checks do commit, faz o ensaio e só então leva a etiqueta até ele, nunca para trás

Para voltar atrás: desfaça a mudança por PR no home-repo (git revert) e rode andar de novo."""


def ler_argumentos(argv):
    analisador = argparse.ArgumentParser(prog="python -m scripts.fabrica", description=USO,
                                         formatter_class=argparse.RawDescriptionHelpFormatter)
    comandos = analisador.add_subparsers(dest="comando", required=True)
    um = comandos.add_parser("ligar")
    um.add_argument("repo")
    um.add_argument("--simular", action="store_true")
    um.add_argument("--agente", action="store_true", help="ensaia o agente por etiqueta; nunca muda nada")
    um.add_argument("--etiqueta", default=ETIQUETA)
    outro = comandos.add_parser("ensaio")
    outro.add_argument("--commit", default="origin/main")
    anda = comandos.add_parser("andar")
    anda.add_argument("--commit", default="origin/main")
    anda.add_argument("--etiqueta", default=ETIQUETA)
    return analisador.parse_args(argv)


def ensaio_passa(commit):
    with tempfile.TemporaryDirectory(prefix="fabrica-") as pasta:
        return ensaiar(commit, ler_lista()["repos"], pasta)


def andar(etiqueta, commit):
    exigir_main(etiqueta, commit)
    atual = commit_da_etiqueta(etiqueta)
    if atual == commit:
        print(f"em dia: a {etiqueta} já está em {commit[:7]}, nada mudou")
        return 0
    exigir_avanco(etiqueta, commit, atual)
    exigir_checks(commit)
    if not ensaio_passa(commit):
        print(f"✗ ensaio reprovado: a {etiqueta} fica em {(atual or 'lugar nenhum')[:12]}")
        return 1
    if OFICIAL.fullmatch(etiqueta) and proteger_etiquetas():
        print("as etiquetas oficiais agora não podem ser apagadas nem andar para trás")
    mover(etiqueta, commit, atual)
    print(f"a {etiqueta} andou de {(atual or 'nada')[:7]} para {commit[:7]}")
    return 0


def main(argv=None):
    args = ler_argumentos(argv)
    try:
        if args.comando == "ligar" and args.agente:
            ensaiar_agente(args.repo, args.etiqueta, sys.stdout)
            return 0
        if args.comando == "ligar":
            ligar(args.repo, args.etiqueta, args.simular)
            return 0
        commit = commit_inteiro(args.commit)
        if args.comando == "andar":
            return andar(args.etiqueta, commit)
        return 0 if ensaio_passa(commit) else 1
    except Falha as erro:
        print(f"✗ {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    saida_utf8.configurar()
    sys.exit(main())
