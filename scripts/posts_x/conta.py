import contextlib
import fcntl
from functools import partial
from pathlib import Path

from scripts.coletor import guarda, x_conta, x_entrada

ARROBA = "fromvinicius"
ARQUIVO = Path.home() / ".config/posts-x/conta.json"
ESCOPOS = "tweet.read tweet.write users.read media offline.access"
PROMESSA = "Este login publica os posts que você aprovar, um a um. Ele não responde, curte, segue nem manda mensagem."


def _ao_chief(aviso):
    from scripts.posts_x import mao

    return mao.avisar(aviso)


def _avisar_falha(arquivo, erro, avisar):
    marca = arquivo.with_name(arquivo.name + ".falhou")
    if marca.exists() or (avisar is None and arquivo != ARQUIVO):
        return
    motivo = "ele precisa entrar de novo em /conectar" if isinstance(erro, x_conta.PrecisaEntrar) else type(erro).__name__
    if (avisar or _ao_chief)(f"x-posts: a renovação do acesso do X para postar FALHOU ({motivo}). Nada sai enquanto falhar."):
        marca.touch(mode=0o600)


def entrar(arquivo=ARQUIVO, chamar=x_conta.http, avisar=None):
    guarda.pasta_privada(arquivo.parent)
    with open(arquivo.with_name(arquivo.name + ".trava"), "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        try:
            aberta = x_conta.abrir(arquivo, chamar)
        except FileNotFoundError:
            raise
        except Exception as erro:
            with contextlib.suppress(Exception):
                _avisar_falha(arquivo, erro, avisar)
            raise
        arquivo.with_name(arquivo.name + ".falhou").unlink(missing_ok=True)
        return aberta


def so_a_conta_certa(pedido, codigo):
    dados, nome = x_conta.concluir_login(pedido, codigo)
    if nome.lower() != ARROBA:
        raise ValueError(f"a conta não é @{ARROBA}")
    return dados, nome


def pagina_de_login(volta, arquivo=ARQUIVO):
    entrada = x_entrada.Entrada(volta, so_a_conta_certa, partial(x_conta.salvar, arquivo=arquivo))
    entrada.pedir = partial(x_conta.pedido_de_login, escopos=ESCOPOS)
    entrada.promessa = PROMESSA
    return entrada


def conectar(volta, porta, minutos):
    guarda.pasta_privada(ARQUIVO.parent)
    return x_entrada.atender(pagina_de_login(volta), porta, minutos, ARQUIVO.with_name("endereco.txt"))
