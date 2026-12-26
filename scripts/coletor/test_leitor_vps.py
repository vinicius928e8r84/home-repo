import importlib.util
import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import (
    leitor_vps,
    refs_x_campos,
    refs_x_pagina,
    robo_x,
    rotina_vps,
    vps_chrome,
)

AGORA = datetime(2026, 12, 27, 9, 30, tzinfo=UTC)
NAVEGADOR = shutil.which("google-chrome") if importlib.util.find_spec("playwright") else None
MONTAR = "scripts.coletor.robo_x_assuntos.montar"
AVISO = "New post notifications for Ana and 2 others"


def bruto(numero, autor="ana", **troca):
    base = {"link": f"/{autor}/status/{numero}", "data": "2026-12-26T10:00:00.000Z", "texto": "um post", "cortado": False, "contexto": ""}
    base |= {"resposta": False, "fio": False, "artigo": None, "metricas": "", "alts": [], "video": False, "duracao": "", "anuncio": False}
    return base | {"cartao": False, "enquete": False, "citado": None} | troca


def pagina(**troca):
    base = {"fora": "Home Explore", "conta": "/fromvinicius", "login": False, "captcha": False, "caixa": False, "vazio": ""}
    return base | {"seguidores": "12.3K Followers", "destaques": False} | troca


class Alvo:
    def __init__(self, aba, nome, quantos=1):
        self.aba, self.nome, self.quantos = aba, nome, quantos

    def count(self):
        return self.quantos

    @property
    def first(self):
        return self

    def filter(self, **_):
        return Alvo(self.aba, "aviso", int(self.aba.tem_aviso))

    def get_by_text(self, _):
        return self

    def inner_text(self):
        return self.aba.texto_do_aviso

    def click(self, **_):
        self.aba.cliques.append(self.nome)
        if self.nome == "aviso":
            self.aba.onde = "marcados"

    def screenshot(self, **_):
        return b"jpg"


class Aba:
    def __init__(self, telas=None, estado=None, tem_aviso=True):
        self.telas = telas if telas is not None else dia_comum()
        self.estado, self.tem_aviso = estado or {}, tem_aviso
        self.texto_do_aviso = AVISO
        self.url, self.onde, self.visitas, self.cliques, self.ouvintes, self.mouse = "", "", [], [], [], self

    def on(self, _, ouvinte):
        self.ouvintes.append(ouvinte)

    def goto(self, endereco, **_):
        self.url, self.onde = endereco, endereco.removeprefix("https://x.com/")
        self.visitas.append(self.onde)

    def wait_for_selector(self, *_, **__):
        pass

    def wheel(self, *_):
        pass

    def evaluate(self, roteiro):
        if roteiro == refs_x_pagina.PAGINA:
            return pagina(**self.estado)
        return self.telas.get(self.onde, [])

    def locator(self, seletor):
        return Alvo(self, seletor)

    def get_by_role(self, _, name):
        return Alvo(self, name.pattern)


def dia_comum():
    return {
        "marcados": [bruto(100001), bruto(100002, "bia"), bruto(100003, "fromvinicius"), bruto(100004, anuncio=True)],
        "i/bookmarks": [bruto(200000 + n, "caio") for n in range(30)],
        "home": [bruto(300000 + n, "duda") for n in range(50)],
        "fromvinicius": [bruto(400001, "fromvinicius", metricas="3 replies, 900 views"), bruto(400002, "eva", contexto="x reposted")],
        "rui": [bruto(500000 + n, "rui") for n in range(25)],
    }


class Base(unittest.TestCase):
    def setUp(self):
        raiz = tempfile.TemporaryDirectory()
        self.addCleanup(raiz.cleanup)
        self.persona = Path(raiz.name)
        (self.persona / "fuso.txt").write_text("America/Fortaleza\n", encoding="utf-8")
        lista = self.persona / "posts/referencias-imagem/perfis-x.md"
        lista.parent.mkdir(parents=True)
        lista.write_text("- https://x.com/rui (nota)\n", encoding="utf-8")
        self.reservar(AGORA + timedelta(hours=4))
        self.avisos, self.aberturas, self.carga, self.agora, self.enderecos = [], [], 1.0, AGORA, []
        montar = mock.patch(MONTAR, return_value=2)
        self.montar = montar.start()
        self.addCleanup(montar.stop)

    def reservar(self, quando, arquivo="fila.json"):
        dados = {"posts": [{"quando": quando.isoformat()}]} if arquivo == "fila.json" else {"agente": {"quando": quando.isoformat()}}
        (self.persona / "posts" / arquivo).write_text(json.dumps(dados), encoding="utf-8")

    def mundo(self, aba):
        @contextmanager
        def navegador(endereco):
            self.enderecos.append(endereco)
            self.aberturas.append("abriu")
            try:
                yield aba
            finally:
                self.aberturas.append("fechou")

        return vps_chrome.Mundo(self.avisos.append, lambda _: None, lambda: self.agora, lambda: self.carga, self.persona / "tranca", navegador)

    def ler(self, aba):
        return leitor_vps.ler(self.persona, self.mundo(aba))

    def jsonl(self, caminho):
        arquivo = self.persona / caminho
        return [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines()] if arquivo.exists() else []


