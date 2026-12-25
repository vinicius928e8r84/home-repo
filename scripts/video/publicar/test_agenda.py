import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.posts_x import mao
from scripts.video.publicar import acesso, agenda, envio, pacote, test_envio, test_unico
from scripts.video.publicar.api import ErroDeEnvio

MEIA_NOITE = datetime(2026, 12, 26, 3, tzinfo=UTC)
MINUTO = timedelta(minutes=1)


class Agenda(test_unico.ComSim):
    def setUp(self):
        super().setUp()
        self.recados, self.tell = [], True
        self.agora = MEIA_NOITE - 10 * MINUTO
        trocas = ((agenda, "agora", lambda: self.agora), (mao, "avisar", self.avisar))
        for onde, nome, valor in trocas:
            alvo = mock.patch.object(onde, nome, valor)
            alvo.start()
            self.addCleanup(alvo.stop)
        self.no_canal("antigo")

    def avisar(self, recado):
        self.recados.append(recado)
        return self.tell

    def no_canal(self, video):
        self.mundo.videos[video] = {
            "id": video, "snippet": {"title": "I fix my codebase"}, "status": {"uploadStatus": "processed"},
            "contentDetails": {}, "bytes": b"",
        }

    def pedido(self, **mudancas):
        base = {
            "quando": "2026-12-26T00:00", "ate": "2026-12-26T02:00", "libera_repetido": ["antigo"],
            "aceita_rascunho_720p": True, "ordem_do_dono": "a meia noite",
        }
        return SimpleNamespace(**{**base, **mudancas})

    def armar(self, **mudancas):
        return agenda.armar(self.codigo, self.pedido(**mudancas))

    def bater(self, momento=MEIA_NOITE):
        self.agora = momento
        return agenda.relogio(self.api)[0]

    def novos(self):
        return [video for video in self.mundo.videos if video != "antigo"]

    def escreveu(self):
        return [pedido for pedido in self.mundo.pedidos if pedido[0] != "GET" and pedido[1] != "/token"]

    def parou(self, trecho):
        self.assertIn(trecho, self.recados[-1])
        self.assertEqual((len(self.recados), self.escreveu(), self.novos()), (1, [], []))

    def test_meia_noite_do_dono_sao_quatro_na_vps(self):
        quando, limite = self.armar()
        self.assertEqual((quando, limite), (MEIA_NOITE, MEIA_NOITE + 120 * MINUTO))
        self.assertEqual(agenda.nos_dois(quando), "26/12 00:00:00 do dono (26/12 04:00:00 na VPS)")

    def test_hora_passada_longe_invertida_ou_com_fuso_nao_arma(self):
        ruins = (
            {"quando": "2026-12-25T23:00"}, {"quando": "2026-12-27T00:00", "ate": "2026-12-27T02:00"},
            {"ate": "2026-12-26T00:00"}, {"quando": "2026-12-26T00:00+00:00"},
        )
        for ruim in ruins:
            with self.subTest(ruim=ruim), self.assertRaises(ErroDeEnvio):
                self.armar(**ruim)
        self.assertEqual(agenda.relogio(self.api), [])

    def test_antes_da_hora_nao_faz_pedido_nenhum(self):
        self.armar()
        self.assertIn("espera", self.bater(MEIA_NOITE - timedelta(seconds=1)))
        self.assertEqual((self.mundo.pedidos, self.recados), ([], []))

    def test_na_hora_sobe_um_nao_listado_avisa_e_nao_repete(self):
        self.armar()
        for volta in range(3):
            self.bater(MEIA_NOITE + volta * 5 * MINUTO)
        self.assertEqual(len(self.novos()), 1)
        video = self.mundo.videos[self.novos()[0]]
        self.assertEqual((video["status"]["privacyStatus"], "publishAt" in video["status"], video["bytes"]), ("unlisted", False, self.conteudo))
        self.assertEqual(len(self.recados), 1)
        for trecho in ("SUBIU e foi lido", "https://youtu.be/video1: unlisted", "começou", "terminou de subir", "capa própria True", "legenda ['serving']"):
            self.assertIn(trecho, self.recados[0])
        self.assertNotIn("antigo", self.recados[0])

    def test_morto_no_meio_continua_a_mesma_sessao(self):
        self.armar()

        def morrer():
            raise KeyboardInterrupt

        with self.no_pedaco(1000, morrer), self.assertRaises(KeyboardInterrupt):
            self.bater()
        self.bater(MEIA_NOITE + 5 * MINUTO)
        self.assertEqual((len(self.mundo.sessoes), len(self.novos()), len(self.recados)), (1, 1, 1))

    def test_internet_fora_espera_a_proxima_batida(self):
        self.armar()
        self.mundo.falhas += [("PUT", test_envio.VIDEOS, 503)] * envio.TENTATIVAS
        self.assertIn("a próxima batida continua", self.bater())
        self.assertEqual(self.recados, [])
        self.bater(MEIA_NOITE + 5 * MINUTO)
        self.assertEqual((len(self.mundo.sessoes), len(self.novos()), len(self.recados)), (1, 1, 1))

    def test_renovar_o_acesso_com_erro_passageiro_nao_desiste(self):
        self.armar()
        self.mundo.falhas += [("POST", "/token", 503)] * envio.TENTATIVAS
        self.assertIn("a próxima batida continua", self.bater())

    def test_passou_do_limite_desiste_e_avisa(self):
        self.armar()
        self.bater(MEIA_NOITE + 120 * MINUTO)
        self.parou("passou do limite")
        self.assertIn("nenhum vídeo novo", self.recados[0])

    def test_cancelado_nao_sai(self):
        self.armar()
        (self.guardada / "CANCELADO").touch()
        self.bater()
        self.parou("cancelado")

    def test_parar_tudo_segura(self):
        self.armar()
        (self.posts / "PARAR").touch()
        self.bater()
        self.parou("PARAR")

    def test_agenda_ou_arquivo_trocado_nao_sai(self):
        self.armar()
        caminho = self.guardada / "agenda.json"
        original = json.loads(caminho.read_text())
        acesso.gravar(caminho, {**original, "limite": "2027-01-01T00:00:00+00:00"})
        self.bater()
        self.parou("a agenda mudou")

    def test_capa_trocada_nao_sai(self):
        self.armar()
        self.mudar("capa", b"outra")
        self.bater()
        self.parou("mudou")

    def test_so_o_video_liberado_nao_barra(self):
        self.armar()
        self.no_canal("outro")
        self.bater()
        self.assertIn("já tem um vídeo com este título (https://youtu.be/outro)", self.recados[0])
        self.assertEqual(self.escreveu(), [])

    def test_o_mesmo_conteudo_so_arma_uma_vez(self):
        self.armar()
        with self.assertRaisesRegex(ErroDeEnvio, "já foi agendado"):
            self.armar(quando="2026-12-26T00:30")

    def test_aviso_que_falhou_tenta_de_novo_sem_reenviar(self):
        self.armar()
        self.tell = False
        self.bater()
        escritos, self.tell = len(self.escreveu()), True
        for volta in (1, 2):
            self.bater(MEIA_NOITE + volta * 5 * MINUTO)
        self.assertEqual((len(self.recados), len(self.escreveu()), len(self.novos())), (2, escritos, 1))

    def test_processando_le_de_novo_na_outra_batida(self):
        self.armar()
        with mock.patch.object(envio, "pendencias", return_value=["o YouTube ainda processa"]):
            self.assertIn("lê de novo", self.bater())
        self.assertEqual(self.recados, [])
        self.bater(MEIA_NOITE + 5 * MINUTO)
        self.assertEqual((len(self.recados), len(self.novos())), (1, 1))

    def test_duracao_errada_acusa(self):
        self.armar()
        self.duracao = "PT1M"
        self.bater()
        self.assertIn("NÃO CONFERE: duração", self.recados[0])


