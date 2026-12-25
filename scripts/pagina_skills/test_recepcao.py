import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from .guarda import Guarda, preparar_pasta
from .inscricao import Inscricao, limpar_email
from .lista import ListaFalsa
from .recepcao import JANELA_S, TENTATIVAS, Limite, Recepcao
from .servidor import Servidor, montar_recepcao, visitante

PAGINA = {"repositorio": "a/b", "ramo": "main", "pasta": "public-skills", "skills": ["x", "y"]}


def formulario(email="ana@example.com", **resto):
    return {"page": "skills", "email": email, "from": "youtube", **resto}


class ComPasta(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)


class Emails(unittest.TestCase):
    def test_aceita_e_deixa_em_minusculas(self):
        self.assertEqual(limpar_email("  Ana.B+x@Mail.Example.com "), "ana.b+x@mail.example.com")

    def test_recusa_o_que_nao_e_email(self):
        ruins = ["", "ana", "ana@", "@example.com", "ana@example", "a b@example.com", "a..b@example.com",
                 "ana@-mail.example.com", "ana@example.com\nBcc: x@example.com", "a" * 65 + "@example.com",
                 "a@" + "b." * 130 + "com", None, 7, ["ana@example.com"]]
        for ruim in ruins:
            with self.subTest(ruim=ruim):
                self.assertIsNone(limpar_email(ruim))


class Recebendo(ComPasta):
    def setUp(self):
        super().setUp()
        self.agora = 0.0
        self.guarda = Guarda(self.pasta)
        self.lista = ListaFalsa(self.pasta)
        limite = Limite(lambda: self.agora)
        self.recepcao = Recepcao({"skills": PAGINA}, self.guarda, self.lista, limite)

    def receber(self, visitante="192.0.2.1", **campos):
        return self.recepcao.receber(formulario(**campos), visitante)

    def test_entrega_o_comando_e_os_links(self):
        codigo, corpo = self.receber()
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["command"], "npx skills add a/b --skill x --skill y")
        self.assertEqual(corpo["links"][0]["url"], "https://github.com/a/b/tree/main/public-skills/x")

    def test_repetido_nao_duplica_e_a_resposta_nao_conta_quem_ja_esta(self):
        primeira = self.receber()
        self.recepcao.reenviar()
        self.assertEqual(self.receber(email="ANA@example.com"), primeira)
        self.assertEqual(self.recepcao.reenviar(), 0)
        self.assertEqual(self.lista.pessoas(), {"ana@example.com": ["skills/youtube"]})

    def test_a_mesma_pessoa_por_outro_video_soma_a_origem(self):
        self.receber()
        self.receber(**{"from": "x-post"})
        self.receber(**{"from": "<script>"})
        self.recepcao.reenviar()
        origens = ["skills/direct", "skills/x-post", "skills/youtube"]
        self.assertEqual(sorted(self.lista.pessoas()["ana@example.com"]), origens)

    def test_servico_fora_guarda_entrega_e_envia_quando_volta(self):
        self.lista.queda.touch()
        self.assertIn("command", self.receber()[1])
        with self.assertLogs("pagina_skills", "WARNING") as log:
            self.assertEqual(self.recepcao.reenviar(), 0)
        self.assertNotIn("ana", "".join(log.output))
        self.assertEqual(self.lista.pessoas(), {})
        self.lista.queda.unlink()
        self.assertEqual(self.recepcao.reenviar(), 1)
        self.assertEqual(list(self.lista.pessoas()), ["ana@example.com"])
        self.assertEqual(self.recepcao.reenviar(), 0)

    def test_se_nao_gravou_avisa_a_pessoa(self):
        self.guarda.arquivo.unlink()
        self.guarda.arquivo.mkdir()
        with self.assertLogs("pagina_skills", "ERROR"):
            self.assertEqual(self.receber(), (500, {"error": "save"}))

    def test_armadilha_e_pagina_desconhecida_nao_gravam(self):
        self.assertEqual(self.receber(contact_window="oi"), (400, {"error": "trap"}))
        self.assertEqual(self.receber(page="outra"), (404, {"error": "page"}))
        self.assertEqual(self.guarda.na_espera(), [])
        self.assertEqual(self.lista.pessoas(), {})

    def test_limite_por_visitante_so_conta_email_valido_e_passa_com_o_tempo(self):
        self.receber(email="ruim")
        for n in range(TENTATIVAS):
            self.assertEqual(self.receber(email=f"p{n}@example.com")[0], 200)
        self.assertEqual(self.receber(), (429, {"error": "limit"}))
        self.assertEqual(self.receber(visitante="192.0.2.2")[0], 200)
        self.agora = JANELA_S + 1
        self.assertEqual(self.receber()[0], 200)


