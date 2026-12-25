import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import agenda, agente, api, conta, conferir, fila, mao, publicar, sininho, site

CREW = mao.CREW


def avisar(mensagem):
    print(mensagem)
    comando = [sys.executable, str(CREW), "tell", "chief", mensagem]
    try:
        return subprocess.run(comando, capture_output=True, timeout=120, check=False).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def _na_fila(acao):
    with guarda.tranca(fila.PASTA):
        estado = fila.ler(fila.PASTA)
        try:
            resposta = acao(estado, datetime.now().astimezone(fila.fuso()))
        except ValueError as erro:
            sys.exit(str(erro))
        fila.gravar(estado, fila.PASTA)
    return resposta


def _incluir(args):
    pedidos = json.loads(Path(args.arquivo).read_text(encoding="utf-8"))
    for post in _na_fila(lambda estado, agora: [fila.incluir(estado, p, fila.PASTA, agora) for p in pedidos]):
        print(f"{post['id']}: rascunho, {post['quando'][:16]}")


def _votos(args):
    votos = Path(args.arquivo).read_text(encoding="utf-8")
    for aviso in _na_fila(lambda estado, agora: fila.aplicar_votos(estado, votos, fila.PASTA, agora)):
        print(aviso)


def _liberar_link(args):
    _na_fila(lambda estado, _: fila.liberar_link(estado, args.id, fila.PASTA))
    print(f"{args.id}: link liberado para o texto de agora")


def _desfazer(args):
    print(f"{args.id}: {_na_fila(lambda estado, _: fila.desfazer(estado, args.id))}")


def _caminho(args):
    _na_fila(lambda estado, _: fila.escolher_caminho(estado, args.nome, args.id))
    print(f"{args.id or 'padrão'}: {args.nome}")


def _retomar(args):
    def retomar(estado, agora):
        rodada = publicar.Rodada(estado, fila.PASTA, agora, {"api": api.Api()})
        return publicar.retomar(rodada, args.id, args.ja_saiu)

    print(_na_fila(retomar))


def _estado(_):
    estado = fila.ler(fila.PASTA)
    for post in fila.com(estado, *{p["estado"] for p in estado["posts"]}):
        marca = f"({fila.MARCA})" if post.get("origem") == fila.PRIVADA else ""
        resto = f"{marca} {' '.join(post.get('links', []))}".strip()
        print(f"{fila.nome_do_pedido(post)} {post['quando'][:16]} {post['estado']} {publicar.caminho_de(estado, post)} {resto}".rstrip())


def _conferir_o_que_saiu():
    try:
        return conferir.pendentes(fila.PASTA)
    except Exception as erro:
        return [f"não consegui conferir o que saiu no X ({type(erro).__name__})"]


def _publicar(_):
    try:
        avisos = publicar.rodar() + _conferir_o_que_saiu()
    except Exception as erro:
        avisar(f"o publicador do X quebrou ({type(erro).__name__}): nada foi repetido, veja o journal")
        raise
    arquivo = fila.PASTA / "avisos-pendentes.json"
    pendentes = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else []
    falharam = [aviso for aviso in pendentes + avisos if not avisar(aviso)]
    if falharam or pendentes:
        guarda.trocar(arquivo, json.dumps(falharam, ensure_ascii=False))


def _parar(_):
    guarda.trocar(fila.PASTA / "PARAR", "")
    print(f"tudo parado; para voltar, apague {fila.PASTA / 'PARAR'}")


def _entrar_no_site(_):
    site.entrar_a_mao()
    print(f"perfil guardado em {site.PERFIL}; o caminho do site só liga com o arquivo {site.LIGADO}")


def _sininho(_):
    sininho.rodar()
    sininho.entregar_avisos(avisar)
    sininho.entregar_parada(avisar)


def _agente(args):
    ficha, dados = args.ficha, args.dados
    passos = {"pegar": lambda: agente.pegar(fila.PASTA), "clicar": lambda: agente.clicar(fila.PASTA, ficha, int(dados[0]))}
    passos["saiu"] = lambda: agente.saiu(fila.PASTA, ficha, (int(dados[0]), dados[1]))
    passos["desisti"] = lambda: agente.desisti(fila.PASTA, ficha, " ".join(dados))
    resposta = passos[args.passo]()
    avisos = resposta.pop("avisos")
    print(json.dumps(resposta, ensure_ascii=False), flush=True)
    for aviso in avisos:
        mao.avisar(aviso)


def _entrar(args):
    sys.exit(conta.conectar(args.volta, args.porta, args.minutos))


def _argumentos():
    parser = argparse.ArgumentParser(prog="python -m scripts.posts_x")
    comandos = parser.add_subparsers(required=True)

    def comando(nome, funcao, *campos):
        novo = comandos.add_parser(nome)
        novo.set_defaults(funcao=funcao)
        for campo, opcoes in campos:
            novo.add_argument(campo, **opcoes)

    comando("incluir", _incluir, ("arquivo", {"help": "JSON: lista de {partes, origem, anexo, peca, quando}"}))
    comando("votos", _votos, ("arquivo", {}))
    comando("liberar-link", _liberar_link, ("id", {}))
    comando("desfazer", _desfazer, ("id", {}))
    comando("caminho", _caminho, ("nome", {"choices": fila.CAMINHOS}), ("id", {"nargs": "?"}))
    comando("retomar", _retomar, ("id", {}), ("--ja-saiu", {"help": "id no X, se a parte em dúvida saiu"}))
    comando("estado", _estado)
    comando("publicar", _publicar)
    comando("parar", _parar)
    comando("agendar", lambda _: print(agenda.instalar()))
    comando("sininho", _sininho)
    comando("sininho-estado", lambda _: print(sininho.resumo()))
    comando("agendar-sininho", lambda _: print(agenda.instalar_sininho()))
    porta = ("--porta", {"type": int, "default": 4397})
    minutos = ("--minutos", {"type": int, "default": 60})
    comando("entrar-site", _entrar_no_site)
    passo = ("passo", {"choices": ("pegar", "clicar", "saiu", "desisti")})
    comando("agente", _agente, passo, ("ficha", {"nargs": "?"}), ("dados", {"nargs": "*"}))
    comando("entrar", _entrar, ("--volta", {"required": True, "help": "endereço https cadastrado no X"}), porta, minutos)
    return parser


def main(argv=None):
    args = _argumentos().parse_args(argv)
    args.funcao(args)


if __name__ == "__main__":
    main()
