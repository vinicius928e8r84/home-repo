import contextlib
import io
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

from scripts.coletor import x_conta, x_entrada

VOLTA = "https://exemplo.test/volta"
CHAVES = {"client_id": "id", "client_secret": "par"}
CONTA = {"acesso": "a1", "id": "42"}


class SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Pagina(unittest.TestCase):
    def setUp(self):
        self.feitos, self.salvos = [], []
        self.nome = "dona"
        self.entrada = x_entrada.Entrada(VOLTA, self.concluir, self.salvos.append)
        self.servidor = x_entrada.servidor(self.entrada, 0)
        self.linha = threading.Thread(target=x_entrada.ficar_aberta, args=(self.servidor, 30))
        self.linha.start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.linha.join)
        self.addCleanup(self.servidor.shutdown)
        self.base = f"http://127.0.0.1:{self.servidor.server_port}"

    def concluir(self, pedido, codigo):
        self.feitos.append((pedido, codigo))
        if isinstance(self.nome, Exception):
            raise self.nome
        return CONTA, self.nome

    def abrir(self, caminho, **dados):
        corpo = urlencode(dados).encode() if dados else None
        try:
            resposta = urllib.request.build_opener(SemRedirecionar).open(self.base + caminho, corpo, timeout=5)
        except urllib.error.HTTPError as erro:
            resposta = erro
        with resposta:
            self.assertEqual((resposta.headers["Cache-Control"], resposta.headers["Referrer-Policy"]), ("no-store", "no-referrer"))
            return resposta.status, resposta.headers, resposta.read().decode()

    def entrar(self):
        codigo, cabecalhos, _ = self.abrir("/entrar", codigo=self.entrada.codigo, **CHAVES)
        self.assertEqual(codigo, 303)
        return parse_qs(urlsplit(cabecalhos["Location"]).query)["state"][0]

    def voltar(self, estado):
        return self.abrir(f"/volta?code=c&state={estado}")

    def confirmar(self, resposta):
        return self.abrir("/confirmar", codigo=self.entrada.conta["codigo"], resposta=resposta)


class Caminho(Pagina):
    def test_do_endereco_ate_o_dono_confirmar_e_a_pagina_se_fecha(self):
        endereco = urlsplit(self.entrada.endereco())
        self.assertEqual(endereco.netloc, "exemplo.test")
        self.assertIn("Client ID", self.abrir(endereco.path)[2])
        estado = self.entrar()
        self.assertIn("@dona", self.voltar(estado)[2])
        self.assertIn("@dona", self.voltar(estado)[2])
        self.assertEqual((len(self.feitos), self.salvos), (1, []))
        self.assertIn("Pronto", self.confirmar("sim")[2])
        self.assertEqual(self.salvos, [CONTA])
        self.linha.join(5)
        self.assertFalse(self.linha.is_alive())

    def test_conta_errada_nao_e_guardada_e_da_para_tentar_com_a_certa(self):
        velho = self.entrada.codigo
        self.voltar(self.entrar())
        texto = self.confirmar("nao")[2]
        self.assertIn(f"/{self.entrada.codigo}", texto)
        self.assertEqual(self.salvos, [])
        self.assertEqual(self.abrir(f"/{velho}")[0], 404)
        self.assertEqual(self.abrir(f"/{self.entrada.codigo}")[0], 200)

    def test_envio_repetido_nao_anula_o_que_estava_em_andamento(self):
        primeiro = self.entrar()
        self.entrar()
        self.assertEqual(self.voltar(primeiro)[0], 200)
        self.assertEqual(self.feitos[0][0]["client_id"], "id")

    def test_o_x_recusa_e_da_para_tentar_de_novo(self):
        for self.nome in (ValueError(), x_conta.Recusou(402), OSError()):
            codigo, _, texto = self.voltar(self.entrar())
            self.assertEqual(codigo, 502)
            self.assertIn(f"/{self.entrada.codigo}", texto)
        self.assertEqual(self.abrir(f"/volta?state={self.entrar()}")[0], 400)

    def test_nome_da_conta_nao_vira_codigo_na_pagina(self):
        self.nome = "<script>"
        self.assertNotIn("<script>", self.voltar(self.entrar())[2] + self.confirmar("sim")[2])


