import re
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from scripts.posts_x import conta
from scripts.posts_x.caminho import Duvida, NaoPublicou, eh_video

PERFIL = Path.home() / ".config/posts-x/navegador"
BASE = "https://x.com"
LIGADO = "LIGADO-site"
PARADO = "PARADO-site"
LIGADO_DO_SININHO = "LIGADO-sininho"
ESPERA_MS = 30_000
ESPERA_DO_ANEXO_MS = 600_000
PRAZO_DO_CLIQUE_MS = 1000
JANELA = '[role="dialog"]'
ESCREVER = f'{JANELA} [data-testid="tweetTextarea_0"]'
ARQUIVO = f'{JANELA} input[data-testid="fileInput"]'
ENVIAR = f'{JANELA} [data-testid="tweetButton"]'
PRONTO = f'{ENVIAR}:not([disabled]):not([aria-disabled="true"])'
ANEXADO = f'{JANELA} [data-testid="attachments"] img, {JANELA} [data-testid="attachments"] video'
ENVIADO = '[data-testid="toast"] a[href*="/status/"]'
CONTA = '[data-testid="SideNav_AccountSwitcher_Button"]'
LOGIN = "input[name=text], input[name=password]"
ESTRANHOS = f'iframe[src*="captcha"], iframe[src*="arkose"], iframe[src*="challenges.cloudflare.com"], [data-testid="confirmationSheetDialog"], {LOGIN}'
ASSINATURAS = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"GIF8": ".gif", b"RIFF": ".webp"}
RESPONDIDOS = f'{JANELA} a[href*="/status/"]'
CAMPOS = f'{JANELA} [data-testid^="tweetTextarea_"]'
VERIFICACAO = re.compile(
    r"(verify|confirm) (your (identity|account|phone|email)|it['’]s you|you(['’]re| are) (a )?human)|authenticate your account"
    r"|(verifique|confirme) (a |o )?(sua|seu) (identidade|conta|telefone|número|e-?mail)|confirme que (é você|você é humano)"
    r"|(unusual|suspicious) (login )?activity|atividade (incomum|suspeita)|security (check|verification)|verificação de segurança"
    r"|are you a robot|prove you(['’]re| are) (a )?human|verifying (that )?you(['’]re| are) human|não é um robô"
    r"|(your account (has been|is)|sua conta (foi|está)) (temporarily |temporariamente )?"
    r"(locked|suspended|limited|restricted|bloqueada|suspensa|limitada|restrita)",
    re.I,
)
TEXTO_DA_TELA = """() => {
  const fora = 'article, [contenteditable], [data-testid="tweetText"], [data-testid="sidebarColumn"], [data-testid="UserCell"]'
  const letras = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), texto = []
  while (letras.nextNode()) {
    const pai = letras.currentNode.parentElement
    if (!pai.closest(fora) && pai.checkVisibility()) texto.push(letras.currentNode.data)
  }
  return texto.join(' ')
}"""
PEDIU = "o X pediu verificação"
LINHAS = """campo => {
  const blocos = campo.querySelectorAll('[data-block="true"]')
  return [...(blocos.length ? blocos : campo.childNodes)].map(no => no.textContent).join('\\n')
}"""


class TelaDiferente(RuntimeError):
    pass


def pede_verificacao(pagina):
    return bool(VERIFICACAO.search(" ".join(pagina.evaluate(TEXTO_DA_TELA).split())))


def parar(pasta, motivo):
    try:
        (pasta / PARADO).write_text(motivo, encoding="utf-8")
    finally:
        for ligado in (LIGADO, LIGADO_DO_SININHO):
            (pasta / ligado).unlink(missing_ok=True)


@contextmanager
def janela(perfil, escondida=True, **opcoes):
    from playwright.sync_api import sync_playwright

    perfil.mkdir(mode=0o700, parents=True, exist_ok=True)
    perfil.chmod(0o700)
    with sync_playwright() as pw:
        contexto = pw.chromium.launch_persistent_context(str(perfil), headless=escondida, **opcoes)
        try:
            yield contexto.new_page()
        finally:
            contexto.close()


def entrar_a_mao(perfil=PERFIL):
    with janela(perfil, escondida=False) as pagina:
        pagina.goto(f"{BASE}/login")
        pagina.wait_for_event("close", timeout=0)


def com_sessao(perfil=PERFIL):
    consulta = "select 1 from cookies where name = 'auth_token' and host_key in ('.x.com', 'x.com')"
    for banco in (perfil / "Default/Cookies", perfil / "Default/Network/Cookies"):
        if not banco.exists():
            continue
        try:
            with closing(sqlite3.connect(f"{banco.as_uri()}?mode=ro", uri=True)) as base:
                return base.execute(consulta).fetchone() is not None
        except sqlite3.Error:
            return False
    return False


def _nome_do_anexo(dados):
    if eh_video(dados):
        return "anexo.mp4"
    return "anexo" + next((fim for comeco, fim in ASSINATURAS.items() if dados.startswith(comeco)), ".png")


