import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from scripts.posts_x.caminho import Duvida, NaoPublicou
from scripts.posts_x.rede_facebook import Facebook
from scripts.posts_x.rede_youtube import YouTube
from scripts.video.publicar import acesso, envio, uso
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import Api, ErroDeEnvio

AJUDA = "a chegada dos acessos: confere só lendo, guarda em 600 e faz o primeiro envio não listado"


def guardar_cliente(escrito, pasta=acesso.PASTA):
    provisorio, dados = Path(pasta) / "chegando", json.loads(escrito)
    try:
        acesso.gravar(provisorio / "cliente.json", dados)
        acesso.cliente(provisorio)
        (provisorio / "cliente.json").replace(Path(pasta) / "cliente.json")
    finally:
        (provisorio / "cliente.json").unlink(missing_ok=True)
        provisorio.rmdir()
    return "cliente do Google guardado; agora rode: python -m scripts.video publicar entrar"


def conferir_youtube(rede):
    problema = rede.acesso(datetime.now(UTC))
    if problema:
        raise NaoPublicou(problema)
    return f"YouTube: o acesso abre o canal certo ({rede.conta})"


def guardar_pagina(escrito, rede):
    destino = Path(rede.segredo)
    chegando = Facebook(destino.with_name("chegando.json"), rede.grafo, rede.subida)
    try:
        acesso.gravar(chegando.segredo, json.loads(escrito))
        aviso = conferir_pagina(chegando)
        chegando.segredo.replace(destino)
    finally:
        chegando.segredo.unlink(missing_ok=True)
    return f"{aviso}; guardado"


def conferir_pagina(rede):
    if str(rede._ler("me", "id").get("id")) != rede.conta:
        raise NaoPublicou("o token não é o da Página: parece o de uma pessoa ou de outra Página")
    aviso = rede.acesso(datetime.now(UTC))
    return f"Facebook: o token abre a Página certa ({rede.conta})" + (f"; {aviso}" if aviso else "")


def subir_nao_listado(rede, video, titulo, texto):
    if not uso.ligado():
        raise NaoPublicou("o envio ao YouTube está desligado (ligado.json); nada foi enviado")
    numero = rede.subir({"titulo": titulo, "partes": [texto]}, Path(video))
    visto = rede._status(numero)["privacyStatus"]
    if visto != pacotes.NAO_LISTADO:
        raise NaoPublicou(f"{envio.LINK}{numero} está {visto}, e devia estar não listado")
    return f"não listado: {envio.LINK}{numero}"


def _youtube():
    return YouTube(Api(acesso.Credencial()))


def _subir(args):
    escrito = json.loads(Path(args.textos).read_text(encoding="utf-8"))[args.corte]
    return subir_nao_listado(_youtube(), args.video, escrito["titulo"], escrito["youtube_descricao"])


def _argumentos():
    parser = argparse.ArgumentParser(prog="python -m scripts.posts_x.chegada", description=AJUDA)
    comandos = parser.add_subparsers(required=True)
    for nome, funcao, ajuda in (
        ("guardar-cliente", lambda _: guardar_cliente(sys.stdin.read()), "lê da entrada padrão o arquivo do cliente do Google"),
        ("conferir-youtube", lambda _: conferir_youtube(_youtube()), "só lê"),
        ("guardar-pagina", lambda _: guardar_pagina(sys.stdin.read(), Facebook()), 'lê {"pagina", "token"} da entrada padrão, confere e guarda'),
        ("conferir-pagina", lambda _: conferir_pagina(Facebook()), "só lê"),
    ):
        comandos.add_parser(nome, help=ajuda).set_defaults(funcao=funcao)
    subir = comandos.add_parser("subir-nao-listado", help="o primeiro envio ao YouTube, que nunca fica público por aqui")
    for nome in ("video", "textos", "corte"):
        subir.add_argument(nome)
    subir.set_defaults(funcao=_subir)
    return parser


def main(argv=None):
    args = _argumentos().parse_args(argv)
    try:
        print(args.funcao(args))
    except json.JSONDecodeError:
        sys.exit("o que chegou não é JSON; nada foi guardado")
    except (NaoPublicou, Duvida, ErroDeEnvio, OSError) as erro:
        sys.exit(str(erro))


if __name__ == "__main__":
    main()
