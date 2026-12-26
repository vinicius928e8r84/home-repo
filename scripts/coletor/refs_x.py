import argparse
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
from scripts.coletor import refs_x_campos as campos

PERSONA = Path.home() / "video-dados/persona"
TRANCA_DO_CHROME = Path.home() / ".local/state/robo-vps/chrome.lock"
CONTA = "/fromvinicius"
TETO = 20
VOLTAS = 40
SEM_NOVIDADE = 3
ENTRE_ROLAGENS = 5
ENTRE_PERFIS = 60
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
    "tela": "tela desconhecida",
    "erro": "o leitor quebrou",
}


class Parar(Exception):
    pass


class Adiar(Exception):
    pass


class Mundo(NamedTuple):
    avisar: Callable
    dormir: Callable = time.sleep
    agora: Callable = lambda: datetime.now(UTC)
    carga: Callable = lambda: os.getloadavg()[0]
    tranca: Path = TRANCA_DO_CHROME


def ao_chief(texto):
    crew = Path.home() / "home-repo/scripts/crew.py"
    subprocess.run([sys.executable, str(crew), "tell", "chief", texto], timeout=120, check=False)


def perfis(persona):
    lista = (persona / "posts/referencias-imagem/perfis-x.md").read_text(encoding="utf-8")
    return list(dict.fromkeys(re.findall(r"https://x\.com/(\w{1,15})\b", lista)))


def _ler_json(caminho):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _post_perto(persona, agora):
    try:
        fila = json.loads((persona / "posts/fila.json").read_text(encoding="utf-8"))
        return any(abs(guarda.momento(post["quando"]) - agora) <= LONGE_DO_POST for post in fila["posts"])
    except (OSError, ValueError, KeyError, TypeError):
        return True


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


def _impedimento(persona, mundo):
    if (persona / "posts/PARAR").exists() or (persona / "posts/PARADO-site").exists():
        raise Adiar("o Robô de posts está parado")
    if (persona / "referencias-x/PAUSA").exists():
        return "pediram pausa"
    if mundo.carga() > CARGA_MAXIMA:
        return "a VPS está carregada"
    if _post_perto(persona, mundo.agora()):
        return "há post na hora, ou não achei a fila"
    return ""


def _motivo_para_esperar(persona, mundo):
    motivo = _impedimento(persona, mundo)
    if motivo:
        return motivo
    with _chrome_livre(mundo.tranca) as livre:
        return "" if livre else "o Chrome está em uso para postar"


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
        yield


def conferir(aba, limitado):
    estado = aba.evaluate(refs_x_pagina.PAGINA)
    if estado["captcha"] or "/account/access" in aba.url:
        raise Parar("captcha")
    if limitado:
        raise Parar("alerta")
    if estado["login"] or re.search(r"x\.com/(i/flow|login|logout)", aba.url):
        raise Parar("login")
    if estado["conta"].lower() != CONTA:
        raise Parar("conta")
    if ALERTA.search(estado["fora"]) and not INEXISTENTE.search(estado["vazio"]):
        raise Parar("alerta")
    return estado


