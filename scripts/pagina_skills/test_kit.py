import tempfile
import unittest
from pathlib import Path

from .ajustes import guardar_ajustes, ler_ajustes
from .guarda import Guarda
from .inscricao import Inscricao
from .kit import ListaKit
from .kit_falso import KitFalso
from .ligacao import criar_lista
from .lista import EmailRecusadoError, ListaFalsa, ListaForaError, ListaParadaError
from .recepcao import Limite, Recepcao

ANA = Inscricao("ana@example.com", "skills", "youtube")
AJUSTES = {"KIT_API_KEY": "chave-falsa", "KIT_FORM_ID": "41", "PAGINA_ENDERECO": "https://site.test/"}
PAGINA = {"repositorio": "a/b", "ramo": "main", "pasta": "p", "skills": ["x"]}


class ComKit(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.kit = KitFalso()
        self.kit.ligar()
        self.addCleanup(self.kit.server_close)
        self.addCleanup(self.kit.shutdown)
        guardar_ajustes(self.pasta, AJUSTES)
        self.lista = criar_lista(self.pasta, {"KIT_API_URL": self.kit.url}, falsa=False)


class Adicionando(ComKit):
    def test_entra_sem_confirmar_com_a_origem_e_recebe_uma_confirmacao(self):
        self.lista.adicionar(ANA)
        self.lista.adicionar(ANA)
        self.assertEqual(self.kit.pessoas, {ANA.email: "inactive"})
        veio_de = "https://site.test/skills?utm_source=youtube"
        self.assertEqual(self.kit.no_formulario, {ANA.email: veio_de})
        self.assertEqual(self.kit.confirmacoes, [ANA.email])

    def test_quem_ja_confirmou_continua_confirmado(self):
        self.kit.pessoas[ANA.email] = "active"
        self.lista.adicionar(ANA)
        self.assertEqual(self.kit.pessoas[ANA.email], "active")
        self.assertEqual(self.kit.confirmacoes, [])

    def test_falhas_do_servico_nao_culpam_o_email(self):
        for falha in (302, 401, 422, 429, 500, 503):
            self.kit.falha = falha
            with self.subTest(falha=falha), self.assertRaises(ListaForaError):
                self.lista.adicionar(ANA)

    def test_chave_ou_formulario_errado_e_servico_desligado(self):
        ruins = [
            ListaKit("outra", 41, "https://site.test", self.kit.url),
            ListaKit("chave-falsa", 99, "https://site.test", self.kit.url),
            ListaKit("chave-falsa", 41, "https://site.test", "http://127.0.0.1:1"),
        ]
        for lista in ruins:
            with self.subTest(lista=lista.formulario), self.assertRaises(ListaForaError):
                lista.adicionar(ANA)
        self.assertEqual(self.kit.no_formulario, {})

    def test_email_recusado(self):
        self.kit.recusados.add(ANA.email)
        with self.assertRaises(EmailRecusadoError):
            self.lista.adicionar(ANA)


class NaRecepcao(ComKit):
    def setUp(self):
        super().setUp()
        self.guarda = Guarda(self.pasta)
        self.recepcao = Recepcao({"skills": PAGINA}, self.guarda, self.lista, Limite())

    def reenviar(self):
        with self.assertLogs("pagina_skills", "WARNING") as log:
            entraram = self.recepcao.reenviar()
        self.assertNotIn("ana", "".join(log.output))
        return entraram

    def test_recusado_sai_da_espera(self):
        self.guarda.registrar(ANA)
        self.kit.recusados.add(ANA.email)
        self.assertEqual(self.reenviar(), 0)
        self.assertEqual(self.guarda.na_espera(), [])

    def test_so_o_429_para_o_lote(self):
        for nome in ("ana", "bia", "caio"):
            self.guarda.registrar(Inscricao(f"{nome}@example.com", "skills", "x"))
        for codigo, avisos in ((429, 1), (503, 3)):
            self.kit.falha = codigo
            with self.subTest(codigo=codigo), self.assertLogs("pagina_skills", "WARNING") as log:
                self.assertEqual(self.recepcao.reenviar(), 0)
                self.assertEqual(len(log.output), avisos)
        self.assertEqual(len(self.guarda.na_espera()), 3)

    def test_recusado_depois_nao_apaga_o_que_ja_foi_enviado(self):
        self.guarda.registrar(ANA)
        self.guarda.marcar_enviada(ANA)
        self.guarda.apagar(ANA)
        self.guarda.registrar(ANA)
        self.assertEqual(self.guarda.na_espera(), [])

    def test_recusado_no_reenvio_nao_trava_quem_vem_depois(self):
        self.guarda.registrar(ANA)
        self.guarda.registrar(Inscricao("bia@example.com", "skills", "x"))
        self.kit.recusados.add(ANA.email)
        self.assertEqual(self.reenviar(), 1)
        self.assertEqual(list(self.kit.no_formulario), ["bia@example.com"])
        self.assertEqual(self.guarda.na_espera(), [])


class Ligacao(ComKit):
    def test_a_falsa_so_entra_quando_pedida(self):
        self.assertIsInstance(criar_lista(self.pasta, {}, falsa=True), ListaFalsa)

    def test_guarda_sem_chave_e_manda_o_que_ficou_para_tras_quando_a_chave_chega(self):
        for nome in AJUSTES:
            guardar_ajustes(self.pasta, AJUSTES | {nome: ""})
            self.kit.formularios = {}
            with self.subTest(falta=nome), self.assertRaisesRegex(ListaParadaError, nome):
                self.lista.adicionar(ANA)
        guardar_ajustes(self.pasta, dict.fromkeys(AJUSTES, "") | {"PAGINA_ENDERECO": "https://site.test"})
        guarda = Guarda(self.pasta)
        recepcao = Recepcao({"skills": PAGINA}, guarda, self.lista, Limite())
        self.assertEqual(recepcao.receber({"page": "skills", "email": ANA.email, "from": "youtube"}, "a")[0], 200)
        with self.assertLogs("pagina_skills", "WARNING"):
            self.assertEqual(recepcao.reenviar(), 0)
        guardar_ajustes(self.pasta, {"KIT_API_KEY": "chave-falsa"})
        self.kit.formularios = {41: "Skills"}
        self.assertEqual(recepcao.reenviar(), 1)
        self.assertEqual(self.kit.confirmacoes, [ANA.email])
        self.assertEqual(guarda.na_espera(), [])
        self.assertEqual(ler_ajustes(self.pasta)["KIT_FORM_ID"], "41")


if __name__ == "__main__":
    unittest.main()
