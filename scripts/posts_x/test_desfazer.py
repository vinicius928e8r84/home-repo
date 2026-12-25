import json
import shutil
import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

from scripts.posts_x import app, fila, marcar, publicar, revisar
from scripts.posts_x.test_caminhos_e_checks import DoApp

AQUI = Path(__file__).parent
LONGE = {"dia": "2099-01-01", "hora": "12:00", "caminho": "api", "ciente": True}


class RespostaPerdida(Exception):
    pass


class PedidoComPerda(app.Pedido):
    def do_GET(self):
        if self.path == "/teste/chegou":
            self.server.chegou.wait(5)
        elif self.path == "/teste/solta":
            self.server.solta.set()
        else:
            return super().do_GET()
        return self._json(200, {})


class NoServidor(DoApp):
    def marcado(self):
        ficha = marcar.agenda_de(fila.ler(self.pasta), "a")
        return ficha and ficha["estado"]

    def test_agendar_atrasado_nao_vale_depois_do_desfazer(self):
        self.pedir("tirar", anula="um")
        self.recusa("você já desfez", "agendar", pedido="um", **LONGE)
        self.assertIsNone(self.marcado())

    def test_copia_atrasada_do_agendar_nao_remarca_o_que_ele_tirou(self):
        self.pedir("agendar", pedido="um", **LONGE)
        self.pedir("agendar", pedido="um", **LONGE)
        self.assertEqual(self.marcado(), "marcado")
        self.pedir("tirar")
        self.recusa("você já desfez", "agendar", pedido="um", **LONGE)
        self.assertIsNone(self.marcado())
        self.pedir("agendar", pedido="dois", **LONGE)
        self.assertEqual(self.marcado(), "marcado")

    def test_parado_guarda_o_dia_e_nada_sai(self):
        self.pedir("parar")
        resposta = self.marcar_para("a", 3)
        self.assertIn("nada sai", resposta["aviso"])
        self.assertEqual(self.marcado(), "marcado")
        self.assertFalse(self.dados()["agenda"]["sai_sozinho"])
        depois = marcar.agora_no_fuso(self.pasta) + publicar.timedelta(hours=3, minutes=5)
        publicar.rodar(self.pasta, depois, self.caminhos())
        self.assertEqual(self.enviados(), [])
        self.recusa("tudo parado", "agora", caminho="api", ciente=True)


@unittest.skipUnless(shutil.which("node"), "precisa do node")
class RespostaQueSePerde(DoApp):
    def rodar(self, roteiro, perder, segurar=()):
        servidor = app.servidor(self.pasta, 0, AQUI / "telas", None)
        servidor.RequestHandlerClass = PedidoComPerda
        servidor.caminhos, servidor.avisar = self.caminhos(), lambda *_: None
        servidor.handle_error = lambda *_: None
        servidor.chegou, servidor.solta = threading.Event(), threading.Event()
        vezes, de_verdade = [], app.agir

        def agir(pasta, acao, pedido, caminhos=None):
            if acao != "agendar":
                return de_verdade(pasta, acao, pedido, caminhos)
            vezes.append(acao)
            if len(vezes) in segurar:
                servidor.chegou.set()
                servidor.solta.wait(5)
            resposta = de_verdade(pasta, acao, pedido, caminhos)
            if len(vezes) in perder:
                raise RespostaPerdida
            return resposta

        threading.Thread(target=servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        casa = f"http://127.0.0.1:{servidor.server_port}/app/"
        comando = ["node", str(AQUI / "desfazer_falso.mjs"), casa, (AQUI / "telas").as_uri(), roteiro]
        with mock.patch.object(app, "agir", agir):
            saida = subprocess.run(comando, capture_output=True, text=True, timeout=40, check=False)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return {linha[0]: linha[1:] for linha in map(json.loads, saida.stdout.splitlines())}

    def fora_da_agenda(self, disse):
        self.assertEqual(disse["fim"], [["tirar"], [], None, 0])
        self.assertIsNone(marcar.agenda_de(fila.ler(self.pasta), "a"))
        self.assertEqual(self.enviados(), [])

    def test_resposta_perdida_e_desfazer(self):
        disse = self.rodar("perdida", perder=(1,))
        self.assertEqual(disse["desfez"], ["duvida", None, True])
        self.fora_da_agenda(disse)

    def test_desfazer_com_o_pedido_ainda_em_voo(self):
        disse = self.rodar("emVoo", perder=(1,), segurar=(2,))
        self.assertEqual(disse["desfez"], ["duvida", None, True])
        self.fora_da_agenda(disse)

    def test_desfazer_sem_rede_vale_quando_ela_volta(self):
        disse = self.rodar("semRede", perder=(1,))
        self.assertEqual(disse["desfez"], ["duvida", None, True])
        self.assertEqual(disse["sem rede"], [[]])
        self.fora_da_agenda(disse)

    def test_desfazer_depois_que_o_reenvio_confirmou(self):
        disse = self.rodar("jaConfirmado", perder=(1,))
        self.assertEqual(disse["desfez"], ["foi"])
        self.assertIsNone(marcar.agenda_de(fila.ler(self.pasta), "a"))
        self.assertEqual(revisar.ler(self.pasta)["posts"][0]["estado"], "aprovado")