class Porta(Pagina):
    def test_sem_o_codigo_ninguem_abre_nem_envia(self):
        for caminho in ("/", "/entrar", "/confirmar", "/None", "/errado"):
            self.assertEqual(self.abrir(caminho)[0], 404)
        self.assertEqual(self.abrir("/entrar", codigo="errado", **CHAVES)[0], 400)
        self.assertEqual(self.abrir("/entrar", **CHAVES)[0], 400)
        self.assertEqual(self.abrir("/outra", codigo=self.entrada.codigo, **CHAVES)[0], 400)
        self.assertEqual(self.abrir("/entrar", codigo=self.entrada.codigo, client_id="id")[0], 400)
        self.assertEqual(self.entrada.pedidos, {})

    def test_o_codigo_so_serve_uma_vez(self):
        velho = self.entrada.codigo
        self.voltar(self.entrar())
        self.assertEqual(self.abrir(f"/{velho}")[0], 404)
        self.assertEqual(self.abrir("/entrar", codigo=velho, **CHAVES)[0], 400)

    def test_volta_ou_confirmacao_de_outra_pessoa_nao_entra(self):
        self.entrar()
        for estado in ("", "errado"):
            self.assertEqual(self.voltar(estado)[0], 400)
        self.assertEqual(self.abrir("/confirmar", codigo="", resposta="sim")[0], 400)
        self.voltar(self.entrar())
        self.assertEqual(self.abrir("/confirmar", codigo="errado", resposta="sim")[0], 400)
        self.assertEqual(self.voltar("errado")[0], 400)
        self.assertEqual(self.salvos, [])

    def test_so_atende_a_propria_maquina(self):
        self.assertEqual(self.servidor.server_address[0], "127.0.0.1")

    def test_formulario_grande_ou_com_tamanho_invalido_e_recusado(self):
        self.assertEqual(self.abrir("/entrar", codigo=self.entrada.codigo, client_id="i" * 5000, client_secret="p")[0], 413)
        for tamanho in ("-1", "abc"):
            with socket.create_connection(self.servidor.server_address, timeout=5) as conexao:
                conexao.sendall(f"POST /entrar HTTP/1.0\r\nContent-Length: {tamanho}\r\n\r\n".encode())
                self.assertIn(b" 413 ", conexao.recv(100))

    def test_nada_vai_para_o_registro(self):
        with contextlib.redirect_stderr(io.StringIO()) as saida:
            estado = self.entrar()
            self.nome = AttributeError("chave-no-erro")
            with self.assertRaises(OSError):
                self.voltar(estado)
        self.assertEqual(saida.getvalue(), "")


class Prazo(Pagina):
    def parada(self):
        conexao = socket.create_connection(self.servidor.server_address, timeout=5)
        self.addCleanup(conexao.close)
        conexao.sendall(b"POST /entrar HTTP/1.0\r\nContent-Length: 10\r\n\r\n")
        return conexao

    def test_conexao_parada_nao_trava_os_outros(self):
        self.parada()
        self.assertEqual(self.abrir("/")[0], 404)

    def test_conexao_parada_cai_no_prazo(self):
        self.assertLessEqual(x_entrada.Atendente.timeout, 30)
        with mock.patch.object(x_entrada.Atendente, "timeout", 0.3):
            self.assertEqual(self.parada().recv(100), b"")


class Programa(unittest.TestCase):
    def test_fecha_no_prazo_e_apaga_o_endereco(self):
        with tempfile.TemporaryDirectory() as nome:
            arquivo = Path(nome) / "x/endereco.txt"
            vistos = []

            def aberta(pagina, segundos):
                vistos.append((arquivo.read_text(), arquivo.stat().st_mode & 0o077, segundos))
                x_entrada_ficar(pagina, 0.1)

            x_entrada_ficar = x_entrada.ficar_aberta
            comeco = time.monotonic()
            with (
                mock.patch.object(x_entrada, "ENDERECO", arquivo),
                mock.patch.object(x_entrada, "ficar_aberta", aberta),
                contextlib.redirect_stdout(io.StringIO()) as saida,
            ):
                self.assertEqual(x_entrada.main(["--volta", VOLTA, "--porta", "0", "--minutos", "2"]), 1)
            self.assertLess(time.monotonic() - comeco, 5)
            [(endereco, aberto_a_outros, segundos)] = vistos
            self.assertRegex(endereco, r"^https://exemplo\.test/[\w-]{32}\n$")
            self.assertEqual((aberto_a_outros, segundos, arquivo.exists()), (0, 120, False))
            self.assertNotIn(endereco.strip().rsplit("/", 1)[1], saida.getvalue())
