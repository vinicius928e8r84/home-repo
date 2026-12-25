import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from scripts.posts_x import dono, pacote_tela, primeiro_envio
from scripts.posts_x.caminho import NaoPublicou
from scripts.posts_x.rede_youtube import YouTube
from scripts.posts_x.revisar import Recusa
from scripts.posts_x.test_redes import TEXTO, VIDEO, ComRedes
from scripts.video import votar
from scripts.video.publicar import youtube_falso
from scripts.video.publicar.api import Api

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class ComEnvio(ComRedes):
    def setUp(self):
        super().setUp()
        api = self.redes["youtube"].api
        self.so_sobe = YouTube(Api(api.credencial, api.base, lambda _: None), youtube_falso.CANAL, self.segredos)
        self.arquivo = self.raiz / "corte.mp4"
        self.arquivo.write_bytes(VIDEO)
        self.lugar = self.raiz / "primeiro"
        self.preparar()

    def preparar(self, **novos):
        escrito = {"titulo": TEXTO["titulo"], "youtube_descricao": TEXTO["texto"], "instagram_tiktok_facebook": "For the rest", "x": "For X"}
        primeiro_envio.preparar(self.lugar, self.arquivo, escrito | novos)

    def visto(self):
        return primeiro_envio.ler(self.lugar)["visto"]

    def responder(self, acao, visto=None):
        primeiro_envio.responder(self.lugar, {"acao": acao, "visto": visto or self.visto(), "recado": "outro título"})

    def subir(self):
        return primeiro_envio.subir(self.lugar, self.so_sobe)

    def abrir_o_servidor(self):
        self.servidor = primeiro_envio.servidor(self.lugar, 0)
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        return f"http://127.0.0.1:{self.servidor.server_port}/"


class Regras(ComEnvio):
    def nao_sobe(self):
        with self.assertRaisesRegex(NaoPublicou, "falta o sim"):
            self.subir()
        self.assertEqual(self.tubo.videos, {})

    def test_so_sobe_com_o_sim_nao_listado_e_uma_vez(self):
        self.nao_sobe()
        self.responder("aprovar")
        self.assertIn("não listado", self.subir())
        self.assertIn("já subiu", self.subir())
        [video] = self.tubo.videos.values()
        self.assertEqual(video["status"]["privacyStatus"], "unlisted")
        self.assertEqual((video["snippet"]["title"], video["snippet"]["description"]), (TEXTO["titulo"], TEXTO["texto"]))
        with self.assertRaisesRegex(Recusa, "já subiu"):
            self.responder("nao")

    def test_trocar_o_texto_ou_o_video_derruba_o_sim(self):
        for trocar in (lambda: self.preparar(titulo="Outro"), lambda: self.preparar(x="Outro"), lambda: self.arquivo.write_bytes(b"outro video")):
            with self.subTest():
                antigo = self.visto()
                self.responder("aprovar")
                trocar()
                self.nao_sobe()
                with self.assertRaisesRegex(Recusa, "mudou"):
                    self.responder("aprovar", antigo)

    def test_sim_atrasado_depois_do_nao_e_recusado(self):
        antigo = self.visto()
        self.responder("aprovar")
        self.responder("nao")
        with self.assertRaisesRegex(Recusa, "mudou"):
            self.responder("aprovar", antigo)
        self.nao_sobe()
        self.assertEqual(primeiro_envio.ler(self.lugar)["recado"], "outro título")

    def test_so_o_dono_responde_nos_dados_reais(self):
        base = self.abrir_o_servidor()
        self.servidor.real = True
        corpo = json.dumps({"acao": "aprovar", "visto": self.visto()}).encode()
        for eu, cabecalhos in ((False, {"X-Na-Mao": "1"}), (True, {})):
            pedido = urllib.request.Request(base + "responder", corpo, cabecalhos)
            with mock.patch.object(dono, "e_o_dono", return_value=eu), self.assertRaises(urllib.error.HTTPError) as erro:
                urllib.request.urlopen(pedido, timeout=10)
            erro.exception.close()
            self.assertEqual(erro.exception.code, 403)
        self.nao_sobe()


@unittest.skipUnless(sync_playwright, "playwright não instalado: roda no CI")
class Tela(ComEnvio):
    LARGURAS = (390, 1440)

    def setUp(self):
        super().setUp()
        self.arquivo.write_bytes((pacote_tela.TELAS / "exemplo.mp4").read_bytes())
        self.base = self.abrir_o_servidor()
        tocador = sync_playwright().start()
        self.addCleanup(tocador.stop)
        self.navegador = tocador.webkit.launch()
        self.addCleanup(self.navegador.close)

    def abrir(self, largura):
        pagina = self.navegador.new_page(viewport={"width": largura, "height": 844})
        pagina.set_default_timeout(5000)
        pagina.goto(self.base)
        pagina.wait_for_selector("[data-acao=nao]:enabled")
        return pagina

    def foto(self, pagina, nome):
        if os.environ.get("FOTOS_DA_TELA"):
            pasta = Path(os.environ["FOTOS_DA_TELA"])
            pasta.mkdir(parents=True, exist_ok=True)
            pagina.screenshot(path=pasta / f"envio-{nome}.png", full_page=True)

    def test_mostra_o_texto_exato_o_video_e_guarda_a_resposta(self):
        for largura in self.LARGURAS:
            pagina = self.abrir(largura)
            self.assertEqual(pagina.text_content("#titulo"), TEXTO["titulo"])
            self.assertEqual(pagina.text_content("#descricao"), TEXTO["texto"])
            self.assertEqual(pagina.locator("#outras p").all_text_contents(), ["For the rest", "For X"])
            self.assertLessEqual(pagina.evaluate("document.documentElement.scrollWidth"), largura)
            pagina.wait_for_function("document.querySelector('video').readyState > 0")
            self.foto(pagina, f"pergunta-{largura}")
            pagina.click("[data-acao=aprovar]")
            pagina.wait_for_selector("text=Resposta guardada: Aprovar")
            self.assertTrue(primeiro_envio.ler(self.lugar)["aprovado"])
            self.foto(pagina, f"aprovado-{largura}")
            pagina.click("[data-acao=nao]")
            pagina.wait_for_selector("text=Resposta guardada: Não subir")
            self.assertFalse(primeiro_envio.ler(self.lugar)["aprovado"])


@unittest.skipUnless(sync_playwright, "playwright não instalado: roda no CI")
class Trava(ComEnvio):
    def test_passa_na_trava_da_pagina_de_voto(self):
        self.assertEqual(votar.verificar(self.abrir_o_servidor())["problemas"], [])