class Visita(Base):
    def test_o_dia_inteiro_sininho_primeiro_e_cada_parte_solta_o_chrome(self):
        aba = Aba()
        self.assertEqual(self.ler(aba), "ok")
        self.assertEqual(aba.visitas, ["notifications", "i/bookmarks", "home", "fromvinicius", "rui"])
        self.assertEqual(self.aberturas, ["abriu", "fechou"] * 5)
        secoes = [r["secao"] for r in self.jsonl("bruto/x-robo.jsonl")]
        self.assertEqual({s: secoes.count(s) for s in robo_x.TETOS}, {"marcados": 2, "bookmarks": 20, "seguindo": 40})
        meus = self.jsonl("robo-coleta/meus-posts.jsonl")
        self.assertEqual([(r["numeros"]["respostas"], r["numeros"]["visualizacoes"], r["seguidores"]) for r in meus], [(3, 900, 12300)])
        self.assertEqual(len(self.jsonl("referencias-x/posts.jsonl")), 20)
        self.assertIn("marcados 2, bookmarks 20, seguindo 40, meus 1; perfis 1 (20 posts); ganchos 2", self.avisos[-1])

    def test_so_clica_no_aviso_do_sininho_e_na_aba_seguindo(self):
        aba = Aba()
        self.ler(aba)
        self.assertEqual(aba.cliques, ["aviso", r"^(Following|Seguindo)$", r"^(Following|Seguindo)$", r"^(Recent|Recentes)$"])

    def test_uma_visita_por_dia_e_o_pc_nao_repete(self):
        self.ler(Aba())
        aba = Aba()
        self.assertEqual((self.ler(aba), aba.visitas), ("já houve visita hoje", []))
        self.assertEqual(robo_x.motivo_para_pular(self.persona, AGORA, "2026-12-27"), "já houve visita hoje")

    def test_visita_do_pc_no_dia_impede_a_da_vps(self):
        (self.persona / "robo-coleta").mkdir()
        (self.persona / "robo-coleta/visitas.json").write_text('[{"dia": "2026-12-27", "resultado": "ok"}]', encoding="utf-8")
        aba = Aba()
        self.assertEqual((self.ler(aba), aba.visitas), ("já houve visita hoje", []))

    def test_bookmarks_param_no_primeiro_conhecido(self):
        self.ler(Aba())
        telas = dia_comum()
        telas["i/bookmarks"] = [bruto(200900, "caio"), bruto(200000, "caio"), bruto(200901, "caio")]
        self.agora = AGORA + timedelta(days=1)
        self.reservar(self.agora + timedelta(hours=4))
        self.ler(Aba(telas))
        novos = [r["id"] for r in self.jsonl("bruto/x-robo.jsonl") if r["secao"] == "bookmarks"][20:]
        self.assertEqual(novos, ["x-robo:bookmarks:200900"])

    def test_sem_aviso_de_post_novo_segue_sem_erro(self):
        aba = Aba(tem_aviso=False)
        self.assertEqual(self.ler(aba), "ok")
        self.assertIn("marcados 0,", self.avisos[-1])


