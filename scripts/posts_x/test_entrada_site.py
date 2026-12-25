import contextlib
import json
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda
from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import entrada_site, fila, site
from scripts.posts_x.test_site import navegador_existe
from scripts.posts_x.x_falso_site import SiteFalso

RAIZ = Path(__file__).resolve().parents[2]
TEM_TELA = all(map(shutil.which, ("Xvfb", "x11vnc", "websockify"))) and (entrada_site.NOVNC / "vnc.html").exists()
MORRE = """
import time
from scripts.posts_x import entrada_site
entrada_site.fechar_ao_ser_morto()
with entrada_site.tela() as (_, porta, _):
    print(porta, flush=True)
    time.sleep(60)
"""


def atende(porta):
    with socket.socket() as tentativa:
        return not tentativa.connect_ex(("127.0.0.1", porta))


class Pasta(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona/posts"
        self.pasta.mkdir(parents=True)
        self.perfil = Path(temporaria.name) / "navegador"

    def ligar(self, *nomes):
        for nome in (entrada_site.LIGADO, *nomes):
            (self.pasta / nome).touch()


class Portoes(Pasta):
    def setUp(self):
        super().setUp()
        for modulo, nome in ((site, "janela"), (entrada_site, "tela"), (entrada_site, "publicada")):
            trava = mock.patch.object(modulo, nome, side_effect=AssertionError(f"abriu {nome}"))
            trava.start()
            self.addCleanup(trava.stop)

    def recusa(self, funcao, **mais):
        with self.assertRaises(entrada_site.Recusa) as pego:
            funcao(self.pasta, perfil=self.perfil, **mais)
        self.assertFalse(self.perfil.exists())
        return str(pego.exception)

    def test_sem_o_sim_dele_nada_abre(self):
        self.assertIn("desligado", self.recusa(entrada_site.entrar, dizer=print))
        self.assertIn("desligado", self.recusa(entrada_site.conferir))

    def test_a_entrada_nao_abre_com_o_robo_ligado(self):
        for nome in (site.LIGADO, site.LIGADO_DO_SININHO):
            self.setUp()
            self.ligar(nome)
            self.assertIn(nome, self.recusa(entrada_site.entrar, dizer=print))

    def test_conferir_nao_abre_com_tudo_parado(self):
        for nome in ("PARAR", site.PARADO):
            self.setUp()
            self.ligar(nome)
            self.assertIn(nome, self.recusa(entrada_site.conferir))

    def test_com_um_envio_em_andamento_nada_abre(self):
        self.ligar()
        with guarda.tranca(self.pasta / "rodada"):
            self.assertIn("andamento", self.recusa(entrada_site.entrar, dizer=print))
            self.assertIn("andamento", self.recusa(entrada_site.conferir))

    def test_com_a_tela_aberta_nenhum_envio_comeca(self):
        self.ligar()

        def abrir():
            with self.assertRaises(BlockingIOError), guarda.tranca(self.pasta / "rodada", esperar=False):
                pass
            raise KeyError("conferido")

        with mock.patch.object(entrada_site, "tela", abrir), self.assertRaises(KeyError):
            entrada_site.entrar(self.pasta, print, perfil=self.perfil)

    def test_os_comandos_saem_com_o_motivo_quando_desligados(self):
        with mock.patch.object(fila, "PASTA", self.pasta):
            for comando in ("entrar-site", "conferir-site"):
                with self.assertRaises(SystemExit) as saida:
                    linha_de_comando.main([comando])
                self.assertIn("desligado", str(saida.exception.code), comando)

    def test_so_a_parada_do_conferir_avisa_o_chief(self):
        for erro, avisos in ((entrada_site.Parou("parei"), 1), (entrada_site.Recusa("desligado"), 0)):
            with mock.patch.object(entrada_site, "conferir", side_effect=erro):
                with mock.patch.object(linha_de_comando, "avisar") as avisar, self.assertRaises(SystemExit):
                    linha_de_comando.main(["conferir-site"])
            self.assertEqual(avisar.call_count, avisos, erro)


class NaRedePrivada(unittest.TestCase):
    def setUp(self):
        self.chamadas, self.em_uso = [], {}

    def rodar(self, comando, **_):
        self.chamadas.append(comando[1:])
        dados = {"TCP": self.em_uso} if comando[1:3] == ["serve", "status"] else {"Self": {"DNSName": "vps.exemplo.ts.net."}}
        return subprocess.CompletedProcess(comando, 0, stdout=json.dumps(dados))

    def test_publica_so_na_rede_privada_e_tira_mesmo_com_erro(self):
        with self.assertRaises(KeyError), entrada_site.publicada(1234, self.rodar) as endereco:
            self.assertEqual(endereco, "https://vps.exemplo.ts.net:8497/vnc.html?autoconnect=1&resize=scale")
            raise KeyError
        self.assertEqual(self.chamadas[-2:], [["serve", "--bg", "--https=8497", "http://127.0.0.1:1234"], ["serve", "--https=8497", "off"]])
        self.assertNotIn("funnel", str(self.chamadas))

    def test_nao_toma_a_porta_de_outro(self):
        self.em_uso = {"8497": {"HTTPS": True}}
        with self.assertRaises(entrada_site.Recusa), entrada_site.publicada(1234, self.rodar):
            self.fail("publicou")
        self.assertEqual(self.chamadas, [["serve", "status", "--json"]])


@unittest.skipUnless(TEM_TELA, "sem Xvfb, x11vnc, websockify ou noVNC")
class TelaRemota(unittest.TestCase):
    def test_pede_senha_so_atende_nesta_maquina_e_some_ao_sair(self):
        portas = [entrada_site._porta_livre(), entrada_site._porta_livre()]
        with mock.patch.object(entrada_site, "_porta_livre", side_effect=portas):
            with entrada_site.tela() as (_, web, senha):
                self.assertEqual((web, len(senha)), (portas[1], 8))
                with urllib.request.urlopen(f"http://127.0.0.1:{web}/vnc.html", timeout=10) as pagina:
                    self.assertEqual(pagina.status, 200)
                with socket.create_connection(("127.0.0.1", portas[0]), timeout=10) as vnc:
                    self.assertTrue(vnc.recv(12).startswith(b"RFB "))
                    vnc.sendall(b"RFB 003.008\n")
                    quantos = vnc.recv(1)[0]
                    self.assertEqual(list(vnc.recv(quantos)), [2])
                abertas = self.escutando(portas)
                self.assertTrue(abertas)
                self.assertLessEqual(abertas, {"0100007F", "00000000000000000000000001000000"})
        self.assertEqual([atende(porta) for porta in portas], [False, False])

    def escutando(self, portas):
        enderecos = set()
        for arquivo in ("/proc/net/tcp", "/proc/net/tcp6"):
            for linha in Path(arquivo).read_text().splitlines()[1:]:
                local, estado = linha.split()[1], linha.split()[3]
                endereco, porta = local.split(":")
                if estado == "0A" and int(porta, 16) in portas:
                    enderecos.add(endereco)
        return enderecos

    def test_morto_de_fora_nao_deixa_a_tela_de_pe(self):
        processo = subprocess.Popen([sys.executable, "-c", MORRE], cwd=RAIZ, stdout=subprocess.PIPE, text=True)
        self.addCleanup(processo.kill)
        porta = int(processo.stdout.readline())
        self.assertTrue(atende(porta))
        processo.send_signal(signal.SIGTERM)
        processo.wait(30)
        processo.stdout.close()
        self.assertFalse(atende(porta))


@unittest.skipUnless(navegador_existe(), "sem Chromium nem Playwright neste ambiente")
class ConferirNoSite(Pasta):
    def setUp(self):
        super().setUp()
        self.falso = SiteFalso(mock.Mock(publicar=lambda _: "1"))
        self.addCleanup(self.falso.fechar)
        self.ligar()

    def conferir(self):
        return entrada_site.conferir(self.pasta, self.falso.base, self.perfil, 8000)

    def test_confere_sem_mexer_e_sem_deixar_nada_sair(self):
        with site.janela(self.perfil) as pagina:
            self.falso.falhas = ["escreve_sozinho"]
            with pagina.expect_response("**/enviar"):
                pagina.goto(f"{self.falso.base}/compose/post")
        self.assertEqual(len(self.falso.enviados), 1)
        for falha in ("escreve_sozinho", "vigia"):
            self.falso.falhas = [falha]
            self.assertIn("@fromvinicius", self.conferir(), falha)
        self.assertEqual((len(self.falso.enviados), self.falso.mexidas), (1, []))
        self.assertFalse((self.pasta / site.PARADO).exists())

    def test_tela_diferente_para_o_robo(self):
        for falha in ("login", "outro_endereco", "senha", "captcha", "desafio", "faixa", "outra_conta", "botao"):
            self.setUp()
            self.ligar(site.LIGADO)
            self.falso.falhas = [falha]
            self.assertRaises(entrada_site.Parou, self.conferir)
            self.assertTrue((self.pasta / site.PARADO).exists(), falha)
            self.assertFalse((self.pasta / site.LIGADO).exists(), falha)
            self.assertEqual(self.falso.enviados, [], falha)


@unittest.skipUnless(TEM_TELA and navegador_existe(), "sem tela remota ou sem Chromium")
class EntrarPelaTela(Pasta):
    def setUp(self):
        super().setUp()
        self.falso = SiteFalso(None)
        self.addCleanup(self.falso.fechar)
        self.ligar()
        self.dito, self.portas = [], []

    @contextlib.contextmanager
    def publicar(self, porta):
        self.portas.append(porta)
        yield "https://falso/vnc.html"

    def entrar(self, prazo_s=30):
        with mock.patch.object(entrada_site, "publicada", self.publicar), mock.patch.object(entrada_site, "PRAZO_S", prazo_s):
            return entrada_site.entrar(self.pasta, self.dito.append, self.falso.base, self.perfil)

    def test_fecha_a_tela_quando_ele_entra(self):
        self.assertIn("entrou como @fromvinicius", self.entrar())
        self.assertIn("https://falso/vnc.html", self.dito[0])
        self.assertEqual(self.perfil.stat().st_mode & 0o777, 0o700)
        self.assertFalse(atende(self.portas[0]))

    def test_sem_entrar_na_conta_certa_fecha_no_prazo(self):
        for falhas in (["fica"], ["", "outra_conta"]):
            self.falso.falhas = list(falhas)
            with self.assertRaises(entrada_site.Recusa) as pego:
                self.entrar(prazo_s=4)
            self.assertIn("não entrou", str(pego.exception), falhas)
            self.assertFalse(atende(self.portas[-1]), falhas)


if __name__ == "__main__":
    unittest.main()
