import importlib.util
import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.coletor import refs_x, refs_x_campos, refs_x_pagina

AGORA = datetime(2026, 12, 27, 9, 30, tzinfo=UTC)
NAVEGADOR = shutil.which("google-chrome") if importlib.util.find_spec("playwright") else None


def bruto(numero, autor="ana", **troca):
    base = {"link": f"/{autor}/status/{numero}", "data": "2026-12-20T10:00:00.000Z", "texto": "um post", "cortado": False, "contexto": ""}
    base |= {"resposta": False, "fio": False, "artigo": None, "metricas": "", "alts": [], "video": False, "duracao": ""}
    return base | {"cartao": False, "enquete": False, "citado": None} | troca


def estado(**troca):
    base = {"fora": "Home Explore", "conta": "/fromvinicius", "login": False, "captcha": False, "vazio": "", "seguidores": "12.3K Followers", "destaques": False}
    return base | troca


class Aba:
    def __init__(self, telas, **pagina):
        self.telas, self.pagina = telas, pagina
        self.url, self.visitas, self.rolagens, self.ouvintes, self.mouse = "", [], 0, [], self

    def on(self, _, ouvinte):
        self.ouvintes.append(ouvinte)

    def goto(self, endereco, **_):
        self.url = endereco
        self.visitas.append(endereco.removeprefix("https://x.com/"))

    def wait_for_selector(self, *_, **__):
        pass

    def wheel(self, *_):
        self.rolagens += 1

    def evaluate(self, roteiro):
        if roteiro == refs_x_pagina.PAGINA:
            return estado(**self.pagina)
        return self.telas.get(self.visitas[-1], [])

    def locator(self, _):
        return self

    @property
    def first(self):
        return self

    def screenshot(self, **_):
        return b"jpg"


class Base(unittest.TestCase):
    def setUp(self):
        raiz = tempfile.TemporaryDirectory()
        self.addCleanup(raiz.cleanup)
        self.persona = Path(raiz.name)
        self.lista("ana", "bia")
        self.reservar(AGORA + timedelta(hours=4))
        self.avisos, self.sonos = [], []
        self.carga = 1.0

    def lista(self, *nomes):
        pasta = self.persona / "posts/referencias-imagem"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "perfis-x.md").write_text("".join(f"- https://x.com/{n} (nota)\n" for n in nomes), encoding="utf-8")

    def reservar(self, quando):
        (self.persona / "posts/fila.json").write_text(json.dumps({"posts": [{"quando": quando.isoformat()}]}), encoding="utf-8")

    def ler(self, aba):
        @contextmanager
        def navegador():
            yield aba

        mundo = refs_x.Mundo(self.avisos.append, self.sonos.append, lambda: AGORA, lambda: self.carga, self.persona / "chrome.lock")
        return refs_x.ler(self.persona, navegador, mundo)

    def guardados(self):
        arquivo = self.persona / "referencias-x/posts.jsonl"
        return [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()] if arquivo.exists() else []


class Leitura(Base):
    def test_vinte_proprios_e_o_fixado_a_parte_so_abrindo_os_perfis(self):
        tela = [bruto(10000, contexto="Pinned"), bruto(10001, contexto="Ana reposted"), bruto(10002, resposta=True)]
        aba = Aba({"ana": tela + [bruto(20000 + n) for n in range(30)], "bia": [bruto(30000, "bia")]})
        self.assertEqual(self.ler(aba), "ok")
        ana = [p for p in self.guardados() if p["perfil"] == "ana"]
        self.assertEqual((sum(map(refs_x_campos.proprio, ana)), sum(p["fixado"] for p in ana), len(ana)), (20, 1, 23))
        self.assertEqual(aba.visitas, ["ana", "bia"])
        fichas = json.loads((self.persona / "referencias-x/perfis.json").read_text(encoding="utf-8"))
        self.assertEqual((fichas["ana"]["seguidores"], fichas["ana"]["lido_em"]), (12300, AGORA.isoformat()))

    def test_destaques_entram_marcados_sem_repetir(self):
        self.lista("ana")
        aba = Aba({"ana": [bruto(10000)], "ana/highlights": [bruto(10000), bruto(10001, alts=["um gráfico"])]}, destaques=True)
        self.ler(aba)
        self.assertEqual([(p["id"], p["destaque"]) for p in self.guardados()], [("x-ref:10000", True), ("x-ref:10001", True)])
        self.assertEqual(self.guardados()[1]["print"], "prints/10001.jpg")
        self.assertEqual((self.persona / "referencias-x/prints/10001.jpg").stat().st_mode & 0o777, 0o600)

    def test_e_uma_leitura_so(self):
        aba = Aba({"ana": [bruto(10000)], "bia": [bruto(30000, "bia")]})
        self.ler(aba)
        aba.visitas.clear()
        self.assertEqual((self.ler(aba), aba.visitas), ("ok", []))