class Travas(Base):
    def test_cada_sinal_para_tudo_e_nao_volta(self):
        casos = ({"fora": "Rate limit exceeded"}, {"captcha": True}, {"login": True}, {"conta": "/outra"}, {"conta": ""}, {"caixa": True})
        for estado in casos:
            (self.persona / "robo-coleta/PARADO").unlink(missing_ok=True)
            (self.persona / "robo-coleta/leitura-vps.json").unlink(missing_ok=True)
            (self.persona / "robo-coleta/visitas.json").unlink(missing_ok=True)
            aba = Aba(estado=estado)
            self.assertEqual((self.ler(aba), aba.visitas, aba.cliques), ("parou", ["notifications"], []), estado)
            aba.visitas.clear()
            self.assertEqual((self.ler(aba), aba.visitas), ("parado até alguém olhar", []))
        self.assertEqual((len(self.avisos), self.jsonl("bruto/x-robo.jsonl")), (len(casos), []))
        self.assertFalse((self.persona / "posts/PARADO-site").exists())

    def test_429_e_tela_sem_nada_param(self):
        class Limitada(Aba):
            def goto(self, endereco, **resto):
                super().goto(endereco, **resto)
                for ouvinte in self.ouvintes:
                    ouvinte(type("R", (), {"status": 429, "url": "https://x.com/i/api"})())

        self.assertEqual(self.ler(Limitada()), "parou")
        (self.persona / "robo-coleta/PARADO").unlink()
        self.agora = AGORA + timedelta(days=1)
        self.reservar(self.agora + timedelta(hours=4))
        self.assertEqual(self.ler(Aba({})), "parou")

    def test_chrome_ocupado_carga_e_post_marcado_adiam_sem_abrir(self):
        with vps_chrome._chrome_livre(self.persona / "tranca") as livre:
            self.assertTrue(livre)
            self.assertEqual(self.ler(Aba()), "adiado")
        self.carga = 11.0
        self.assertEqual(self.ler(Aba()), "adiado")
        self.carga = 1.0
        for arquivo in ("fila.json", "robo-pc.json"):
            self.reservar(AGORA + timedelta(hours=4))
            self.reservar(AGORA + timedelta(minutes=9), arquivo)
            self.assertEqual(self.ler(Aba()), "adiado", arquivo)
        self.assertEqual((self.aberturas, (self.persona / "robo-coleta/PARADO").exists()), ([], False))

    def test_post_que_chega_no_meio_solta_o_chrome_e_a_retomada_nao_repete(self):
        teste = self

        class NaHora(Aba):
            def evaluate(self, roteiro):
                if self.onde == "i/bookmarks":
                    teste.reservar(AGORA + timedelta(minutes=5), "robo-pc.json")
                return super().evaluate(roteiro)

        self.assertEqual((self.ler(NaHora()), self.aberturas[-1]), ("adiado", "fechou"))
        self.reservar(AGORA + timedelta(hours=4), "robo-pc.json")
        aba = Aba()
        self.assertEqual((self.ler(aba), aba.visitas[0]), ("ok", "i/bookmarks"))


class Rotina(Base):
    def setUp(self):
        super().setUp()
        self.agora = AGORA.replace(hour=13)
        self.reservar(AGORA + timedelta(days=2))

    def rodada(self, aba):
        self.desligados = getattr(self, "desligados", [])
        return rotina_vps.rodada(self.persona, self.mundo(aba), lambda: self.desligados.append("timer"), lambda: 0.0)

    def test_sininho_toda_vez_e_o_resto_um_por_rodada(self):
        partes = []
        for minutos in (0, 30, 60, 90, 120):
            self.agora = AGORA.replace(hour=10) + timedelta(minutes=minutos)
            antes = len(self.enderecos)
            self.assertEqual(self.rodada(Aba()), "ok")
            partes.append(len(self.enderecos) - antes)
        self.assertEqual(partes, [2, 2, 2, 1, 1])
        self.assertEqual(rotina_vps.devidas({"meus": 1, "bookmarks": 1, "seguindo": 1}, 19), ["marcados", "meus"])
        self.assertEqual(rotina_vps.devidas({"meus": 2, "bookmarks": 1, "seguindo": 1}, 22), ["marcados"])
        self.assertEqual((self.avisos, self.montar.call_count, self.jsonl("referencias-x/posts.jsonl")), ([], 0, []))

    def test_sem_novidade_nao_abre_mais_nada(self):
        self.rodada(Aba())
        self.agora += timedelta(minutes=30)
        aba = Aba()
        self.rodada(aba)
        self.assertNotIn("aviso", aba.cliques)
        self.agora += timedelta(minutes=30)
        aba = Aba()
        aba.texto_do_aviso = "New post notifications for Bia"
        self.rodada(aba)
        self.assertIn("aviso", aba.cliques)

    def test_aviso_igual_e_reaberto_depois_de_tres_horas_e_para_no_conhecido(self):
        self.rodada(Aba())
        telas = dia_comum()
        telas["marcados"] = [bruto(100009, "ana"), bruto(100001), bruto(100010, "bia")]
        self.agora += timedelta(hours=3)
        aba = Aba(telas)
        self.rodada(aba)
        novos = [r["id"] for r in self.jsonl("bruto/x-robo.jsonl") if r["secao"] == "marcados"]
        self.assertEqual(novos, ["x-robo:marcados:100001", "x-robo:marcados:100002", "x-robo:marcados:100009"])

    def test_aviso_na_tela_desliga_a_rotina_e_nao_tenta_de_novo(self):
        self.assertEqual(self.rodada(Aba(estado={"captcha": True})), "parou")
        aba = Aba()
        self.assertEqual((self.rodada(aba), aba.visitas, self.desligados, len(self.avisos)), ("parado até alguém olhar", [], ["timer"], 1))

    def test_post_perto_sai_da_frente_calado_e_de_noite_nada(self):
        self.reservar(self.agora + timedelta(minutes=5), "robo-pc.json")
        self.assertEqual((self.rodada(Aba()), self.avisos, self.aberturas), ("adiado", [], []))
        self.agora = AGORA.replace(hour=3)
        self.assertEqual(self.rodada(Aba()), "fora do horário")
        self.assertIn("marcados: 0 visitas, 0 s cada, 0.0 novos por visita, 1 adiadas", rotina_vps.resumo(self.persona))