class Site:
    nome = "site"

    def __init__(self, pasta, base=BASE, perfil=PERFIL, espera=ESPERA_MS):
        self.pasta = pasta
        self.base = base
        self.perfil = perfil
        self.espera = espera
        self.pelo_toque = False

    def _ainda_liberado(self):
        if (self.pasta / "PARAR").exists() or (self.pasta / PARADO).exists():
            raise NaoPublicou("botão de parar")
        if not (self.pelo_toque or (self.pasta / LIGADO).exists()):
            raise NaoPublicou(f"o envio automático foi desligado: {LIGADO} apagado")

    def publicar(self, parte, anexo=None, resposta_a=None):
        clicou = False
        if (self.pasta / PARADO).exists():
            raise NaoPublicou(f"o robô do site está parado; para voltar, apague {self.pasta / PARADO}")
        try:
            with janela(self.perfil) as pagina, tempfile.TemporaryDirectory() as temporaria:
                pagina.set_default_timeout(self.espera)
                self._abrir(pagina, resposta_a)
                self._escrever(pagina, parte)
                if anexo is not None:
                    self._anexar(pagina, anexo, Path(temporaria))
                self._conferir(pagina, parte, anexo, resposta_a)
                self._ainda_liberado()
                clicou = True
                pagina.click(ENVIAR, timeout=PRAZO_DO_CLIQUE_MS)
                return self._confirmar(pagina, resposta_a)
        except NaoPublicou:
            raise
        except Exception as erro:
            motivo = str(erro) if isinstance(erro, TelaDiferente) else type(erro).__name__
            parar(self.pasta, motivo)
            raise (Duvida if clicou else NaoPublicou)(f"desliguei o caminho do site: {motivo}") from None

    def _abrir(self, pagina, resposta_a):
        alvo = f"/{conta.ARROBA}/status/{resposta_a}" if resposta_a else "/compose/post"
        pagina.goto(self.base + alvo)
        pagina.wait_for_selector(f"{CONTA}, {ESTRANHOS}", state="attached")
        if pede_verificacao(pagina):
            raise TelaDiferente(PEDIU)
        if urlsplit(pagina.url).path != alvo or pagina.locator(ESTRANHOS).count():
            raise TelaDiferente("o X abriu outra tela (login, captcha ou aviso)")
        if not re.search(rf"@{conta.ARROBA}(?!\w)", pagina.locator(CONTA).inner_text(), re.I):
            raise TelaDiferente(f"a conta aberta não é @{conta.ARROBA}")
        if resposta_a:
            pagina.click(f'article:has(a[href$="/status/{resposta_a}"]) [data-testid="reply"]')

    def _escrever(self, pagina, parte):
        pagina.click(ESCREVER)
        for indice, linha in enumerate(parte.split("\n")):
            if indice:
                pagina.keyboard.press("Enter")
            if linha:
                pagina.keyboard.insert_text(linha)

    def _anexar(self, pagina, anexo, temporaria):
        arquivo = temporaria / _nome_do_anexo(anexo)
        arquivo.write_bytes(anexo)
        pagina.locator(ARQUIVO).first.set_input_files(arquivo)
        pagina.wait_for_selector(ANEXADO, state="attached")
        pagina.wait_for_selector(PRONTO, timeout=max(self.espera, ESPERA_DO_ANEXO_MS if eh_video(anexo) else 0))

    def _conferir(self, pagina, parte, anexo, resposta_a):
        if pede_verificacao(pagina):
            raise TelaDiferente(PEDIU)
        try:
            pagina.click(ENVIAR, trial=True, timeout=PRAZO_DO_CLIQUE_MS)
        except Exception:
            raise TelaDiferente("o botão de enviar está coberto ou não está pronto") from None
        nomes = pagina.locator(CAMPOS).evaluate_all("campos => campos.map(campo => campo.dataset.testid)")
        if [nome for nome in nomes if re.fullmatch(r"tweetTextarea_\d+", nome)] != ["tweetTextarea_0"]:
            raise TelaDiferente("a janela tem mais de um campo de texto")
        if pagina.locator(ESCREVER).evaluate(LINHAS) != parte:
            raise TelaDiferente("o texto na tela não é o aprovado")
        if pagina.locator(ANEXADO).count() != (anexo is not None):
            raise TelaDiferente("o anexo na tela não é o aprovado")
        if resposta_a and self._respondidos(pagina) != {resposta_a}:
            raise TelaDiferente("a janela aberta não é a resposta ao post certo")
        if pagina.locator(ESTRANHOS).count() or not pagina.locator(PRONTO).count():
            raise TelaDiferente("o botão de enviar não está como esperado")

    def _respondidos(self, pagina):
        enderecos = pagina.locator(RESPONDIDOS).evaluate_all("links => links.map(a => a.getAttribute('href'))")
        return {endereco.split("/status/")[1].split("/")[0] for endereco in enderecos}

    def _confirmar(self, pagina, resposta_a):
        endereco = pagina.wait_for_selector(ENVIADO).get_attribute("href")
        achado = re.fullmatch(rf"/{conta.ARROBA}/status/(\d+)", urlsplit(endereco).path, re.I)
        if not achado or int(achado[1]) <= int(resposta_a or 0):
            raise TelaDiferente("a confirmação não aponta para um post novo da conta")
        return achado[1]