class Travas(Base):
    def test_aviso_captcha_login_conta_e_limite_param_e_nao_voltam(self):
        casos = ({"fora": "Rate limit exceeded"}, {"captcha": True}, {"login": True}, {"conta": "/outra"})
        for pagina in casos:
            (self.persona / "robo-coleta/PARADO").unlink(missing_ok=True)
            aba = Aba({"ana": [bruto(10000)]}, **pagina)
            self.assertEqual((self.ler(aba), aba.visitas, aba.rolagens), ("parou", ["ana"], 0), pagina)
            aba.visitas.clear()
            self.assertEqual((self.ler(aba), aba.visitas), ("parado até alguém olhar", []))
        self.assertEqual((len(self.avisos), self.guardados()), (len(casos), []))

    def test_resposta_429_para(self):
        class Limitada(Aba):
            def goto(self, endereco, **resto):
                super().goto(endereco, **resto)
                for ouvinte in self.ouvintes:
                    ouvinte(type("R", (), {"status": 429, "url": "https://x.com/i/api"})())

        self.assertEqual(self.ler(Limitada({"ana": [bruto(10000)]})), "parou")

    def test_tela_sem_post_nem_estado_vazio_para(self):
        self.assertEqual(self.ler(Aba({})), "parou")

    def test_perfil_suspenso_nao_derruba_os_outros(self):
        aba = Aba({}, vazio="Account suspended", fora="Account suspended")
        self.assertEqual((self.ler(aba), aba.visitas), ("ok", ["ana", "bia"]))

    def test_chrome_ocupado_carga_pausa_e_post_na_hora_esperam_e_adiam(self):
        def ocupado():
            with refs_x._chrome_livre(self.persona / "chrome.lock") as livre:
                self.assertTrue(livre)
                aba = Aba({"ana": [bruto(10000)]})
                return self.ler(aba), aba.visitas

        self.assertEqual(ocupado(), ("adiado", []))
        self.carga = 11.0
        self.assertEqual(self.ler(Aba({})), "adiado")
        self.carga = 1.0
        self.reservar(AGORA + timedelta(minutes=9))
        self.assertEqual(self.ler(Aba({})), "adiado")
        self.reservar(AGORA + timedelta(hours=4))
        (self.persona / "referencias-x").mkdir(exist_ok=True)
        (self.persona / "referencias-x/PAUSA").touch()
        self.assertEqual(self.ler(Aba({})), "adiado")
        self.assertEqual((len(self.avisos), (self.persona / "robo-coleta/PARADO").exists()), (4, False))


