import json
import unicodedata
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import api, conta, fila, publicar, site, texto
from scripts.posts_x.test_publicar import AGORA, DEPOIS, Base
from scripts.posts_x.test_video import VIDEO
from scripts.posts_x.x_falso_site import SiteFalso


COBRIR = """html => {
  const capa = document.createElement('div')
  capa.style = 'position:fixed;inset:0;z-index:9;background:white'
  capa.innerHTML = html
  document.body.append(capa)
  setTimeout(() => capa.remove(), 4000)
}"""


def navegador_existe():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    with sync_playwright() as pw:
        return Path(pw.chromium.executable_path).exists()


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class PeloSite(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "LIGADO-api").unlink()
        (self.pasta / site.LIGADO).touch()
        self.mexer(lambda e: e.update(caminho_padrao="site"))
        self.falso = SiteFalso(self.x)
        self.addCleanup(self.falso.fechar)
        self.perfil = self.raiz / "navegador"
        self.site = site.Site(self.pasta, self.falso.base, self.perfil, 8000)

    def test_texto_e_imagem_saem_iguais_ao_aprovado(self):
        numero = self.por("um  dois\n\ntres\n\nquatro", imagem=self.png())
        self.assertEqual(self.rodar(), [])
        self.assertEqual(self.falso.enviados, [{"texto": "um  dois\n\ntres\n\nquatro", "anexos": ["png aprovado"], "respostaA": ""}])
        self.assertEqual((self.post(numero)["estado"], self.post(numero)["links"]), ("publicado", ["https://x.com/i/web/status/1"]))
        self.assertEqual(self.perfil.stat().st_mode & 0o777, 0o700)
        self.assertEqual(sum(fila.ler(self.pasta)["gasto"].values()), 0)

    def test_o_envio_pelo_site_nao_reserva_dinheiro_de_post(self):
        self.mexer(lambda e: e["gasto"].update({"2025-12-20": 1.895}))
        self.por("um")
        self.assertEqual((self.rodar(), len(self.falso.enviados)), ([], 1))

    def test_cada_parte_do_fio_responde_a_anterior(self):
        self.por("um", "dois", "tres")
        self.assertEqual(self.rodar(), [])
        self.assertEqual([envio["respostaA"] for envio in self.falso.enviados], ["", "1", "2"])

    def test_parte_do_fio_que_nao_abre_como_resposta_ao_post_certo_nao_sai(self):
        for falha in ("resposta_solta", "resposta_a_outro", "resposta_com_outro"):
            self.setUp()
            numero = self.por("um", "dois")
            self.falso.falhas = ["", falha]
            avisos = self.rodar()
            self.assertEqual([envio["texto"] for envio in self.falso.enviados], ["um"], falha)
            self.assertEqual((self.post(numero)["estado"], len(avisos)), ("parado", 1), falha)
            self.assertIn("resposta", avisos[0], falha)
            self.assertFalse((self.pasta / site.LIGADO).exists(), falha)

    def test_segundo_campo_de_texto_na_janela_nao_sai_junto(self):
        numero = self.por("um")
        self.falso.falhas = ["rascunho"]
        avisos = self.rodar()
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"))
        self.assertIn("campo de texto", avisos[0])
        self.assertFalse((self.pasta / site.LIGADO).exists())

    def test_verificacao_so_em_texto_para_antes_de_enviar(self):
        for falha in ("faixa", "faixa_tarde"):
            self.setUp()
            numero = self.por("um")
            self.falso.falhas = [falha]
            aviso = "".join(self.rodar())
            self.assertIn("pediu verificação", aviso, falha)
            self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"), falha)

    def test_frase_de_verificacao_no_texto_do_post_nao_para(self):
        self.por("verify your identity", "confirme sua identidade")
        self.assertEqual((self.rodar(), len(self.falso.enviados)), ([], 2))

    def test_parada_do_envio_para_tambem_o_sininho(self):
        (self.pasta / "LIGADO-sininho").touch()
        self.por("um")
        self.falso.falhas = ["captcha"]
        self.rodar()
        self.assertFalse((self.pasta / "LIGADO-sininho").exists())
        self.assertIn("outra tela", (self.pasta / "PARADO-site").read_text(encoding="utf-8"))

    def test_com_o_robo_parado_o_site_nao_abre_nem_envia(self):
        (self.pasta / "PARADO-site").write_text("captcha", encoding="utf-8")
        numero = self.por("um")
        self.assertEqual(self.rodar(), [])
        with self.assertRaisesRegex(site.NaoPublicou, "parado"):
            self.site.publicar("um")
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"], self.perfil.exists()), ([], "aprovado", False))

    def test_tela_diferente_desliga_o_caminho_sem_enviar(self):
        ao_abrir = ("login", "outro_endereco", "senha", "captcha", "desafio")
        for falha in ("botao", "imagem", "texto", "outra_conta", "anexo_sobrando", "captcha_tarde", *ao_abrir):
            self.setUp()
            numero = self.por("um", imagem=self.png() if falha == "imagem" else None)
            self.falso.falhas = [falha]
            aviso = "".join(self.rodar())
            self.assertIn("desliguei o caminho do site", aviso, falha)
            self.assertEqual("o X abriu outra tela" in aviso, falha in ao_abrir, falha)
            self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"), falha)
            self.assertFalse((self.pasta / site.LIGADO).exists(), falha)
        self.assertNotIn(conta.ARROBA + "@", aviso)

    def test_envio_sem_confirmacao_fica_em_duvida_e_nao_repete(self):
        numero = self.por("um")
        self.falso.falhas = ["sem_confirmacao"]
        self.assertIn("Não sei se saiu", self.rodar()[0])
        self.assertFalse((self.pasta / site.LIGADO).exists())
        (self.pasta / site.LIGADO).touch()
        self.rodar(DEPOIS)
        self.assertEqual((len(self.falso.enviados), self.post(numero)["estado"]), (1, "duvida"))
        self.retomar(numero)
        self.assertEqual((len(self.x.no_ar), self.post(numero)["estado"]), (1, "publicado"))

    def test_aviso_que_nao_e_do_post_novo_da_conta_vira_duvida(self):
        da_conta = f"/{conta.ARROBA}/status"
        for parte, link in ((1, "/outra_pessoa/status/991"), (2, f"{da_conta}/1"), (3, f"{da_conta}/1"), (3, f"{da_conta}/2")):
            self.setUp()
            numero = self.por("um", "dois", "tres")
            self.falso.falhas = [""] * (parte - 1) + [f"aviso:{link}"]
            aviso = "".join(self.rodar())
            post = self.post(numero)
            self.assertEqual((post["estado"], post["enviados"]), ("duvida", ["1", "2"][: parte - 1]), (parte, link))
            self.assertIn("confirmação", aviso)
            self.assertEqual(len(self.falso.enviados), parte)
            self.assertFalse((self.pasta / site.LIGADO).exists())

    def aprovar_direto(self, numero, partes):
        return self.mexer(lambda e: fila.aprovar(fila.achar(e, numero), partes, self.pasta, AGORA))

    def test_video_sobe_pelo_site_e_espera_o_botao_liberar(self):
        corte = self.raiz / "corte.mp4"
        corte.write_bytes(VIDEO)
        self.site.espera = 3000
        numero = self.por("um", imagem=str(corte))
        self.falso.falhas = ["processando"]
        self.assertEqual(self.rodar(), [])
        self.assertEqual(self.falso.enviados, [{"texto": "um", "anexos": [VIDEO.decode()], "respostaA": ""}])
        self.assertEqual((self.post(numero)["estado"], site._nome_do_anexo(VIDEO)), ("publicado", "anexo.mp4"))

    def test_acento_link_e_280_saem_iguais_e_281_nao_passa(self):
        linha = " ".join(["ação"] * 14)
        no_limite = "\n\n".join([linha] * 3 + [" ".join(["ação"] * 13) + " ok"])
        com_link = "veja o número\n\nhttps://exemplo.com/ação?a=1&b=2"
        self.assertEqual(texto.tamanho(no_limite), texto.LIMITE)
        numero = self.por(unicodedata.normalize("NFD", no_limite), com_link)
        self.mexer(lambda e: fila.liberar_link(e, numero, self.pasta))
        self.assertEqual(self.rodar(), [])
        self.assertEqual([envio["texto"] for envio in self.falso.enviados], [no_limite, com_link])
        longo = self.por(no_limite + "s", aprovado=False)
        self.assertIn("281 caracteres", self.aprovar_direto(longo, [no_limite + "s"]))

    def test_emoji_nao_e_aprovado_mas_o_navegador_o_escreveria_inteiro(self):
        frase = "café 🙂 👩\u200d👩\u200d👧"
        numero = self.por(frase, aprovado=False)
        self.assertIn("emoji", self.aprovar_direto(numero, [frase]))
        self.assertEqual((self.rodar(), self.falso.enviados), ([], []))
        self.site.publicar(frase)
        self.assertEqual([envio["texto"] for envio in self.falso.enviados], [frase])

    def test_login_pedido_na_parte_2_para_e_depois_continua_sem_repetir(self):
        numero = self.por("um", "dois", "tres")
        self.falso.falhas = ["", "login"]
        aviso = "".join(self.rodar())
        post = self.post(numero)
        self.assertEqual((post["estado"], post["enviados"]), ("parado", ["1"]))
        self.assertIn("1 de 3 no ar", aviso)
        self.assertIn("o X abriu outra tela", (self.pasta / site.PARADO).read_text(encoding="utf-8"))
        self.assertFalse((self.pasta / site.LIGADO).exists())
        self.rodar(DEPOIS)
        self.assertEqual(len(self.falso.enviados), 1)
        (self.pasta / site.PARADO).unlink()
        (self.pasta / site.LIGADO).touch()
        self.retomar(numero)
        self.assertEqual(self.rodar(DEPOIS + timedelta(hours=1)), [])
        self.assertEqual([envio["texto"] for envio in self.falso.enviados], ["um", "dois", "tres"])
        self.assertEqual(self.post(numero)["estado"], "publicado")

    def test_linha_de_comando_do_incluir_ao_publicar(self):
        self.mexer(lambda e: e.update(caminho_padrao="api"))
        pedido = self.raiz / "pedido.json"
        pedido.write_text(json.dumps([{"partes": ["um"], "origem": "aberta"}]), encoding="utf-8")
        avisos = []
        with (
            mock.patch.object(fila, "PASTA", self.pasta),
            mock.patch.object(publicar.rodar, "__defaults__", (self.pasta, None, None)),
            mock.patch.object(site.Site.__init__, "__defaults__", (self.falso.base, self.perfil, 8000)),
            mock.patch.object(api, "Api", lambda **_: self.api),
            mock.patch.object(linha_de_comando, "avisar", avisos.append),
        ):
            self.assertEqual(site.Site(self.pasta).base, self.falso.base)
            linha_de_comando.main(["incluir", str(pedido)])
            numero = fila.ler(self.pasta)["posts"][0]["id"]
            votos = self.raiz / "votos.txt"
            votos.write_text(f"{numero}: Aprovar", encoding="utf-8")
            linha_de_comando.main(["votos", str(votos)])
            linha_de_comando.main(["caminho", "site", numero])
            linha_de_comando.main(["publicar"])
        self.assertEqual(avisos, [])
        self.assertEqual([envio["texto"] for envio in self.falso.enviados], ["um"])
        self.assertEqual(self.post(numero)["estado"], "publicado")

    def test_queda_no_meio_do_fio_continua_da_parte_certa(self):
        numero = self.por("um", "dois", "tres")
        confirmar = site.Site._confirmar

        def cair_na_segunda(caminho, pagina, resposta_a):
            saiu = confirmar(caminho, pagina, resposta_a)
            if resposta_a:
                raise KeyboardInterrupt
            return saiu

        with mock.patch.object(site.Site, "_confirmar", cair_na_segunda), self.assertRaises(KeyboardInterrupt):
            self.rodar()
        self.assertIn("o processo caiu", self.rodar(DEPOIS)[0])
        self.retomar(numero)
        self.assertEqual(self.rodar(DEPOIS + timedelta(hours=1)), [])
        self.assertEqual([envio["texto"] for envio in self.falso.enviados], ["um", "dois", "tres"])
        self.assertEqual((self.falso.enviados[-1]["respostaA"], self.post(numero)["estado"]), ("2", "publicado"))

    def test_parar_apertado_antes_do_clique_nao_envia(self):
        numero = self.por("um")
        conferir = site.Site._conferir

        def apertar(caminho, *resto):
            conferir(caminho, *resto)
            (self.pasta / "PARAR").touch()

        with mock.patch.object(site.Site, "_conferir", apertar):
            self.rodar()
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"))
        self.assertTrue((self.pasta / site.LIGADO).exists())

    def test_botao_coberto_nao_envia_nem_espera_descobrir(self):
        numero = self.por("um")
        conferir = site.Site._conferir

        def cobrir_e_conferir(caminho, pagina, *resto):
            pagina.evaluate(COBRIR, "aviso que ninguém conhece")
            conferir(caminho, pagina, *resto)

        with mock.patch.object(site.Site, "_conferir", cobrir_e_conferir):
            avisos = self.rodar()
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"))
        self.assertIn("coberto", avisos[0])
        self.assertFalse((self.pasta / site.LIGADO).exists())

    def tocar_sem_a_chave(self, texto):
        (self.pasta / site.LIGADO).unlink(missing_ok=True)
        numero = self.por(texto)
        self.mexer(lambda e: fila.achar(e, numero).update(toque="site"))
        return numero

    def test_o_toque_envia_sem_a_chave_e_so_o_post_tocado(self):
        tocado = self.tocar_sem_a_chave("um")
        outro = self.por("dois")
        self.assertEqual((self.rodar(), self.rodar(DEPOIS)), ([], []))
        self.assertEqual([enviado["texto"] for enviado in self.falso.enviados], ["um"])
        self.assertEqual((self.post(tocado)["estado"], self.post(outro)["estado"]), ("publicado", "aprovado"))

    def test_parar_e_parado_site_param_o_toque_antes_do_clique(self):
        conferir = site.Site._conferir
        for arquivo in ("PARAR", site.PARADO):
            self.setUp()
            numero = self.tocar_sem_a_chave("um")

            def conferir_e_criar(caminho, *resto, nome=arquivo):
                conferir(caminho, *resto)
                (caminho.pasta / nome).touch()

            with mock.patch.object(site.Site, "_conferir", conferir_e_criar):
                self.rodar()
            self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"), arquivo)

    def test_chave_apagada_antes_do_clique_nao_envia(self):
        numero = self.por("um")
        conferir = site.Site._conferir

        def conferir_e_desligar(caminho, *resto):
            conferir(caminho, *resto)
            (self.pasta / site.LIGADO).unlink()

        with mock.patch.object(site.Site, "_conferir", conferir_e_desligar):
            avisos = self.rodar()
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "parado"))
        self.assertIn(site.LIGADO, avisos[0])

    def test_captcha_logo_depois_da_conferencia_vira_duvida_e_nao_envia(self):
        numero = self.por("um")
        conferir = site.Site._conferir

        def conferir_e_cobrir(caminho, pagina, *resto):
            conferir(caminho, pagina, *resto)
            pagina.evaluate(COBRIR, '<iframe src="/captcha"></iframe>')

        with mock.patch.object(site.Site, "_conferir", conferir_e_cobrir):
            self.assertIn("Não sei se saiu", "".join(self.rodar()))
        self.assertEqual((self.falso.enviados, self.post(numero)["estado"]), ([], "duvida"))
        self.assertFalse((self.pasta / site.LIGADO).exists())

    def test_o_site_esta_na_lista_real_de_caminhos(self):
        numero = self.por("um")
        self.x.agora = AGORA
        with mock.patch.object(site, "Site", lambda pasta: self.site), mock.patch.object(api, "Api", lambda **_: self.api):
            self.assertEqual(publicar.rodar(self.pasta, AGORA), [])
        self.assertEqual((len(self.falso.enviados), self.post(numero)["estado"]), (1, "publicado"))

    def test_os_dois_caminhos_respeitam_os_mesmos_30_minutos(self):
        (self.pasta / "LIGADO-api").touch()
        self.por("um")
        segundo = self.por("dois")
        self.mexer(lambda e: fila.escolher_caminho(e, "api", segundo))
        self.rodar()
        self.rodar(AGORA + timedelta(minutes=10))
        self.assertEqual((len(self.falso.enviados), self.x.postados()), (1, []))
        self.rodar(AGORA + publicar.ESPACO)
        self.assertEqual((len(self.falso.enviados), len(self.x.postados())), (1, 1))
