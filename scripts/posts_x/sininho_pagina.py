import re
from urllib.parse import urljoin, urlsplit

from scripts.coletor import guarda
from scripts.posts_x import conta, site

CAMINHO = "/notifications"
AVISOS = '[data-testid="primaryColumn"] article'
VAZIA = '[data-testid="primaryColumn"] [data-testid="emptyState"]'
ESTRANHOS = f'{site.ESTRANHOS}, [role="dialog"], [role="alertdialog"], input[name=text], input[name=password]'
TIPOS = {"notification", "tweet"}
SINO = re.compile(r"\b(new (post|tweet) notifications? for|novas? notificaç(ão|ões) de (post|tweet)s? de)\b", re.I)
LINK = re.compile(r"https://x\.com/(?!i/)([A-Za-z0-9_]{1,15})/status/([0-9]{1,19})")
MILHAR = re.compile(r"[.,](?=[0-9]{3}(?![0-9]))")
MUITAS = 1_000_000
OUTRA_PAGINA = "o X tentou abrir outra página (login ou verificação)"
LER = """artigos => artigos.map(artigo => {
  const letras = document.createTreeWalker(artigo, NodeFilter.SHOW_TEXT), titulo = []
  while (letras.nextNode())
    if (!letras.currentNode.parentElement.closest('[data-testid="tweetText"]')) titulo.push(letras.currentNode.data)
  const texto = busca => (artigo.querySelector(busca)?.textContent || '').slice(0, 4000)
  return {
    tipo: artigo.getAttribute('data-testid'),
    titulo: titulo.join(' ').slice(0, 4000),
    links: [...artigo.querySelectorAll('a[href]')].map(no => no.getAttribute('href')),
    quando: artigo.querySelector('time')?.getAttribute('datetime'),
    texto: texto('[data-testid="tweetText"]'),
    respostas: texto('[data-testid="reply"]'),
  }
})"""


def _post_do_link(endereco):
    try:
        achado = LINK.fullmatch(urljoin(site.BASE, endereco))
    except ValueError:
        return None
    return achado and achado.groups()


def _respostas(texto):
    texto = MILHAR.sub("", texto.strip())
    if not re.search(r"\d", texto):
        return None
    return int(texto) if re.fullmatch(r"[0-9]{1,6}", texto) else MUITAS


def _post(linha):
    posts = {_post_do_link(link) for link in linha["links"]} - {None}
    if len(posts) != 1:
        return None
    try:
        quando = guarda.momento(linha["quando"] or "").isoformat()
    except (ValueError, OverflowError):
        return None
    dono, numero = posts.pop()
    return {"conta": dono, "numero": numero, "texto": linha["texto"], "quando": quando, "respostas": _respostas(linha["respostas"])}


def interpretar(linhas):
    if any(linha["tipo"] not in TIPOS for linha in linhas):
        raise site.TelaDiferente("a lista de notificações mudou de formato")
    com_sino = [_post(linha) for linha in linhas if linha["tipo"] == "notification" and SINO.search(linha["titulo"])]
    posts = [post for post in com_sino if post]
    return {"posts": posts, "sem_link": len(com_sino) - len(posts)}


def _da_pagina_inteira(pedido):
    from playwright.sync_api import Error

    try:
        return pedido.frame.parent_frame is None
    except Error:
        return True


def so_leitura(pagina, permitido, desvios):
    abertas, origem = [], urljoin(permitido, "/").rstrip("/")

    def porteiro(rota, pedido):
        if pedido.is_navigation_request():
            if abertas or pedido.url != permitido:
                desvios.append(_da_pagina_inteira(pedido))
                return rota.fulfill(status=204)
            abertas.append(pedido.url)
        return rota.continue_() if pedido.method == "GET" else rota.abort()

    pagina.context.add_init_script("delete window.SharedWorker; delete window.fetchLater; delete Window.prototype.fetchLater")
    pagina.context.route("**/*", porteiro)
    pagina.context.route_web_socket(re.compile(""), lambda _: None)
    pagina.context.new_cdp_session(pagina).send("Storage.clearDataForOrigin", {"origin": origem, "storageTypes": "service_workers"})


def conferir_endereco(pagina, permitido, desvios):
    if any(desvios) or urlsplit(pagina.url)._replace(query="", fragment="").geturl() != permitido:
        raise site.TelaDiferente(OUTRA_PAGINA)


def conferir_conta(pagina, resposta, estranhos):
    if not resposta.ok:
        raise site.TelaDiferente(f"o X recusou a página ({resposta.status})")
    if pagina.locator(estranhos).count():
        raise site.TelaDiferente("o X mostrou login, captcha ou aviso")
    if site.pede_verificacao(pagina):
        raise site.TelaDiferente(site.PEDIU)
    arrobas = re.findall(r"@\w+", pagina.locator(site.CONTA).inner_text())
    if [arroba.lower() for arroba in arrobas] != [f"@{conta.ARROBA}".lower()]:
        raise site.TelaDiferente(f"a conta aberta não é @{conta.ARROBA}")


def _conferir(pagina, permitido, resposta, desvios):
    conferir_endereco(pagina, permitido, desvios)
    conferir_conta(pagina, resposta, ESTRANHOS)


def ler(base=site.BASE, perfil=site.PERFIL, espera=site.ESPERA_MS):
    from playwright.sync_api import TimeoutError as Demorou

    permitido, desvios = base + CAMINHO, []
    with site.janela(perfil, service_workers="block") as pagina:
        pagina.set_default_timeout(espera)
        so_leitura(pagina, permitido, desvios)
        try:
            resposta = pagina.goto(permitido)
            pagina.wait_for_selector(f"{site.CONTA}, {ESTRANHOS}", state="attached")
            _conferir(pagina, permitido, resposta, desvios)
            pagina.wait_for_selector(f"{AVISOS}, {VAZIA}, {ESTRANHOS}", state="attached")
            linhas = pagina.locator(AVISOS).evaluate_all(LER)
            _conferir(pagina, permitido, resposta, desvios)
        except Demorou:
            raise site.TelaDiferente(OUTRA_PAGINA if any(desvios) else "a lista de notificações não apareceu") from None
        finally:
            pagina.context.set_offline(True)
        return interpretar(linhas)