def _fotografar(aba, link, arquivo):
    imagem = None
    with suppress(Exception):
        imagem = aba.locator(f'article[data-testid="tweet"]:has(a[href="{link}"])').first.screenshot(type="jpeg", quality=70, timeout=5000)
    if imagem is None:
        return None
    guarda.pasta_privada(arquivo.parent)
    with open(os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as saida:
        saida.write(imagem)
    return f"prints/{arquivo.name}"


def abrir(aba, endereco, mundo):
    aba.goto(f"https://x.com/{endereco}", wait_until="domcontentloaded")
    with suppress(Exception):
        aba.wait_for_selector('article[data-testid="tweet"], [data-testid="emptyState"]', timeout=30_000)
    mundo.dormir(ENTRE_ROLAGENS)


def _proprios(vistos):
    return sum(campos.proprio(item) for item in vistos.values())


def _novos_na_tela(aba, vistos, destino, mundo):
    pasta, perfil = destino
    novos = 0
    for bruto in aba.evaluate(refs_x_pagina.ARTIGOS):
        if _proprios(vistos) >= TETO:
            break
        item = campos.post(bruto, perfil, mundo.agora().isoformat())
        if not item or item["id"] in vistos:
            continue
        arquivo = pasta / "prints" / f"{item['id'].split(':')[1]}.jpg"
        item["print"] = _fotografar(aba, bruto["link"], arquivo) if campos.com_midia(item) else None
        vistos[item["id"]] = item
        novos += 1
    return novos


def rolar(aba, destino, mundo, limitado):
    vistos, parado = {}, 0
    for _ in range(VOLTAS):
        estado = conferir(aba, limitado)
        parado = 0 if _novos_na_tela(aba, vistos, destino, mundo) else parado + 1
        if _proprios(vistos) >= TETO or parado >= SEM_NOVIDADE:
            break
        aba.mouse.wheel(0, 1600)
        mundo.dormir(ENTRE_ROLAGENS)
    if not vistos and not estado["vazio"]:
        raise Parar("tela")
    return vistos


def ler_perfil(aba, destino, mundo, limitado):
    pasta, perfil = destino
    abrir(aba, perfil, mundo)
    estado = conferir(aba, limitado)
    if not re.match(rf"https://x\.com/{perfil}(\?|$)", aba.url, re.IGNORECASE):
        raise Parar("tela")
    ficha = {"seguidores": campos.numero(estado["seguidores"]), "lido_em": mundo.agora().isoformat()}
    if INEXISTENTE.search(estado["vazio"]):
        return ficha | {"estado": "indisponível"}, []
    vistos = rolar(aba, destino, mundo, limitado)
    if estado["destaques"]:
        abrir(aba, f"{perfil}/highlights", mundo)
        for chave, item in rolar(aba, destino, mundo, limitado).items():
            vistos.setdefault(chave, item)["destaque"] = True
    posts = [{"destaque": False} | item for item in vistos.values()]
    ficha |= {"estado": "ok", "destaques": estado["destaques"], "posts": len(posts), "proprios": sum(map(campos.proprio, posts))}
    guarda.acrescentar(pasta / "posts.jsonl", posts)
    return ficha, posts


def _percorrer(aba, persona, mundo):
    pasta = guarda.pasta_privada(persona / "referencias-x")
    fichas = _ler_json(pasta / "perfis.json")
    limitado = []
    aba.on("response", lambda r: limitado.append(r.url) if r.status == 429 and "x.com/" in r.url else None)
    for perfil in [p for p in perfis(persona) if p not in fichas]:
        with vez(persona, mundo):
            fichas[perfil], _ = ler_perfil(aba, (pasta, perfil), mundo, limitado)
        guarda.trocar(pasta / "perfis.json", json.dumps(fichas, ensure_ascii=False, indent=1))
        mundo.dormir(ENTRE_PERFIS)
    return fichas


def ler(persona, navegador, mundo):
    parado = guarda.pasta_privada(persona / "robo-coleta") / "PARADO"
    if parado.exists():
        return "parado até alguém olhar"
    try:
        with guarda.tranca(parado.parent), navegador() as aba:
            fichas = _percorrer(aba, persona, mundo)
    except Adiar as motivo:
        mundo.avisar(f"coletor-audio: a leitura dos perfis de referência parou antes do fim e pode ser retomada: {motivo}.")
        return "adiado"
    except Exception as erro:  # noqa: BLE001
        codigo = str(erro) if isinstance(erro, Parar) else "erro"
        motivo = PAREI[codigo] if isinstance(erro, Parar) else f"{PAREI['erro']} ({type(erro).__name__})"
        guarda.trocar(parado, f"{motivo}\n")
        mundo.avisar(f"coletor-audio: a leitura dos perfis de referência parou e não tenta de novo: {motivo}.")
        return "parou"
    posts = sum(ficha.get("posts", 0) for ficha in fichas.values())
    mundo.avisar(f"coletor-audio: perfis de referência lidos: {len(fichas)} perfis, {posts} posts em persona/referencias-x.")
    return "ok"


def chrome(porta):
    @contextmanager
    def aba():
        from playwright.sync_api import Error, sync_playwright

        with sync_playwright() as motor:
            try:
                navegador = motor.chromium.connect_over_cdp(f"http://127.0.0.1:{porta}", timeout=20_000)
            except Error as erro:
                raise Adiar("o Chrome da VPS não está no ar") from erro
            contexto = navegador.contexts[0]
            yield contexto.pages[0] if contexto.pages else contexto.new_page()

    return aba


def main(lista=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor.refs_x")
    analisador.add_argument("acao", choices=("ler", "liberar"))
    analisador.add_argument("--porta", type=int)
    analisador.add_argument("--pasta", type=Path, default=PERSONA)
    opcoes = analisador.parse_args(lista)
    if opcoes.acao == "liberar":
        (opcoes.pasta / "robo-coleta/PARADO").unlink(missing_ok=True)
        return 0
    if not opcoes.porta:
        analisador.error("ler precisa de --porta, a porta local do Chrome da VPS")
    resultado = ler(opcoes.pasta, chrome(opcoes.porta), Mundo(ao_chief))
    print(resultado)
    return int(resultado == "parou")


if __name__ == "__main__":
    sys.exit(main())