class Privacidade(ComPasta):
    def test_pasta_dentro_de_repo_e_recusada(self):
        (self.pasta / ".git").mkdir()
        with self.assertRaises(ValueError):
            preparar_pasta(self.pasta / "dados")

    def test_so_o_dono_da_maquina_le_o_arquivo(self):
        pasta = preparar_pasta(self.pasta / "dados")
        self.assertEqual(pasta.stat().st_mode & 0o777, 0o700)
        self.assertEqual(Guarda(pasta).arquivo.stat().st_mode & 0o777, 0o600)

    def test_o_email_nao_aparece_no_repr(self):
        self.assertNotIn("ana", repr(Inscricao("ana@example.com", "p", "o")))

    def test_endereco_repassado_so_vale_vindo_do_proxy_local(self):
        self.assertEqual(visitante("127.0.0.1", "203.0.113.9, 198.51.100.5"), "198.51.100.5")
        self.assertEqual(visitante("203.0.113.8", "198.51.100.5"), "203.0.113.8")
        self.assertEqual(visitante("127.0.0.1", "lixo"), "127.0.0.1")
        self.assertEqual(visitante("2001:db8::1", None), visitante("2001:db8::2", None))


class Bancos(ComPasta):
    def test_a_previa_nao_mistura_com_o_kit(self):
        montar_recepcao(self.pasta, falsa=True).guarda.registrar(Inscricao("ana@example.com", "p", "x"))
        self.assertEqual(Guarda(self.pasta).na_espera(), [])


class Encerrando(ComPasta):
    def test_fechar_para_o_envio(self):
        (self.pasta / "foto.jpg").touch()
        servidor = Servidor(0, montar_recepcao(self.pasta, falsa=True), self.pasta / "foto.jpg")
        servidor.server_close()
        self.assertFalse(servidor.envio.is_alive())

    def test_pedido_de_parar_segura_o_lote(self):
        recepcao = montar_recepcao(self.pasta, falsa=True)
        recepcao.guarda.registrar(Inscricao("ana@example.com", "skills", "direct"))
        recepcao.parar.set()
        self.assertEqual(recepcao.reenviar(), 0)
        self.assertEqual(len(recepcao.guarda.na_espera()), 1)

    def test_porta_ocupada_mostra_o_erro_da_porta(self):
        (self.pasta / "foto.jpg").touch()
        recepcao = montar_recepcao(self.pasta, falsa=True)
        with Servidor(0, recepcao, self.pasta / "foto.jpg") as primeiro, self.assertRaises(OSError):
            Servidor(primeiro.server_port, recepcao, self.pasta / "foto.jpg")
        self.assertFalse(primeiro.envio.is_alive())

    def test_porta_ocupada_nao_para_o_outro_envio(self):
        (self.pasta / "foto.jpg").touch()
        recepcao = montar_recepcao(self.pasta, falsa=True)
        with Servidor(0, recepcao, self.pasta / "foto.jpg") as primeiro:
            with self.assertRaises(OSError):
                Servidor(primeiro.server_port, recepcao, self.pasta / "foto.jpg")
            self.assertFalse(recepcao.parar.is_set())


class PelaRede(ComPasta):
    def setUp(self):
        super().setUp()
        (self.pasta / "foto.jpg").write_bytes(b"foto")
        recepcao = montar_recepcao(self.pasta, falsa=True)
        self.servidor = Servidor(0, recepcao, self.pasta / "foto.jpg", reenvio_s=0.05)
        threading.Thread(target=self.servidor.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"

    def pedir(self, rota, corpo=None, tipo="application/json"):
        pedido = urllib.request.Request(self.url + rota, corpo, {"Content-Type": tipo})
        try:
            with urllib.request.urlopen(pedido, timeout=5) as resposta:
                return resposta.status, resposta.read()
        except urllib.error.HTTPError as erro:
            with erro:
                return erro.code, erro.read()

    def test_paginas_e_nada_alem_delas(self):
        for rota in ["/skills", "/skills/", "/skills/privacy", "/skills/pagina.css", "/skills/foto/vinicius.jpg"]:
            self.assertEqual(self.pedir(rota)[0], 200)
        self.assertEqual(self.pedir("/skills/foto/vinicius.jpg"), (200, b"foto"))
        for rota in ["/", "/privacy", "/skills/foto.jpg", "/skills/../catalogo.json", "/skills/lista-falsa.json"]:
            self.assertEqual(self.pedir(rota)[0], 404)

    def test_so_aceita_json_curto(self):
        bom = json.dumps(formulario()).encode()
        self.assertEqual(self.pedir("/skills/subscribe", bom)[0], 200)
        self.assertEqual(self.pedir("/skills/subscribe", bom, "text/plain")[0], 400)
        self.assertEqual(self.pedir("/skills/subscribe", b"[]")[0], 400)
        self.assertEqual(self.pedir("/skills/subscribe", b"{")[0], 400)
        self.assertEqual(self.pedir("/skills/subscribe", b" " * 5000 + bom)[0], 400)

    def test_o_servidor_reenvia_sozinho(self):
        lista = self.servidor.recepcao.lista
        lista.queda.touch()
        with self.assertLogs("pagina_skills", "INFO") as log:
            espera = threading.Event()
            self.pedir("/skills/subscribe", json.dumps(formulario()).encode())
            for _ in range(100):
                if log.output:
                    break
                espera.wait(0.05)
            lista.queda.unlink()
            for _ in range(100):
                if lista.pessoas():
                    break
                espera.wait(0.05)
        self.assertEqual(list(lista.pessoas()), ["ana@example.com"])
        self.assertNotIn("ana@", "".join(log.output))
