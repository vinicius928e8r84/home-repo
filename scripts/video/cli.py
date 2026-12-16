import argparse
import json
import os
import sys

from scripts.video import inventario, registro, voz
from scripts.video.montar.uso import COMANDOS as COMANDOS_DE_MONTAR
from scripts.video.montar.uso import USO as USO_DE_MONTAR

USO = "python -m scripts.video"


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Ferramenta do processo de vídeo (docs/video/processo.md)")
    comandos = parser.add_subparsers(dest="comando", required=True)
    reg = comandos.add_parser("registrar", help="grava uma linha no registro.jsonl da parte, depois de validá-la")
    reg.add_argument("parte", help="pasta da parte: video-dados/<serie>/parte-<n>")
    reg.add_argument("--etapa", required=True)
    reg.add_argument("--tipo", required=True)
    reg.add_argument("--quem", required=True)
    reg.add_argument("--json", default="{}", help="os outros campos da linha, em JSON; '-' lê da entrada padrão")
    reg.add_argument("--serie", help="quando a pasta não se chama parte-<n> dentro da série")
    reg.add_argument("--parte-n", type=int, help="o número da parte, quando a pasta não se chama parte-<n>")
    inv = comandos.add_parser("inventario", help="lista os originais sf-v3 (1920x1080) de uma pasta de gravação, com duração, resolução e sha256")
    inv.add_argument("pasta", help="pasta da gravação: uma subpasta por sessão")
    inv.add_argument("--saida", help="grava o inventário neste arquivo (originais.json da parte)")
    inv.add_argument("--copia", help="pasta onde está a cópia; confere tamanho e sha256 de cada arquivo")
    mon = comandos.add_parser("montar", help="monta uma parte do vídeo a partir da lista de cortes", description=USO_DE_MONTAR,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    mon.add_argument("parte", help="lista de cortes da parte (JSON), por exemplo partes/parte-1.json")
    mon.add_argument("etapa", choices=COMANDOS_DE_MONTAR, metavar="comando")
    mon.add_argument("extras", nargs="*", help="amostra: A B (segundos da saída); folha: [arquivo] [passo]")
    mon.add_argument("--raiz", default=".", help="pasta de trabalho com partes/, trabalho/ e folhas/ (padrão: a atual)")
    mon.add_argument("--padrao", default=None, help="JSON com valores que trocam os do padrao.json (só as chaves a trocar)")
    mon.add_argument("--seguir", action="store_true", help="monta mesmo com violação das regras do dono")
    comandos.add_parser("voz", help="confere o roteiro e o mapa de fala da parte (voz --help)", add_help=False)
    return parser


def escrever(texto, destino):
    destino.write(texto + "\n")


def comando_registrar(args):
    try:
        bruto = sys.stdin.read() if args.json == "-" else args.json
        dados = json.loads(bruto)
    except json.JSONDecodeError as erro:
        escrever(f"--json não é JSON: {erro}", sys.stderr)
        return 2
    identidade = {"etapa": args.etapa, "tipo": args.tipo, "quem": args.quem}
    linha = registro.montar(args.parte, identidade, dados if isinstance(dados, dict) else {})
    if args.serie:
        linha["serie"] = args.serie
    if args.parte_n:
        linha["parte"] = args.parte_n
    erros = registro.anexar(args.parte, linha) if isinstance(dados, dict) else ["--json precisa ser um objeto"]
    for erro in erros:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    if not erros:
        escrever(json.dumps(linha, ensure_ascii=False), sys.stdout)
    return 1 if erros else 0


def comando_inventario(args):
    if not os.path.isdir(args.pasta):
        escrever(f"a pasta {args.pasta} não existe", sys.stderr)
        return 2
    resultado = inventario.inventariar(args.pasta, args.copia)
    if args.saida:
        inventario.escrever(resultado, args.saida)
    escrever(inventario.resumo(resultado), sys.stdout)
    return 1 if inventario.tem_problema(resultado) else 0


def comando_montar(args):
    from scripts.video.montar.base import ErroDeMontagem
    from scripts.video.montar.comando import montar
    try:
        return montar(args.parte, args.etapa, args.extras, {"raiz": args.raiz, "seguir": args.seguir, "padrao": args.padrao})
    except ErroDeMontagem as erro:
        escrever(str(erro), sys.stderr)
        return 1
    except ModuleNotFoundError as erro:
        escrever(f"o montar precisa de numpy, scipy e Pillow (falta {erro.name}); use o Python do ambiente de edição", sys.stderr)
        return 2


COMANDOS = {"registrar": comando_registrar, "inventario": comando_inventario, "montar": comando_montar}


def main(argv):
    os.nice(19)
    if argv[:1] == ["voz"]:
        return voz.main(argv[1:])
    args = construir_parser().parse_args(argv)
    return COMANDOS[args.comando](args)
