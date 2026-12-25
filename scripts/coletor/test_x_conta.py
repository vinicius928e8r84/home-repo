import base64
import hashlib
import json
import tempfile
import time
import traceback
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from scripts.coletor import guarda, x_conta

VOLTA = "https://exemplo.test/volta"
CONTA = {"client_id": "id", "client_secret": "par"}
PEDIDO = {**CONTA, "volta": VOLTA, "estado": "e", "verificador": "v"}


class XFalso:
    def __init__(self, recusa=None):
        self.recusa = recusa
        self.pedidos = []

    def __call__(self, url, dados, cabecalhos):
        self.pedidos.append((url, dados, cabecalhos))
        if self.recusa:
            raise x_conta.Recusou(self.recusa)
        if url.endswith("/users/me"):
            return {"data": {"id": "42", "username": "dona"}}
        numero = len(self.pedidos)
        return {"access_token": f"a{numero}", "refresh_token": f"r{numero}", "expires_in": 7200}


class Conta(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.arquivo = Path(temporaria.name) / "x/conta.json"

    def entrar(self):
        conta, nome = x_conta.concluir_login(PEDIDO, "codigo", XFalso())
        self.assertEqual((nome, conta["id"], self.arquivo.exists()), ("dona", "42", False))
        x_conta.salvar(conta, self.arquivo)

    def test_pede_so_leitura_e_o_desafio_confere_com_o_verificador(self):
        destino, pedido = x_conta.pedido_de_login(CONTA, VOLTA)
        campos = parse_qs(urlsplit(destino).query)
        self.assertEqual(campos["scope"], ["tweet.read users.read offline.access"])
        certo = base64.urlsafe_b64encode(hashlib.sha256(pedido["verificador"].encode()).digest()).decode().rstrip("=")
        self.assertEqual((campos["code_challenge"], campos["code_challenge_method"]), ([certo], ["S256"]))
        self.assertNotIn(pedido["verificador"], destino)
        self.assertNotIn("client_secret", campos)

    def test_login_novo_que_falha_no_fim_nao_estraga_o_que_funcionava(self):
        self.entrar()
        antes = self.arquivo.read_text()

        def sem_credito(url, dados, cabecalhos):
            if url.endswith("/users/me"):
                raise x_conta.Recusou(402)
            return XFalso()(url, dados, cabecalhos)

        with mock.patch.object(guarda, "trocar") as gravou, self.assertRaises(x_conta.Recusou):
            x_conta.concluir_login(PEDIDO, "codigo", sem_credito)
        gravou.assert_not_called()
        self.assertEqual(self.arquivo.read_text(), antes)

    def test_erro_do_x_nao_mostra_endereco_nem_chave(self):
        endereco, chave = "https://exemplo.test/chave-no-endereco", "chave-no-cabecalho"
        recusa = urllib.error.HTTPError(endereco, 401, chave, {}, None)
        with mock.patch.object(urllib.request, "urlopen", side_effect=recusa), self.assertRaises(x_conta.Recusou) as visto:
            x_conta.http(endereco, {"client_secret": chave}, {"Authorization": chave})
        mostrado = "".join(traceback.format_exception(visto.exception))
        self.assertEqual(str(visto.exception), "o X respondeu 401")
        self.assertNotIn("exemplo.test", mostrado)
        self.assertNotIn("HTTPError", mostrado)

    def test_login_guarda_so_para_o_dono(self):
        self.entrar()
        self.assertEqual(self.arquivo.stat().st_mode & 0o077, 0)
        self.assertEqual(x_conta.abrir(self.arquivo, XFalso())[0], "42")

    def test_token_vencido_renova_e_guarda_o_novo(self):
        self.entrar()
        conta = json.loads(self.arquivo.read_text())
        x_conta.salvar({**conta, "vence": time.time(), "renovar": "velho"}, self.arquivo)
        falso = XFalso()
        self.assertEqual(x_conta.abrir(self.arquivo, falso)[1], {"Authorization": "Bearer a1"})
        self.assertEqual(falso.pedidos[0][1]["refresh_token"], "velho")
        self.assertEqual(json.loads(self.arquivo.read_text())["renovar"], "r1")

    def test_so_recusa_do_login_pede_para_entrar_de_novo(self):
        self.entrar()
        conta = json.loads(self.arquivo.read_text())
        x_conta.salvar({**conta, "vence": 0}, self.arquivo)
        with self.assertRaises(x_conta.PrecisaEntrar):
            x_conta.abrir(self.arquivo, XFalso(recusa=400))
        with self.assertRaises(x_conta.Recusou):
            x_conta.abrir(self.arquivo, XFalso(recusa=503))