class Rascunho(unittest.TestCase):
    def test_dispensa_so_a_qualidade_do_video(self):
        with tempfile.TemporaryDirectory() as nome:
            for arquivo in ("v", "d", "m", "l"):
                (Path(nome) / arquivo).write_text("x")
            dados = {"video": "v", "descricao": "d", "miniatura": "m", "legenda": "l", "titulo": "T", "duracao_s": 99}
            normal = pacote.Pacote(Path(nome), dados)
            sonda = {"format": {"duration": "2.5"}, "streams": []}
            trocas = {"problemas_do_video": ["qualidade"], "problemas_da_miniatura": [], "problemas_da_legenda": [], "falas": []}
            trocas |= {"problemas_dos_textos": [], "problemas_dos_capitulos": [], "problemas_das_travas": ["trava"]}
            with mock.patch.multiple(pacote, **{nome: mock.Mock(side_effect=lambda *_, v=valor: list(v)) for nome, valor in trocas.items()}):
                with mock.patch("scripts.video.conferir.base.sondar", return_value=sonda):
                    achados = [pacote.problemas(p) for p in (normal, normal._replace(rascunho=True))]
        self.assertEqual(achados, [["trava", "qualidade"], ["trava", "o vídeo tem 2.5 s, esperado 99.0 s"]])
