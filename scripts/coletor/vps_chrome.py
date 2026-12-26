import fcntl
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from scripts.coletor import guarda, refs_x_pagina

TRANCA_DO_CHROME = Path.home() / ".local/state/robo-vps/chrome.lock"
LOGIN_SH = Path.home() / "video-dados/robo-vps/login.sh"
PORTA = 9227
CONTA = "/fromvinicius"
VOLTAS = 40
SEM_NOVIDADE = 3
ENTRE_ROLAGENS = 5
CARGA_MAXIMA = 10
ESPERA_DA_VEZ = 1800
LONGE_DO_POST = timedelta(minutes=10)
ALERTA = re.compile(
    r"captcha|arkose|verification challenge|authenticate your account|verify your identity|are you (a )?human|rate limit|limite de taxa|"
    r"temporarily limited|atividade incomum|unusual activity|account (has been )?(locked|suspended)|conta (foi )?(bloqueada|suspensa)|"
    r"something went wrong|algo deu errado",
    re.IGNORECASE,
)
INEXISTENTE = re.compile(r"account suspended|conta suspensa|doesn.t exist|não existe", re.IGNORECASE)
PAREI = {
    "alerta": "o X mostrou aviso ou limite",
    "captcha": "o X pediu captcha ou verificação",
    "login": "o X pediu login",
    "conta": "não confirmei a conta dele",
    "caixa": "apareceu uma caixa por cima da página",
    "tela": "tela desconhecida",
    "erro": "o leitor quebrou",
}


class Parar(Exception):
    pass


class Adiar(Exception):
    pass


def login_sh(comando):
    return subprocess.run([str(LOGIN_SH), comando], capture_output=True, text=True, timeout=120, check=True).stdout


@contextmanager
def _aba_propria(contexto):
    aba = contexto.new_page()
    try:
        yield aba
    finally:
        with suppress(Exception):
            aba.close()


@contextmanager
def chrome():
    from playwright.sync_api import Error, sync_playwright

    estado = login_sh("estado")
    if "logado no X: sim" not in estado:
        raise Adiar("o X ainda não está logado no Chrome da VPS")
    if "página: inactive" not in estado:
        raise Adiar("a página de login está ligada")
    try:
        login_sh("abrir-porta")
        with sync_playwright() as motor:
            try:
                contexto = motor.chromium.connect_over_cdp(f"http://127.0.0.1:{PORTA}", timeout=20_000).contexts[0]
            except Error as erro:
                raise Adiar("o Chrome da VPS não respondeu na porta") from erro
            with _aba_propria(contexto) as aba:
                yield aba
    finally:
        login_sh("fechar-porta")


def ao_chief(texto):
    crew = Path.home() / "home-repo/scripts/crew.py"
    subprocess.run([sys.executable, str(crew), "tell", "chief", texto], timeout=120, check=False)


class Mundo(NamedTuple):
    avisar: Callable = ao_chief
    dormir: Callable = time.sleep
    agora: Callable = lambda: datetime.now(UTC)
    carga: Callable = lambda: os.getloadavg()[0]
    tranca: Path = TRANCA_DO_CHROME
    navegador: Callable = chrome


def _marcados_para_postar(persona):
    fila = json.loads((persona / "posts/fila.json").read_text(encoding="utf-8"))
    horas = [post["quando"] for post in fila["posts"]]
    with suppress(FileNotFoundError):
        robo = json.loads((persona / "posts/robo-pc.json").read_text(encoding="utf-8"))
        horas += [pedido["quando"] for pedido in robo.values() if pedido.get("quando")]
    return horas


def post_perto(persona, agora):
    try:
        return any(abs(guarda.momento(hora) - agora) <= LONGE_DO_POST for hora in _marcados_para_postar(persona))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


def impedimento(persona, mundo):
    if (persona / "posts/PARAR").exists() or (persona / "posts/PARADO-site").exists():
        raise Adiar("o Robô de posts está parado")
    if (persona / "referencias-x/PAUSA").exists():
        return "pediram pausa"
    if mundo.carga() > CARGA_MAXIMA:
        return "a VPS está carregada"
    if post_perto(persona, mundo.agora()):
        return "há post na hora, ou não achei a fila"
    return ""


@contextmanager
def _chrome_livre(caminho):
    caminho.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(caminho, "a", encoding="utf-8") as arquivo:
        try:
            fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def _motivo_para_esperar(persona, mundo):
    if motivo := impedimento(persona, mundo):
        return motivo
    with _chrome_livre(mundo.tranca) as livre:
        return "" if livre else "o Chrome está em uso para postar"


class Sessao(NamedTuple):
    aba: object
    persona: Path
    mundo: Mundo
    limitado: list

    def conferir(self):
        if motivo := impedimento(self.persona, self.mundo):
            raise Adiar(motivo)
        estado = self.aba.evaluate(refs_x_pagina.PAGINA)
        if estado["captcha"] or "/account/access" in self.aba.url:
            raise Parar("captcha")
        if self.limitado:
            raise Parar("alerta")
        if estado["login"] or re.search(r"x\.com/(i/flow|login|logout)", self.aba.url):
            raise Parar("login")
        if estado["caixa"]:
            raise Parar("caixa")
        if estado["conta"].lower() != CONTA:
            raise Parar("conta")
        if ALERTA.search(estado["fora"]) and not INEXISTENTE.search(estado["vazio"]):
            raise Parar("alerta")
        return estado

    def esperar_tela(self):
        with suppress(Exception):
            self.aba.wait_for_selector(refs_x_pagina.CARREGOU, timeout=30_000)
        self.mundo.dormir(ENTRE_ROLAGENS)

    def abrir(self, endereco):
        self.aba.goto(f"https://x.com/{endereco}", wait_until="domcontentloaded")
        self.esperar_tela()
        return self.conferir()

    def rolar(self, colher):
        parado = 0
        for _ in range(VOLTAS):
            estado = self.conferir()
            novos, basta = colher(self.aba.evaluate(refs_x_pagina.ARTIGOS))
            parado = 0 if novos else parado + 1
            if basta or parado >= SEM_NOVIDADE:
                break
            self.aba.mouse.wheel(0, 1600)
            self.mundo.dormir(ENTRE_ROLAGENS)
        return estado


@contextmanager
def vez(persona, mundo):
    for _ in range(ESPERA_DA_VEZ // 60):
        motivo = _motivo_para_esperar(persona, mundo)
        if not motivo:
            break
        mundo.dormir(60)
    else:
        raise Adiar(motivo)
    with _chrome_livre(mundo.tranca) as livre:
        if not livre:
            raise Adiar("o Chrome está em uso para postar")
        with mundo.navegador() as aba:
            limitado = []
            aba.on("response", lambda r: limitado.append(r.url) if r.status == 429 and "x.com/" in r.url else None)
            yield Sessao(aba, persona, mundo, limitado)
