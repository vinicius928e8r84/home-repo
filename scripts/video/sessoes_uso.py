import os
import sys

from scripts.video import sessoes
from scripts.video.candidatas_entrada import ler_roteiro
from scripts.video.transcricao import ErroDeTranscricao


def adicionar(comandos):
    p = comandos.add_parser("inventario-pc", help="lista as sessões do OBS no PC, copia as que faltam na VPS e diz quais cenas do roteiro têm gravação")
    p.add_argument("roteiro", help="o roteiro da parte (roteiro/parte-N.json) ou o mapa_fala.json")
    p.add_argument("--desde", required=True, help="AAAA-MM-DD: a primeira data de sessão a conferir (a do kit da parte)")
    p.add_argument("--cenas", help="só as cenas de A a B, por exemplo 9-12 (padrão: todas)")
    p.add_argument("--dados", default=sessoes.RAIZ_DOS_DADOS, help="pasta com as gravacao-*/ da VPS")
    p.add_argument("--saida", required=True, help="grava o inventário neste arquivo JSON")
    p.add_argument("--sem-copiar", action="store_true", help="não copia do PC: pasta que falta na VPS vira erro")


def adicionar_trava(candidatas):
    candidatas.add_argument("--inventario", help="o inventario.json de inventario-pc: sem um em dia, candidatas não começa")
    candidatas.add_argument("--sem-inventario", action="store_true", help="começa sem conferir se todas as gravações do PC estão na VPS")


def comando(args, escrever):
    inicio, _, fim = (args.cenas or "").partition("-")
    try:
        cenas = set(range(int(inicio), int(fim or inicio) + 1)) if args.cenas else None
        inv = sessoes.inventariar(args.roteiro, args.desde, args.dados, args.saida, cenas, not args.sem_copiar)
    except (sessoes.ErroDeInventario, ErroDeTranscricao, ValueError, OSError) as erro:
        escrever(str(erro), sys.stderr)
        return 2
    sessoes.escrever(inv, args.saida)
    escrever(sessoes.resumo(inv), sys.stdout)
    return 1 if inv["cenas_sem_gravacao"] else 0


def recusa(args, roteiro):
    if args.sem_inventario:
        return None
    if not args.inventario:
        return "candidatas precisa do inventário das gravações: passe --inventario <inventario.json> (de inventario-pc) ou --sem-inventario"
    return sessoes.recusa_da_trava(args.inventario, ler_roteiro(roteiro))
