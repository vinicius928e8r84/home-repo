import argparse
import os
import sys
from pathlib import Path

from scripts.aprender import atualizada
from scripts.freios import saida_utf8
from scripts.video.escrita import conferencia, leitura, quatro_us, tabela

AJUDA = "avisa, frase por frase, onde um roteiro, post ou página foge das regras de escrita do dono (não barra)"
USO = AJUDA + """

Lê roteiro ou mapa de fala (.json), Markdown, texto e HTML, em inglês ou português. Cada aviso traz a frase, a regra, o porquê e uma versão melhor.
As regras moram em scripts/video/escrita/tabela.py. A exceção fica na própria linha, com o motivo:
  <!-- escrita-ok curta: é citação -->        no Markdown, no texto e no HTML
  "escrita_ok": ["curta: é citação"]          no ponto do roteiro em .json
Os 4 U's são juízo de IA e ficam desligados. "--quatro-us COMANDO" liga: o comando recebe o pedido na entrada padrão e devolve JSON. No CI ele é recusado.
A última linha diz se a voz do dono foi atualizada hoje; "voz-hoje" mostra só isso.
Sai com 0 mesmo com avisos; com 2 quando não consegue ler o arquivo ou julgar os 4 U's."""


def construir_parser():
    parser = argparse.ArgumentParser(prog="python -m scripts.video escrita", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("arquivo", help="o texto: .json, .md, .txt ou .html")
    parser.add_argument("--tipo", required=True, choices=conferencia.TIPOS)
    parser.add_argument("--idioma", choices=("en", "pt"), help="padrão: descobre pelo texto")
    parser.add_argument("--todas", action="store_true", help="liga também as regras desligadas por aviso falso")
    parser.add_argument("--quatro-us", metavar="COMANDO", help="liga o juízo dos 4 U's por este comando de IA (pode custar dinheiro)")
    parser.add_argument("--fonte", help="arquivo com os fatos que a troca dos 4 U's pode usar, além do próprio texto")
    return parser


def juizo(args, frases):
    if os.environ.get("CI"):
        raise quatro_us.ErroDoJuizo("os 4 U's não rodam no CI")
    fonte = Path(args.fonte).read_text(encoding="utf-8") if args.fonte else ""
    return quatro_us.perguntar(args.quatro_us, "\n".join(f.texto for f in frases), fonte)


def voz_de_hoje():
    try:
        return atualizada.conferir()[1]
    except (OSError, ValueError, KeyError, AttributeError) as erro:
        return f"Voz: não deu para ler a data da última atualização ({type(erro).__name__})."


def main(argv):
    saida_utf8.configurar()
    args = construir_parser().parse_args(argv)
    try:
        frases = leitura.ler(args.arquivo, args.tipo)
        avisos = juizo(args, frases) if args.quatro_us else []
    except (OSError, ValueError, quatro_us.ErroDoJuizo) as erro:
        sys.stderr.write(f"escrita: {args.arquivo}: {erro}\n")
        return 2
    resultado = conferencia.conferir(frases, args.idioma, tabela.do_tipo(args.tipo), todas=args.todas)
    sys.stdout.write("\n".join(conferencia.linhas(resultado._replace(avisos=resultado.avisos + avisos)) + [voz_de_hoje()]) + "\n")
    return 0
