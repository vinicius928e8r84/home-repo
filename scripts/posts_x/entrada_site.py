import json
import os
import re
import secrets
import signal
import socket
import string
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import conta, sininho_pagina, site

LIGADO = "LIGADO-entrada"
NOVNC = Path("/usr/share/novnc")
PORTA = 8497
PRAZO_S = 1800
COMPOR = "/compose/post"
LETRAS = string.ascii_letters + string.digits
CALADO = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


class Recusa(RuntimeError):
    pass


class Parou(Recusa):
    pass


def _exigir(pasta, vetos):
    if not (pasta / LIGADO).exists():
        raise Recusa(f"desligado: só com o sim do dono, no arquivo {pasta / LIGADO}")
    for nome in vetos:
        if (pasta / nome).exists():
            raise Recusa(f"existe {pasta / nome}: resolva isso antes")


@contextmanager
def _sem_envio(pasta):
    try:
        with guarda.tranca(pasta / "rodada", esperar=False):
            yield
    except BlockingIOError:
        raise Recusa("há um envio em andamento: tente de novo em um minuto") from None


def fechar_ao_ser_morto():
    for sinal in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sinal, lambda *_: sys.exit(1))


def _porta_livre():
    with socket.socket() as porta:
        porta.bind(("127.0.0.1", 0))
        return porta.getsockname()[1]


def _subir(processos, comando, porta, prazo_s=20):
    processo = subprocess.Popen(comando, **CALADO)
    processos.append(processo)
    fim = time.monotonic() + prazo_s
    while time.monotonic() < fim and processo.poll() is None:
        with socket.socket() as tentativa:
            if not tentativa.connect_ex(("127.0.0.1", porta)):
                return
        time.sleep(0.1)
    raise Recusa(f"{comando[0]} não subiu")


def _xvfb(processos):
    leitura, escrita = os.pipe()
    with os.fdopen(leitura) as saida:
        try:
            comando = ["Xvfb", "-displayfd", str(escrita), "-screen", "0", "1280x900x24", "-nolisten", "tcp"]
            processos.append(subprocess.Popen(comando, pass_fds=[escrita], **CALADO))
        finally:
            os.close(escrita)
        numero = saida.readline().strip()
    if not numero:
        raise Recusa("Xvfb não subiu")
    return f":{numero}"


def _derrubar(processo):
    processo.terminate()
    try:
        processo.wait(10)
    except subprocess.TimeoutExpired:
        processo.kill()
        processo.wait()


@contextmanager
def tela():
    processos = []
    with tempfile.TemporaryDirectory() as temporaria:
        arquivo = Path(temporaria) / "senha"
        senha = "".join(secrets.choice(LETRAS) for _ in range(8))
        arquivo.touch(mode=0o600)
        arquivo.write_text(f"{senha}\n")
        try:
            display = _xvfb(processos)
            vnc, web = _porta_livre(), _porta_livre()
            comando = ["x11vnc", "-display", display, "-localhost", "-rfbport", str(vnc), "-passwdfile", f"rm:{arquivo}", "-forever", "-quiet"]
            _subir(processos, comando, vnc)
            _subir(processos, ["websockify", "--web", str(NOVNC), f"127.0.0.1:{web}", f"127.0.0.1:{vnc}"], web)
            yield display, web, senha
        finally:
            for processo in reversed(processos):
                _derrubar(processo)


@contextmanager
def publicada(porta_web, rodar=subprocess.run):
    def tailscale(*argumentos):
        return rodar(["tailscale", *argumentos], check=True, capture_output=True, text=True, timeout=30).stdout

    if str(PORTA) in json.loads(tailscale("serve", "status", "--json") or "{}").get("TCP", {}):
        raise Recusa(f"a porta {PORTA} do Tailscale já está em uso; se sobrou de antes: tailscale serve --https={PORTA} off")
    nome = json.loads(tailscale("status", "--json"))["Self"]["DNSName"].rstrip(".")
    tailscale("serve", "--bg", f"--https={PORTA}", f"http://127.0.0.1:{porta_web}")
    try:
        yield f"https://{nome}:{PORTA}/vnc.html?autoconnect=1&resize=scale"
    finally:
        tailscale("serve", f"--https={PORTA}", "off")


def _esperar_login(base, perfil, display, ao_abrir):
    from playwright.sync_api import Error

    a_conta = re.compile(rf"@{conta.ARROBA}(?!\w)", re.I)
    try:
        with site.janela(perfil, escondida=False, env={**os.environ, "DISPLAY": display}, no_viewport=True) as pagina:
            pagina.goto(f"{base}/login")
            ao_abrir()
            pagina.locator(site.CONTA).filter(has_text=a_conta).wait_for(state="attached", timeout=PRAZO_S * 1000)
    except Error as erro:
        raise Recusa(f"não entrou em @{conta.ARROBA} ({type(erro).__name__}); a tela foi fechada") from None


def entrar(pasta, dizer, base=site.BASE, perfil=site.PERFIL):
    with _sem_envio(pasta):
        _exigir(pasta, (site.LIGADO, site.LIGADO_DO_SININHO))
        with tela() as (display, porta, senha), publicada(porta) as endereco:
            aviso = f"abra {endereco} e use a senha da tela: {senha}\nentre como @{conta.ARROBA}; a tela fecha sozinha, ou em {PRAZO_S // 60} min"
            _esperar_login(base, perfil, display, lambda: dizer(aviso))
    return f"entrou como @{conta.ARROBA}; a tela foi fechada e a sessão ficou em {perfil}"


def _ensaiar(base, perfil, espera):
    from playwright.sync_api import TimeoutError as Demorou

    permitido, desvios = base + COMPOR, []
    with site.janela(perfil, service_workers="block") as pagina:

        def conferir_tudo(resposta):
            sininho_pagina.conferir_endereco(pagina, permitido, desvios)
            sininho_pagina.conferir_conta(pagina, resposta, site.ESTRANHOS)

        pagina.set_default_timeout(espera)
        sininho_pagina.so_leitura(pagina, permitido, desvios)
        try:
            resposta = pagina.goto(permitido)
            pagina.wait_for_selector(f"{site.CONTA}, {site.ESTRANHOS}", state="attached")
            conferir_tudo(resposta)
            for parte in (site.ESCREVER, site.ARQUIVO, site.ENVIAR):
                pagina.wait_for_selector(parte, state="attached")
            conferir_tudo(resposta)
        except Demorou:
            raise site.TelaDiferente("a janela de post não tem o que o robô procura") from None
        finally:
            pagina.context.set_offline(True)


def conferir(pasta, base=site.BASE, perfil=site.PERFIL, espera=site.ESPERA_MS):
    with _sem_envio(pasta), guarda.tranca(pasta):
        _exigir(pasta, ("PARAR", site.PARADO))
        try:
            _ensaiar(base, perfil, espera)
        except Exception as erro:
            motivo = str(erro) if isinstance(erro, site.TelaDiferente) else type(erro).__name__
            site.parar(pasta, motivo)
            raise Parou(f"conferir-site: {motivo}. Parei o robô; para voltar, apague {pasta / site.PARADO}") from None
    return f"conta aberta: @{conta.ARROBA}; a janela de post tem campo, anexo e botão. Nada foi escrito nem enviado."
