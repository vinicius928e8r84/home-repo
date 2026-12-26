import json
import os
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from scripts.posts_x import fila, pacote_tela, redes, youtube, youtube_exemplo
from scripts.posts_x.test_tela_pagina import desenho
from scripts.video.publicar import pacote as pacotes

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FOTOS = os.environ.get("FOTOS_DA_TELA")
CELULAR, COMPUTADOR = {"width": 390, "height": 844}, {"width": 1440, "height": 900}
CORES = ((20, 90, 60), (240, 90, 40), (20, 60, 140))
FURO = '<img src=x onerror="window.furo = 1"> & "aspas"'
RESPIRO = 500


def capa(n, curto):
    return desenho(CORES[n], *((540, 960) if curto else (1280, 720)))


@unittest.skipUnless(sync_playwright, "playwright não instalado: roda no CI")
class TelaDoYoutube(unittest.TestCase):
    APARELHO = CELULAR

    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.navegador = cls.playwright.webkit.launch()
        cls.addClassCleanup(cls.navegador.close)

    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        for onde, nome, valor in ((pacotes, "problemas", []), (pacotes, "problemas_da_miniatura", []), (redes, "ligada", True)):
            troca = mock.patch.object(onde, nome, return_value=valor)
            troca.start()
            self.addCleanup(troca.stop)
        self.raiz = Path(temporaria.name)
        self.pasta = youtube_exemplo.montar(self.raiz, datetime.now().astimezone(), capa)
        self.servidor = pacote_tela.servidor(self.pasta, 0)
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.abrir()

    def abrir(self):
        self.contexto = self.navegador.new_context(viewport=self.APARELHO, has_touch=self.APARELHO is CELULAR)
        self.addCleanup(self.contexto.close)
        erros = []
        self.contexto.on("weberror", lambda erro: erros.append(str(erro.error)))
        self.addCleanup(lambda: self.assertEqual(erros, []))
        self.pagina = self.contexto.new_page()
        self.pagina.set_default_timeout(8000)
        self.recarregar()

    def recarregar(self):
        self.pagina.goto(f"http://127.0.0.1:{self.servidor.server_port}/youtube/")
        self.pagina.wait_for_selector(".barra")
        self.pagina.wait_for_timeout(RESPIRO)

    def foto(self, nome):
        largura = self.pagina.evaluate("document.documentElement.scrollWidth")
        self.assertEqual(largura, self.APARELHO["width"])
        if FOTOS:
            Path(FOTOS).mkdir(parents=True, exist_ok=True)
            self.pagina.wait_for_timeout(300)
            self.pagina.screenshot(path=f"{FOTOS}/yt-{nome}-{self.APARELHO['width']}.png")

    def posts(self):
        return sorted(fila.ler(self.pasta)["posts"], key=lambda p: p["quando"])

    def mudar(self, n, **campos):
        numero, estado = self.posts()[n]["id"], fila.ler(self.pasta)
        next(p for p in estado["posts"] if p["id"] == numero).update(campos)
        fila.gravar(estado, self.pasta)

    def ordem(self):
        return self.pagina.text_content(".mando")

    def aviso(self, texto):
        self.pagina.wait_for_selector(f"#aviso:has-text('{texto}')")
        self.pagina.wait_for_timeout(RESPIRO)

    def focar(self, n):
        self.pagina.click("[data-a=lista]")
        self.pagina.click(f"[data-a=focar][data-id='{self.posts()[n]['id']}']")
        self.pagina.wait_for_timeout(RESPIRO)

    def test_um_toque_marca_com_o_que_esta_na_tela(self):
        self.assertIn("Sobe com o par 1", self.ordem())
        self.assertIn("Teste A/B com os pares 1, 2 e 3, quando o canal liberar", self.ordem())
        self.assertIn("ainda não liberado", self.pagina.text_content(".regra"))
        self.assertEqual(self.pagina.locator(".mando .principal").count(), 1)
        self.foto("longo")
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado: abre amanhã, 12:30, com o par 1")
        self.assertEqual((self.posts()[0]["estado"], self.posts()[0]["escolha"]), ("aprovado", {"par": 0, "teste": [0, 1, 2]}))
        self.foto("depois-do-sim")

    def test_escolher_qual_sobe_e_quais_entram_no_teste(self):
        self.pagina.click("[data-a=par][data-n='1']")
        self.assertIn("capa-1", self.pagina.get_attribute(".capa", "src"))
        self.assertIn("Sobe com o par 1", self.ordem())
        self.pagina.click("[data-a=primeiro]")
        self.assertTrue(self.pagina.is_disabled("[data-a=teste]"))
        self.pagina.click("[data-a=par][data-n='2']")
        self.pagina.click("[data-a=teste]")
        self.assertIn("Fora", self.pagina.text_content("[data-a=par][data-n='2']"))
        self.assertIn("os pares 1 e 2", self.ordem())
        self.foto("escolhido")
        self.recarregar()
        self.assertIn("Sobe com o par 2", self.ordem())
        self.pagina.click("[data-a=marcar]")
        self.aviso("com o par 2")
        post = self.posts()[0]
        self.assertEqual((post["escolha"], post["titulo"]), ({"par": 1, "teste": [0, 1]}, youtube_exemplo.TITULOS[1]))

    def test_liberado_no_canal_muda_a_frase(self):
        (self.pasta / youtube.LIBERADO).touch()
        self.recarregar()
        self.assertNotIn("liberar", self.ordem())
        self.assertIn("é ligado no YouTube Studio", self.pagina.text_content(".regra"))

    def test_short_escolhe_a_capa_sem_falar_em_teste(self):
        self.focar(1)
        self.pagina.click("[data-a=par][data-n='2']")
        self.assertIn("Com a capa 3", self.ordem())
        self.assertNotIn("teste", self.pagina.inner_text("#app").lower())
        self.foto("short")
        self.pagina.click("[data-a=marcar]")
        self.aviso("com a capa 3")
        self.assertEqual(self.posts()[1]["escolha"], {"par": 2, "teste": [2]})

    def test_a_capa_votada_ja_abre_marcada(self):
        self.mudar(1, capa_votada=self.posts()[1]["capas"][1])
        self.recarregar()
        self.focar(1)
        self.assertIn("Esta", self.pagina.text_content("[data-a=par][data-n='1']"))
        self.assertIn("Com a capa 2", self.ordem())
        self.assertIn("Marcar para", self.pagina.text_content("[data-a=marcar]"))
        self.foto("short-votado")

    def test_short_sem_capas_nao_mostra_escolha(self):
        self.focar(2)
        self.assertEqual(self.pagina.locator(".pares").count(), 0)
        self.foto("short-sem-capa")
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado")
        self.assertNotIn("escolha", self.posts()[2])

    def test_toque_duplo_marca_um_so(self):
        botao = self.pagina.locator("[data-a=marcar]").bounding_box()
        x, y = botao["x"] + 40, botao["y"] + 20
        for _ in range(3):
            self.pagina.mouse.click(x, y)
        self.aviso("Marcado")
        self.assertEqual([p["estado"] for p in self.posts()], ["aprovado", "rascunho", "rascunho"])

    def test_desfazer_o_sim_e_tirar_da_agenda(self):
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado")
        self.pagina.click("[data-a=desfazer]")
        self.aviso("Desfeito")
        self.assertEqual(self.posts()[0]["estado"], "rascunho")
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado")
        self.focar(0)
        self.foto("marcado")
        self.pagina.click("[data-a=tirar]")
        self.aviso("Fora da agenda")
        self.assertEqual(self.posts()[0]["estado"], "rascunho")

    def test_notas_no_par_na_fala_e_na_descricao_vao_juntas(self):
        self.pagina.click("[data-a=anotar][data-alvo=par-0]")
        self.foto("nota")
        self.pagina.click("[data-a=pronta] >> nth=1")
        self.pagina.wait_for_timeout(RESPIRO)
        self.pagina.click("[data-a=anotar][data-alvo=fala-20]")
        self.pagina.fill("textarea", FURO)
        self.pagina.click("#escrever .principal")
        self.pagina.wait_for_timeout(RESPIRO)
        self.pagina.click("[data-a=aba][data-nome=descricao]")
        self.pagina.click("[data-a=anotar][data-alvo=descricao-4]")
        self.pagina.click("[data-a=pronta] >> nth=0")
        self.pagina.wait_for_timeout(RESPIRO)
        self.assertEqual(self.pagina.locator("[data-a=marcar]").count(), 0)
        self.foto("com-notas")
        self.pagina.click("text=Mandar 3 notas e refazer")
        self.aviso("Notas mandadas")
        self.assertEqual([n["texto"] for n in self.posts()[0]["notas_do_dono"]], ["Não chama", FURO, "Longa demais"])
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))
        self.focar(0)
        self.assertIn("Sendo refeito", self.ordem())
        self.foto("sendo-refeito")
        self.pagina.click("[data-a=trazer]")
        self.aviso("De volta para decidir")

    def test_anotar_algo_marcado_avisa_o_que_perde(self):
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado")
        self.focar(0)
        self.pagina.click("[data-a=anotarAqui]")
        self.assertIn("tira da agenda e perde amanhã, 12:30", self.pagina.text_content("#folha"))
        self.pagina.click("[data-a=pronta] >> nth=0")
        self.pagina.wait_for_timeout(RESPIRO)
        self.pagina.click("[data-a=mandarNotas]")
        self.aviso("Saiu da agenda, perdeu amanhã, 12:30")
        self.assertEqual(self.posts()[0]["estado"], "rascunho")

    def test_recusar_desfazer_e_depois(self):
        self.pagina.click("[data-a=recusar]")
        self.aviso("Recusado")
        self.assertEqual(self.posts()[0]["estado"], "recusado")
        self.pagina.click("[data-a=desfazer]")
        self.aviso("Desfeito")
        self.assertEqual(self.posts()[0]["estado"], "rascunho")
        self.pagina.click("[data-a=depois]")
        self.pagina.wait_for_timeout(RESPIRO)
        self.assertIn("a capa 1", self.ordem())
        self.assertIn("Faltam 3", self.pagina.text_content(".barra"))

    def test_pagina_velha_nao_marca(self):
        (self.raiz / "longo/capa-2.png").write_bytes(desenho((200, 0, 0), 1280, 720))
        self.pagina.click("[data-a=marcar]")
        self.aviso("mudou depois que a tela abriu")
        self.assertEqual(self.posts()[0]["estado"], "rascunho")
        self.pagina.click("[data-a=marcar]")
        self.aviso("Marcado")

    def test_cada_estado_diz_o_que_e(self):
        ditos = {"enviando": "Saindo", "duvida": "não vou repetir sozinho", "publicado": "Saiu", "recusado": "Recusado", "parado": "exemplo de falha"}
        for estado, frase in ditos.items():
            with self.subTest(estado):
                self.mudar(0, estado=estado, links=["https://youtu.be/x"], aviso="exemplo de falha")
                self.contexto.close()
                self.abrir()
                self.focar(0)
                self.assertIn(frase, self.ordem())
                self.assertEqual(self.pagina.locator("[data-a=marcar]").count(), int(estado == "parado"))
                self.foto(estado)

    def test_sem_nada_na_fila(self):
        fila.gravar(fila.ler(self.pasta) | {"posts": []}, self.pasta)
        self.recarregar()
        self.assertIn("Nada para decidir", self.pagina.text_content("#app"))
        self.foto("vazio")

    def test_sem_internet_escolhe_mas_nao_marca(self):
        self.contexto.route("**/dados.json", lambda rota: rota.abort())
        self.pagina.evaluate("window.dispatchEvent(new Event('offline'))")
        self.pagina.wait_for_selector("text=Sem internet")
        self.assertTrue(self.pagina.is_disabled("[data-a=marcar]"))
        self.pagina.click("[data-a=par][data-n='1']")
        self.pagina.click("[data-a=primeiro]")
        self.assertIn("Sobe com o par 2", self.ordem())
        self.foto("sem-internet")

    def test_resposta_perdida_nao_diz_que_valeu(self):
        self.contexto.route("**/aprovar", lambda rota: rota.abort())
        self.pagina.click("[data-a=marcar]")
        self.aviso("Não sei se valeu")
        self.assertIn("Sobe com o par 1", self.ordem())

    def test_titulo_com_html_aparece_escrito(self):
        arquivo = self.raiz / "longo/p.json"
        dados = json.loads(arquivo.read_text())
        dados["pares"][0]["titulo"] = dados["titulo"] = FURO
        arquivo.write_text(json.dumps(dados))
        self.recarregar()
        self.assertEqual(self.pagina.text_content("[data-a=par][data-n='0'] b"), FURO)
        self.assertIsNone(self.pagina.evaluate("window.furo ?? null"))


class TelaDoYoutubeNoPC(TelaDoYoutube):
    APARELHO = COMPUTADOR