class Campos(unittest.TestCase):
    def post(self, **troca):
        return refs_x_campos.post(bruto(12345, **troca), "Ana", "2026-12-27T09:30:00+00:00")

    def test_numero_que_a_pagina_nao_mostra_fica_nulo(self):
        achados = self.post(metricas="12 replies, 1,234 likes, 9 bookmarks, 12,345 views")["numeros"]
        self.assertEqual(achados, {"respostas": 12, "reposts": None, "curtidas": 1234, "salvos": 9, "visualizacoes": 12345})
        self.assertEqual(self.post(metricas="3 respostas, 2 reposts, 1 curtida")["numeros"]["respostas"], 3)
        self.assertEqual((refs_x_campos.numero("12,3 mil Seguidores"), refs_x_campos.numero("1.2M"), refs_x_campos.numero("")), (12300, 1200000, None))

    def test_texto_quebrado_cortado_e_formatos(self):
        item = self.post(texto="1/ primeiro\n\nsegundo bloco", cortado=True)
        self.assertEqual((item["texto"], item["texto_inteiro"], item["formato"]), ("1/ primeiro\n\nsegundo bloco", False, "thread"))
        self.assertEqual(item["thread"], {"parte": 1, "primeira": "https://x.com/ana/status/12345"})
        casos = {"artigo": {"artigo": "Título"}, "enquete": {"enquete": True}, "video": {"video": True, "duracao": "1:05"}, "texto": {}}
        casos |= {"imagem": {"alts": ["Image"]}, "citacao": {"citado": {"autor": "@b", "texto": "x"}}, "cartao-de-link": {"cartao": True}}
        for formato, troca in casos.items():
            self.assertEqual(self.post(**troca)["formato"], formato)

    def test_endereco_estranho_nao_entra(self):
        self.assertIsNone(refs_x_campos.post(bruto(1, link='/a"]/status/12345'), "a", ""))


ARTIGO = """<article data-testid="tweet">
<div data-testid="socialContext">Pinned</div>
<div data-testid="User-Name"><a href="/ana"><span>Ana</span></a><a href="/ana/status/12345"><time datetime="2026-12-20T10:00:00.000Z">Dec 20</time></a></div>
<div data-testid="tweetText"><span>linha um
linha dois </span><img alt="🙂"><br><a href="/x">@outro</a></div>
<a data-testid="tweet-text-show-more-link">Show more</a>
<div data-testid="tweetPhoto"><img alt="um gráfico"></div>
<div role="link"><div data-testid="User-Name"><span>Bia</span><span>@bia</span></div><div data-testid="tweetText">citado</div>
<div data-testid="tweetPhoto"><img alt="do citado"></div></div>
<div role="group" aria-label="2 replies, 30 likes"></div></article>"""
PERFIL = f"""<nav><a data-testid="AppTabBar_Profile_Link" href="/fromvinicius">Profile</a></nav>
<div data-testid="UserDescription">rate limit na bio</div><a href="/ana/verified_followers">1,234 Followers</a>{ARTIGO}"""


@unittest.skipUnless(NAVEGADOR, "sem playwright ou Chrome")
class PaginaFalsa(unittest.TestCase):
    def test_o_extrator_le_a_arvore_sem_clicar(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as motor:
            navegador = motor.chromium.launch(executable_path=NAVEGADOR)
            aba = navegador.new_page()
            aba.route("**/*", lambda rota: rota.fulfill(body=PERFIL, content_type="text/html; charset=utf-8"))
            aba.goto("https://x.com/ana")
            aba.evaluate("() => { window.cliques = 0; document.addEventListener('click', () => window.cliques++, true) }")
            visto, achado = aba.evaluate(refs_x_pagina.PAGINA), aba.evaluate(refs_x_pagina.ARTIGOS)[0]
            cliques = aba.evaluate("() => window.cliques")
            navegador.close()
        item = refs_x_campos.post(achado, "ana", "")
        self.assertEqual((item["texto"], item["texto_inteiro"], item["fixado"]), ("linha um\nlinha dois 🙂\n@outro", False, True))
        self.assertEqual((item["imagens"], item["citado"]), ({"quantas": 1, "alts": ["um gráfico"]}, {"autor": "@bia", "texto": "citado"}))
        self.assertEqual((item["numeros"]["respostas"], item["numeros"]["curtidas"], item["numeros"]["reposts"]), (2, 30, None))
        self.assertEqual((visto["conta"], refs_x_campos.numero(visto["seguidores"]), cliques), ("/fromvinicius", 1234, 0))
        self.assertNotIn("rate limit", visto["fora"])


if __name__ == "__main__":
    unittest.main()
