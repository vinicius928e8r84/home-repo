import importlib.util
import json
import shutil
import unittest
from datetime import timedelta

from scripts.coletor import (
    candidatos_x,
    rascunhos_x,
    refs_x_campos,
    refs_x_pagina,
    rotina_vps,
)
from scripts.coletor.test_leitor_vps import AGORA, Aba, Base, bruto

NAVEGADOR = shutil.which("google-chrome") if importlib.util.find_spec("playwright") else None


class Rascunhos(Base):
    def guardar(self):
        def linha(chave, texto, horas, curtidas):
            secao, numero, autor = chave.split()
            data = (AGORA - timedelta(hours=horas)).isoformat()
            base = {"id": f"x-robo:{secao}:{numero}", "fonte": "x-robo", "secao": secao, "autor": autor, "texto": texto, "data": data}
            return base | {"link": f"https://x.com/{autor}/status/{numero}", "numeros": {"curtidas": curtidas}, "visto_em": data}

        linhas = [linha("marcados 1 ana", "agentes rodando sozinhos", 2, 10), linha("marcados 2 ana", "bom dia", 30, 1)]
        linhas += [linha("marcados 3 ana", "outro dia qualquer", 40, 1), linha("marcados 4 bia", "meus agentes falharam", 5, 3)]
        linhas += [linha("seguindo 5 caio", "agentes por todo lado", 3, 0), linha("marcados 6 duda", "assunto velho", 100, 99)]
        linhas += [linha("bookmarks 7 eva", "como montar agentes", 10, 0)]
        (self.persona / "bruto").mkdir(exist_ok=True)
        (self.persona / "bruto/x-robo.jsonl").write_text("".join(json.dumps(r) + "\n" for r in linhas), encoding="utf-8")

    def test_regra_escolhe_sininho_fresco_acima_do_normal_e_assunto_de_duas_pessoas(self):
        self.guardar()
        escolha = candidatos_x.escolher(self.persona, AGORA)
        self.assertEqual([c["link"][-1] for c in escolha["respostas"]], ["1", "4"])
        self.assertEqual([c["link"][-1] for c in escolha["citacoes"]], ["2", "3"])
        [assunto] = escolha["assuntos"]
        self.assertEqual((assunto["termo"], assunto["pessoas"], assunto["reforco"], assunto["quente"], assunto["cruza_com_ele"]), ("agentes", 2, 1, True, True))

    def test_lote_guarda_rascunho_com_link_e_recusa_o_que_tem_link_ou_arroba(self):
        self.guardar()
        pedidos = []

        def perguntar(pedido):
            pedidos.append(pedido)
            resposta = {"respostas": [{"n": 0, "texto": "quantos falharam?"}, {"n": 1, "texto": "veja https://x"}, {"n": 9, "texto": "fora"}]}
            return json.dumps(resposta | {"citacoes": [{"n": 0, "texto": "@ana isso"}], "ideias": [{"n": 0, "pergunta": "O que quebrou?"}]})

        self.assertEqual(rascunhos_x.lote(self.persona, AGORA, perguntar), {"respostas": 1, "citacoes": 0, "ideias": 1})
        dia = json.loads((self.persona / "robo-coleta/rascunhos/2026-12-27.json").read_text(encoding="utf-8"))
        self.assertEqual(dia["respostas"], [{"link": "https://x.com/ana/status/1", "texto": "quantos falharam?"}])
        self.assertEqual(rascunhos_x.lote(self.persona, AGORA + timedelta(hours=1), perguntar), {})
        for horas in (3, 6, 9, 12):
            rascunhos_x.lote(self.persona, AGORA + timedelta(hours=horas), perguntar)
        self.assertLessEqual(len(pedidos), rascunhos_x.LOTES_DO_DIA)

    def test_sem_candidato_nao_chama_o_modelo_e_falha_do_modelo_nao_desliga_a_rotina(self):
        self.assertEqual(rascunhos_x.lote(self.persona, AGORA, self.fail), {})
        self.modelo.side_effect = OSError("teto")
        self.agora = AGORA.replace(hour=13)
        self.reservar(AGORA + timedelta(days=2))
        self.assertEqual(rotina_vps.rodada(self.persona, self.mundo(Aba()), self.fail, lambda: 0.0), "ok")
        self.assertFalse((self.persona / "robo-coleta/PARADO").exists())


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
