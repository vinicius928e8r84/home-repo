import http.client
import threading
import unittest
from urllib.parse import urlencode

from .ajustes import ler_ajustes
from .chave import COMPLETA, KIT_FORA, MAL_COLADA, SEM_FORMULARIO, ServidorDaChave
from .test_kit import ComKit

DONO = "dono@example.com"
CABECALHOS = {"Tailscale-User-Login": DONO, "Host": "chave.test", "Origin": "https://chave.test",
              "Content-Type": "application/x-www-form-urlencoded"}


class GuardandoChave(ComKit):
    def setUp(self):
        super().setUp()
        self.servidor = ServidorDaChave(0, self.pasta / "dados", DONO, self.kit.url)
        threading.Thread(target=self.servidor.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, chave=None, **trocas):
        conexao = http.client.HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=5)
        self.addCleanup(conexao.close)
        cabecalhos = CABECALHOS | {nome.replace("_", "-"): valor for nome, valor in trocas.items()}
        if chave is None:
            conexao.request("GET", "/", headers=cabecalhos)
        else:
            conexao.request("POST", "/guardar", urlencode({"chave": chave}), cabecalhos)
        resposta = conexao.getresponse()
        return resposta.status, resposta.read().decode()

    def guardados(self):
        return ler_ajustes(self.pasta / "dados")

    def test_guarda_a_chave_boa_com_o_formulario_e_so_o_dono_le_o_arquivo(self):
        codigo, pagina = self.pedir(" chave-falsa\n")
        self.assertEqual(codigo, 200)
        self.assertIn(COMPLETA, pagina)
        self.assertEqual(self.guardados(), {"KIT_API_KEY": "chave-falsa", "KIT_FORM_ID": "41"})
        self.assertEqual((self.pasta / "dados" / "ajustes.json").stat().st_mode & 0o777, 0o600)
        self.assertNotIn("chave-falsa", pagina + self.pedir()[1])

    def test_sem_o_formulario_guarda_a_chave_e_diz_o_que_falta(self):
        self.kit.formularios = {1: "outro"}
        self.assertIn(SEM_FORMULARIO, self.pedir("chave-falsa")[1])
        self.assertEqual(self.guardados()["KIT_FORM_ID"], "")

    def test_nao_guarda_chave_que_o_kit_nao_aceita(self):
        self.assertIn(MAL_COLADA, self.pedir("duas palavras aqui")[1])
        self.assertIn("não reconheceu", self.pedir("outra-chave")[1])
        self.kit.permissoes = {"/v4/subscribers"}
        self.assertIn("View forms", self.pedir("chave-falsa")[1])
        self.kit.permissoes = {"/v4/forms"}
        self.assertIn("Add and update subscribers", self.pedir("chave-falsa")[1])
        self.kit.falha = 503
        self.assertIn(KIT_FORA, self.pedir("chave-falsa")[1])
        self.assertEqual(self.guardados(), {})

    def test_nao_guarda_se_o_kit_aceitar_um_pedido_sem_email(self):
        self.kit.sem_email = 201
        self.assertIn(KIT_FORA, self.pedir("chave-falsa")[1])
        self.assertEqual(self.guardados(), {})

    def test_so_o_dono_e_so_pela_propria_pagina(self):
        self.assertEqual(self.pedir("chave-falsa", Origin="https://outro.test")[0], 403)
        self.assertEqual(self.pedir("chave-falsa", Tailscale_User_Login="outro@example.com")[0], 403)
        self.assertEqual(self.pedir(Tailscale_User_Login="outro@example.com")[0], 404)
        self.assertEqual(self.guardados(), {})


if __name__ == "__main__":
    unittest.main()
