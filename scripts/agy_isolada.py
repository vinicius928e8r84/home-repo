import json
import os
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager, suppress
from ipaddress import ip_address
from pathlib import Path

from scripts import agy_contas
from scripts.video.escrita import neon

CHAVES = (".gemini/antigravity-cli/antigravity-oauth-token-unified", ".gemini/antigravity-cli/installation_id", ".gemini/antigravity-cli/jetski_state.pbtxt")
MARCAS_DE_SESSAO = (".gemini/antigravity-cli/antigravity-oauth-token-unified-session", ".gemini/antigravity-unified-session")
DESTINOS = {"oauth2.googleapis.com", "daily-cloudcode-pa.googleapis.com", "cloudcode-pa.googleapis.com", "aicode.googleapis.com"}
SO_NA_ABERTURA = "www.googleapis.com"
TRAVA = Path(__file__).with_name("agy_trava.py")


def _publico(nome):
    for *_, endereco in socket.getaddrinfo(nome, 443, type=socket.SOCK_STREAM):
        if ip_address(endereco[0]).is_global:
            return endereco
    raise OSError(f"{nome} não tem endereço público")


def _repassar(um, outro):
    pares = {um: outro, outro: um}
    while True:
        prontos = select.select(list(pares), [], [], neon.PRAZO_S)[0]
        if not prontos:
            return
        for origem in prontos:
            dados = origem.recv(65536)
            if not dados:
                return
            pares[origem].sendall(dados)


def _pode(nome, porta, abertura):
    if porta != "443":
        return False
    return nome in DESTINOS or (nome == SO_NA_ABERTURA and abertura.acquire(blocking=False))


def _atender(cliente, recusados, abertura):
    with cliente, suppress(OSError):
        pedido = b""
        while b"\r\n\r\n" not in pedido and len(pedido) < 8192:
            pedaco = cliente.recv(4096)
            if not pedaco:
                return
            pedido += pedaco
        partes = pedido.split(b"\r\n", 1)[0].decode("latin-1").split()
        nome, _, porta = (partes[1] if len(partes) > 1 else "").rpartition(":")
        if partes[:1] != ["CONNECT"] or not _pode(nome.lower(), porta, abertura):
            recusados.append(nome or partes[1:2])
            cliente.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        with socket.create_connection(_publico(nome)[:2], timeout=30) as destino:
            cliente.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            _repassar(cliente, destino)


@contextmanager
def saida_so_para_o_google():
    escuta = socket.create_server(("127.0.0.1", 0))
    recusados, abertura = [], threading.Lock()

    def aceitar():
        with suppress(OSError):
            while True:
                cliente = escuta.accept()[0]
                threading.Thread(target=_atender, args=(cliente, recusados, abertura), daemon=True).start()

    threading.Thread(target=aceitar, daemon=True).start()
    try:
        yield escuta.getsockname()[1], recusados
    finally:
        escuta.close()


def preso(comando, casa, porta, **opcoes):
    trabalho, temporarios = Path(casa, "trabalho"), Path(casa, "tmp")
    trabalho.mkdir(exist_ok=True)
    temporarios.mkdir(exist_ok=True)
    intermediario = f"http://127.0.0.1:{porta}"
    ambiente = {"HOME": str(casa), "TMPDIR": str(temporarios), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "SSH_CONNECTION": "1"}
    ambiente |= dict.fromkeys(("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"), intermediario)
    trava = [sys.executable, "-I", "-B", str(TRAVA), json.dumps({"escrever": [str(casa)], "ler": [comando[0]], "porta": porta})]
    return subprocess.run([*trava, *comando], cwd=trabalho, env=ambiente, capture_output=True, text=True, encoding="utf-8", check=False, **opcoes)


def casa_nova(pasta, conta):
    for relativo in CHAVES:
        origem = Path(conta, relativo)
        if origem.exists():
            destino = Path(pasta, relativo)
            destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(origem, destino)
            destino.chmod(0o600)
    for relativo in MARCAS_DE_SESSAO:
        Path(pasta, relativo).touch(mode=0o600)
    return Path(pasta)


def perguntar(modelo, pedido, extras=()):
    if len(pedido.encode()) > neon.BYTES_DO_PEDIDO:
        raise neon.ErroDoNeon(f"{modelo}: o pedido passa de {neon.BYTES_DO_PEDIDO} bytes; revise o texto em partes")

    def tentar(conta):
        comando = [str(Path(conta, "bin", "agy").resolve()), "--model", modelo, "--disable-slash-commands", "--input-format", "stream-json", "--output-format", "stream-json", *extras]
        entrada = json.dumps({"event": "user", "message": {"content": pedido}}) + "\n"
        with tempfile.TemporaryDirectory() as pasta, saida_so_para_o_google() as (porta, recusados):
            feito = preso(comando, casa_nova(pasta, conta), porta, input=entrada, timeout=neon.PRAZO_S)
        resposta, erro = neon._ler(feito)
        if resposta is None and recusados:
            erro += f"\nrecusados pelo isolamento: {sorted(set(map(str, recusados)))}"
        return (resposta, erro), erro

    try:
        resposta, erro = agy_contas.executar(tentar, os.environ.get("AGY_HOME"))
    except (OSError, subprocess.SubprocessError, agy_contas.SemCota) as falha:
        motivo = str(falha) if isinstance(falha, agy_contas.SemCota) else type(falha).__name__
        raise neon.ErroDoNeon(f"{modelo}: não rodou ({motivo})") from falha
    if not (resposta or "").strip():
        raise neon.ErroDoNeon(f"{modelo}: {erro.strip()[:300] or 'resposta vazia'}")
    return resposta