class Porta(unittest.TestCase):
    def entrar(self, estado, aberta):
        porta = mock.patch.object(vps_chrome, "porta_aberta", return_value=aberta)
        with mock.patch.object(vps_chrome, "login_sh", return_value=estado) as login, porta, vps_chrome._porta():
            pass
        return [chamada.args[0] for chamada in login.call_args_list]

    def test_sem_login_para_e_com_a_pagina_ligada_adia_sem_abrir(self):
        with self.assertRaises(vps_chrome.Adiar):
            self.entrar("logado no X: sim\npágina: active", False)
        with self.assertRaises(vps_chrome.Parar):
            self.entrar("logado no X: não\npágina: inactive", False)

    def test_so_fecha_a_porta_que_ele_mesmo_abriu(self):
        estado = "logado no X: sim\npágina: inactive"
        self.assertEqual(self.entrar(estado, True), ["estado"])
        self.assertEqual(self.entrar(estado, False), ["estado", "abrir-porta", "fechar-porta"])

    def test_usa_a_aba_fixa_sem_fechar_e_devolve_ao_lugar(self):
        fixa = mock.Mock(url="https://x.com/notifications")
        contexto = mock.Mock(pages=[fixa])
        with vps_chrome._aba(contexto, "notifications") as aba:
            self.assertIs(aba, fixa)
            fixa.url = "https://x.com/i/timeline"
        fixa.goto.assert_called_once_with("https://x.com/notifications", wait_until="domcontentloaded")
        with vps_chrome._aba(contexto, "") as outra:
            self.assertIs(outra, contexto.new_page.return_value)
        outra.close.assert_called_once()
        fixa.close.assert_not_called()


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
ESTREITA = """<button data-testid="SideNav_AccountSwitcher_Button"><div data-testid="UserAvatar-Container-fromvinicius"></div></button>
<div role="dialog">termos novos</div>"""


@unittest.skipUnless(NAVEGADOR, "sem playwright ou Chrome")
class PaginaFalsa(unittest.TestCase):
    def abrir(self, motor, corpo):
        navegador = motor.chromium.launch(executable_path=NAVEGADOR)
        aba = navegador.new_page()
        aba.route("**/*", lambda rota: rota.fulfill(body=corpo, content_type="text/html; charset=utf-8"))
        aba.goto("https://x.com/ana")
        return aba

    def test_o_extrator_le_a_arvore_sem_clicar(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as motor:
            aba = self.abrir(motor, PERFIL)
            aba.evaluate("() => { window.cliques = 0; document.addEventListener('click', () => window.cliques++, true) }")
            visto, achado = aba.evaluate(refs_x_pagina.PAGINA), aba.evaluate(refs_x_pagina.ARTIGOS)[0]
            cliques = aba.evaluate("() => window.cliques")
            estreita = self.abrir(motor, ESTREITA).evaluate(refs_x_pagina.PAGINA)
        item = refs_x_campos.post(achado, "ana", "")
        self.assertEqual((item["texto"], item["texto_inteiro"], item["fixado"]), ("linha um\nlinha dois 🙂\n@outro", False, True))
        self.assertEqual((item["imagens"], item["citado"]), ({"quantas": 1, "alts": ["um gráfico"]}, {"autor": "@bia", "texto": "citado"}))
        self.assertEqual((item["numeros"]["respostas"], item["numeros"]["curtidas"], item["numeros"]["reposts"]), (2, 30, None))
        self.assertEqual((visto["conta"], refs_x_campos.numero(visto["seguidores"]), visto["caixa"], cliques), ("/fromvinicius", 1234, False, 0))
        self.assertNotIn("rate limit", visto["fora"])
        self.assertEqual((estreita["conta"], estreita["caixa"]), ("/fromvinicius", True))


if __name__ == "__main__":
    unittest.main()
