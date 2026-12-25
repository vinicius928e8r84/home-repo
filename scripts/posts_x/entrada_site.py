import contextlib
import json
import os
import re
import secrets
import shutil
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
FOLGA_S = 60
LIMPEZA_S = 15
UNIDADE = "posts-x-entrada"
RAIZ = Path(__file__).resolve().parents[2]
AVISO = "abra "
MOTIVO = "fechada: "
ENTROU = "entrou na conta"
LARGURA, ALTURA = 500, 900
DO_AMBIENTE = ("HOME", "PATH", "LD_LIBRARY_PATH", "PLAYWRIGHT_BROWSERS_PATH")
COMPOR = "/compose/post"
LETRAS = string.ascii_letters + string.digits
CALADO = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
ENTRADA = "entrada.html"
PAGINA_DE_ENTRADA = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Entrar no X</title>
<body style="font:20px/1.5 sans-serif;margin:24px">
<p><strong>Antes do login:</strong> use usuário e senha do X; Continuar com Google não funciona aqui.</p>
<p><a href="vnc.html?autoconnect=1&amp;resize=scale">Abrir a tela</a></p>
"""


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
    sinais = (signal.SIGTERM, signal.SIGHUP)

    def sair(*_):
        for sinal in sinais:
            signal.signal(sinal, signal.SIG_IGN)
        sys.exit(1)

    for sinal in sinais:
        signal.signal(sinal, sair)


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
            comando = ["Xvfb", "-displayfd", str(escrita), "-screen", "0", f"{LARGURA}x{ALTURA}x24", "-nolisten", "tcp"]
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


def _paginas(destino):
    destino.mkdir()
    for arquivo in NOVNC.iterdir():
        (destino / arquivo.name).symlink_to(arquivo)
    (destino / ENTRADA).write_text(PAGINA_DE_ENTRADA, encoding="utf-8")
    return destino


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
            paginas = _paginas(Path(temporaria) / "web")
            _subir(processos, ["websockify", "--web", str(paginas), f"127.0.0.1:{web}", f"127.0.0.1:{vnc}"], web)
            yield display, web, senha
        finally:
            for processo in reversed(processos):
                _derrubar(processo)


def _na_rede(rodar, *argumentos):
    return rodar(["tailscale", *argumentos], check=True, capture_output=True, text=True, timeout=30).stdout


def _porta_ocupada(rodar):
    situacao = json.loads(_na_rede(rodar, "serve", "status", "--json") or "{}")
    partes = [situacao, *situacao.get("Foreground", {}).values()]
    return any(str(PORTA) in parte.get("TCP", {}) for parte in partes)


def _exigir_porta(rodar):
    if _porta_ocupada(rodar):
        raise Recusa(f"a porta {PORTA} do Tailscale já está em uso; se sobrou de antes: tailscale serve --https={PORTA} off")


@contextmanager
def publicada(porta_web, rodar=subprocess.run, abrir=subprocess.Popen):
    _exigir_porta(rodar)
    nome = json.loads(_na_rede(rodar, "status", "--json"))["Self"]["DNSName"].rstrip(".")
    servindo = abrir(["tailscale", "serve", f"--https={PORTA}", f"http://127.0.0.1:{porta_web}"], **CALADO)
    try:
        with contextlib.suppress(subprocess.TimeoutExpired):
            servindo.wait(2)
        if servindo.poll() is not None:
            raise Recusa("o tailscale serve não ficou de pé")
        yield f"https://{nome}:{PORTA}/{ENTRADA}"
    finally:
        _derrubar(servindo)


def _esperar_login(onde, display, prazo_s, aviso):
    from playwright.sync_api import Error

    base, perfil = onde
    a_conta = re.compile(rf"@{conta.ARROBA}(?!\w)", re.I)
    janela_inteira = ["--window-position=0,0", f"--window-size={LARGURA},{ALTURA}"]
    try:
        with site.janela(perfil, escondida=False, env={**os.environ, "DISPLAY": display}, no_viewport=True, args=janela_inteira) as pagina:
            pagina.goto(f"{base}/login")
            print(aviso, flush=True)
            pagina.locator(site.CONTA).filter(has_text=a_conta).wait_for(state="attached", timeout=prazo_s * 1000)
    except Error as erro:
        raise Recusa(f"não entrou em @{conta.ARROBA} ({type(erro).__name__}); a tela foi fechada") from None


def _na_unidade(pasta, base, perfil, prazo_s):
    with _sem_envio(pasta):
        _exigir(pasta, (site.LIGADO, site.LIGADO_DO_SININHO))
        with tela() as (display, porta, senha), publicada(porta) as endereco:
            aviso = f"{AVISO}{endereco} e use a senha da tela: {senha} (entre como @{conta.ARROBA}; ela fecha sozinha, ou em {prazo_s // 60} min)"
            _esperar_login((base, perfil), display, prazo_s, aviso)
            print(ENTROU, flush=True)


def _vigia(pasta, base, perfil, tailscale):
    return [
        "systemd-run",
        "--user",
        "--quiet",
        "--wait",
        "--collect",
        "--pipe",
        f"--unit={UNIDADE}",
        f"--property=RuntimeMaxSec={PRAZO_S + FOLGA_S}",
        f"--property=TimeoutStopSec={LIMPEZA_S}",
        f"--property=ExecStopPost=-{tailscale} serve --https={PORTA} off",
        f"--working-directory={RAIZ}",
        *(f"--setenv={nome}={os.environ[nome]}" for nome in DO_AMBIENTE if nome in os.environ),
        sys.executable,
        "-B",
        "-m",
        "scripts.posts_x.entrada_site",
        str(pasta),
        base,
        str(perfil),
        str(PRAZO_S),
    ]


def _acompanhar(comando, dizer):
    processo = subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    motivo = "o prazo acabou ou o processo morreu; a tela foi fechada"
    entrou = False
    try:
        for linha in map(str.strip, processo.stdout):
            if linha.startswith(AVISO):
                dizer(linha)
            elif linha.startswith(MOTIVO):
                motivo = linha.removeprefix(MOTIVO)
            elif linha == ENTROU:
                entrou = True
        processo.wait()
    finally:
        if processo.poll() is None:
            subprocess.run(["systemctl", "--user", "stop", UNIDADE], check=False)
            processo.wait()
        processo.stdout.close()
    if processo.returncode or not entrou:
        raise Recusa(motivo)


def entrar(pasta, dizer, base=site.BASE, perfil=site.PERFIL):
    with _sem_envio(pasta):
        _exigir(pasta, (site.LIGADO, site.LIGADO_DO_SININHO))
    tailscale = shutil.which("tailscale")
    if not tailscale:
        raise Recusa("não achei o tailscale")
    _exigir_porta(subprocess.run)
    _acompanhar(_vigia(pasta, base, perfil, tailscale), dizer)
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
        if not site.com_sessao(perfil):
            raise Recusa("sem sessão do X nesta máquina: nada foi aberto")
        try:
            _ensaiar(base, perfil, espera)
        except Exception as erro:
            motivo = str(erro) if isinstance(erro, site.TelaDiferente) else type(erro).__name__
            site.parar(pasta, motivo)
            raise Parou(f"conferir-site: {motivo}. Parei o robô; para voltar, apague {pasta / site.PARADO}") from None
    return f"conta aberta: @{conta.ARROBA}; a janela de post tem campo, anexo e botão. Nada foi escrito nem enviado."


if __name__ == "__main__":
    pasta_dada, base_dada, perfil_dado, prazo_dado = sys.argv[1:]
    try:
        _na_unidade(Path(pasta_dada), base_dada, Path(perfil_dado), int(prazo_dado))
    except Recusa as erro:
        sys.exit(f"{MOTIVO}{erro}")
