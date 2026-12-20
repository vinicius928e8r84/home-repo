import os
import sys
from datetime import datetime

from scripts.video import sessoes
from scripts.video.candidatas_entrada import ler_roteiro
from scripts.video.transcricao import ErroDeTranscricao


def adicionar(comandos):
    p = comandos.add_parser("inventario-pc", help="lista as sessões do OBS no PC, copia as que faltam na VPS e diz quais cenas do roteiro têm gravação")
    p.add_argument("roteiro", help="o roteiro da parte (roteiro/parte-N.json) ou o mapa_fala.json")
    p.add_argument("--desde", help="AAAA-MM-DD: a primeira data de sessão a conferir (padrão: o dia da última mudança do roteiro)")
    p.add_argument("--cenas", help="só estas cenas da parte, por exemplo 9-12 ou 9,11 (padrão: todas)")
    p.add_argument("--dados", default=sessoes.RAIZ_DOS_DADOS, help="pasta com as gravacao-*/ da VPS")
    p.add_argument("--saida", required=True, help="grava o inventário neste arquivo JSON")
    p.add_argument("--sem-copiar", action="store_true", help="não copia do PC: pasta que falta na VPS vira erro")


def adicionar_trava(candidatas):
    candidatas.add_argument("--inventario", help="o inventario.json de inventario-pc: sem um em dia, candidatas não começa")
    candidatas.add_argument("--sem-inventario", action="store_true", help="começa sem conferir se todas as gravações do PC estão na VPS")


def ler_cenas(texto):
    if not texto:
        return None
    cenas = set()
    for pedaco in texto.split(","):
        inicio, _, fim = pedaco.partition("-")
        cenas.update(range(int(inicio), int(fim or inicio) + 1))
    return cenas


def comando(args, escrever):
    if not os.path.isfile(args.roteiro):
        escrever(f"o arquivo {args.roteiro} não existe", sys.stderr)
        return 2
    desde = args.desde or datetime.fromtimestamp(os.path.getmtime(args.roteiro)).strftime("%Y-%m-%d")
    try:
        inv = sessoes.inventariar(args.roteiro, desde, args.dados, args.saida, ler_cenas(args.cenas), not args.sem_copiar)
    except (sessoes.ErroDeInventario, ErroDeTranscricao, ValueError) as erro:
        escrever(str(erro), sys.stderr)
        return 2
    sessoes.escrever(inv, args.saida)
    escrever(sessoes.resumo(inv), sys.stdout)
    return 0 if inv["ok"] else 1


def recusa(args, roteiro):
    if args.sem_inventario:
        return None
    if not args.inventario:
        return "candidatas precisa do inventário das gravações: passe --inventario <inventario.json> (de inventario-pc) ou --sem-inventario"
    return sessoes.recusa_da_trava(args.inventario, ler_roteiro(roteiro))
