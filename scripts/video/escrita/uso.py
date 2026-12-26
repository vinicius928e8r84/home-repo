import argparse
import os
import sys

from scripts.aprender import atualizada
from scripts.freios import saida_utf8
from scripts.video.escrita import conferencia, leitura, memoria, neon, revisor, tabela

AJUDA = "avisa, frase por frase, onde um roteiro, post ou página foge das regras de escrita do dono: o código e o revisor Neon, num comando só (não barra)"
USO = AJUDA + """

Lê roteiro ou mapa de fala (.json), Markdown, texto e HTML, em inglês ou português. Cada aviso traz a frase, a regra, o porquê e uma versão melhor.
Primeiro sai o que o código pega; as regras dele moram em scripts/video/escrita/tabela.py. Depois o Neon revisa em sessões limpas: a spec, a voz com os padrões de copy, e a função de cada frase com os 4 U's. No CI o Neon não roda.
A exceção do código fica na própria linha, com o motivo:
  <!-- escrita-ok curta: é citação -->        no Markdown, no texto e no HTML
  "escrita_ok": ["curta: é citação"]          no ponto do roteiro em .json
A última linha diz se a voz do dono foi atualizada hoje; "voz-hoje" mostra só isso.
Em post, dois “não” no lado volta fazem o comando sair com 1: o texto volta para quem escreveu e não chega ao dono.
Sai com 0 mesmo com os outros avisos; com 2 quando não consegue ler um arquivo ou quando uma parte da revisão não terminou."""


def construir_parser():
    parser = argparse.ArgumentParser(prog="python -m scripts.video escrita", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("arquivo", help="o texto: .json, .md, .txt ou .html")
    parser.add_argument("--tipo", required=True, choices=conferencia.TIPOS)
    parser.add_argument("--idioma", choices=("en", "pt"), help="padrão: descobre pelo texto")
    parser.add_argument("--todas", action="store_true", help="liga também as regras desligadas, por aviso falso ou porque o dono liberou")
    parser.add_argument("--so-codigo", action="store_true", help="só o código, sem chamar o Neon")
    parser.add_argument("--spec", help="o que o texto promete, precisa ter e não pode; modelo em docs/video/revisor/spec-modelo.md")
    parser.add_argument("--antes", help="o roteiro .md que ele já leu; o lado conteudo só avisa nas cenas que mudaram desde ele")
    parser.add_argument("--persona", help=f"arquivo da persona; padrão: a chave {revisor.CHAVE_DA_PERSONA} da pasta pessoal")
    parser.add_argument("--falas", help=f"arquivo com falas reais dele; padrão: a chave {revisor.CHAVE_DAS_FALAS} da pasta pessoal")
    parser.add_argument("--revisoes", help=f"arquivo ou pasta .json com as notas e as frases aprovadas dele; padrão: a chave {memoria.CHAVE} da pasta pessoal")
    parser.add_argument("--modelo", default=neon.MODELO, help="quem revisa, sempre em sessão nova (padrão: %(default)s)")
    return parser


def voz_de_hoje():
    try:
        return atualizada.conferir()[1]
    except (OSError, ValueError, KeyError, AttributeError) as erro:
        return f"Voz: não deu para ler a data da última atualização ({type(erro).__name__})."


def lembrar(args):
    try:
        return (*memoria.carregar(args.revisoes, args.spec), True)
    except memoria.ErroDaMemoria as erro:
        sys.stderr.write(f"escrita: {erro}\n")
        return memoria.Memoria(), memoria.SEM_REVISOES, False


def revisao_do_neon(args, frases, lembrada, pedidos):
    if args.so_codigo or os.environ.get("CI") or not (frases or pedidos):
        motivo = "pedido só o código" if args.so_codigo else "não roda no CI" if frases or pedidos else "o texto não tem frase"
        sys.stdout.write(f"revisor: não rodou ({motivo})\n")
        return True, []
    try:
        return revisor.rodar(frases, args, lembrada, pedidos)
    except revisor.ErroDoRevisor as erro:
        sys.stderr.write(f"escrita: {erro}\n")
        return False, []


def main(argv):
    saida_utf8.configurar()
    args = construir_parser().parse_args(argv)
    try:
        frases, pedidos = leitura.ler(args.arquivo, args.tipo), leitura.ler_pedidos(args.arquivo, args.tipo)
    except (OSError, ValueError) as erro:
        sys.stderr.write(f"escrita: {args.arquivo}: {erro}\n")
        return 2
    lembrada, resumo, lembrou = lembrar(args)
    regras = memoria.ligar(tabela.do_tipo(args.tipo), lembrada)
    sys.stdout.write("\n".join([*conferencia.linhas(conferencia.conferir(frases, args.idioma, regras, todas=args.todas)), resumo]) + "\n")
    if pedidos:
        sys.stdout.write("\n".join(conferencia.linhas(conferencia.conferir(pedidos, args.idioma, tabela.DO_PEDIDO), "pedidos ao agente")) + "\n")
    revisada, volta = revisao_do_neon(args, frases, lembrada, pedidos)
    inteira = revisada and lembrou
    sys.stdout.write(f"VOLTA: não leve ao dono; refaça e rode de novo ({', '.join(volta)})\n" if volta else "")
    sys.stdout.write(("" if inteira else "revisão incompleta: uma parte não terminou; o motivo está acima\n") + voz_de_hoje() + "\n")
    return 2 if not inteira else int(bool(volta))
