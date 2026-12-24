import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from scripts.coletor import x_conta, x_entrada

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


class SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Conta(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.arquivo = Path(temporaria.name) / "x/conta.json"

    def entrar(self):
        self.assertEqual(x_conta.concluir_login(PEDIDO, "codigo", self.arquivo, XFalso()), "dona")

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


class Pagina(unittest.TestCase):
    def setUp(self):
        self.feitos = []
        self.entrada = x_entrada.Entrada(VOLTA, lambda *tudo: self.feitos.append(tudo) or "dona")
        servidor = x_entrada.servidor(self.entrada, 0)
        self.linha = threading.Thread(target=servidor.serve_forever)
        self.linha.start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(self.linha.join)
        self.addCleanup(servidor.shutdown)
        self.base = f"http://127.0.0.1:{servidor.server_port}"

    def abrir(self, caminho, dados=None):
        try:
            resposta = urllib.request.build_opener(SemRedirecionar).open(self.base + caminho, dados, timeout=5)
        except urllib.error.HTTPError as erro:
            resposta = erro
        with resposta:
            return resposta.status, resposta.headers, resposta.read().decode()

    def test_do_formulario_ate_pronto_e_a_pagina_se_fecha(self):
        self.assertIn("Client ID", self.abrir("/")[2])
        codigo, cabecalhos, _ = self.abrir("/entrar", urlencode(CONTA).encode())
        destino = parse_qs(urlsplit(cabecalhos["Location"]).query)
        self.assertEqual((codigo, destino["redirect_uri"], destino["scope"]), (303, [VOLTA], [x_conta.ESCOPOS]))
        self.assertEqual(self.abrir("/volta?code=c&state=errado")[0], 400)
        self.assertEqual(self.feitos, [])
        self.assertIn("@dona", self.abrir(f"/volta?code=c&state={destino['state'][0]}")[2])
        pedido, codigo = self.feitos[0]
        self.assertEqual((pedido["client_id"], pedido["volta"], codigo), ("id", VOLTA, "c"))
        self.linha.join(5)
        self.assertFalse(self.linha.is_alive())

    def test_resposta_estragada_do_x_avisa_e_deixa_tentar_de_novo(self):
        def concluir(*_):
            raise ValueError

        self.entrada.concluir = concluir
        _, cabecalhos, _ = self.abrir("/entrar", urlencode(CONTA).encode())
        estado = parse_qs(urlsplit(cabecalhos["Location"]).query)["state"][0]
        self.assertEqual(self.abrir(f"/volta?code=c&state={estado}")[0], 502)
        self.assertEqual(self.abrir("/")[0], 200)

    def test_volta_sem_pedido_nao_conclui(self):
        self.assertEqual(self.abrir("/volta?code=c&state=")[0], 400)
        self.assertEqual(self.abrir("/entrar", b"client_id=id")[0], 400)
        self.assertEqual(self.feitos, [])
