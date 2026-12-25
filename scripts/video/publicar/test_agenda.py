import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.posts_x import mao
from scripts.video.publicar import acesso, agenda, envio, pacote, test_envio, test_unico, unico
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
        self.codigo = self.guardar(privacidade="private")
        self.guardada = unico.PASTA / self.codigo

    def guardar(self, sem=(), **mudancas):
        dados = json.loads((self.pasta / "pacote.json").read_text()) | mudancas
        (self.pasta / "novo.json").write_text(json.dumps({campo: valor for campo, valor in dados.items() if campo not in sem}))
        return unico.congelar(self.pasta / "novo.json", True)

    def guardar_curto(self):
        (self.pasta / "curto.mp4").write_bytes(self.conteudo[:1500])
        return self.guardar(sem=pacote.DO_LONGO, video="curto.mp4", titulo="Short", privacidade="private")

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
        return agenda.relogio(self.codigo, self.api())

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
        with self.assertRaisesRegex(ErroDeEnvio, "não está agendado"):
            self.bater()

    def test_antes_da_hora_nao_faz_pedido_nenhum(self):
        self.armar()
        self.assertIn("espera", self.bater(MEIA_NOITE - timedelta(seconds=1)))
        self.assertEqual((self.mundo.pedidos, self.recados), ([], []))

    def test_na_hora_sobe_um_privado_avisa_e_nao_repete(self):
        self.armar()
        for volta in range(3):
            self.bater(MEIA_NOITE + volta * 5 * MINUTO)
        self.assertEqual(len(self.novos()), 1)
        video = self.mundo.videos[self.novos()[0]]
        self.assertEqual((video["status"]["privacyStatus"], "publishAt" in video["status"], video["bytes"]), ("private", False, self.conteudo))
        self.assertEqual(len(self.recados), 1)
        for trecho in ("SUBIU e foi lido", "https://youtu.be/video1: private", "começou", "terminou de subir", "capa própria True", "legenda ['serving']"):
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


    def test_o_curto_sobe_privado_sem_capa_nem_legenda(self):
        self.codigo = self.guardar_curto()
        self.armar(libera_repetido=[])
        for volta in range(2):
            self.bater(MEIA_NOITE + volta * 5 * MINUTO)
        video = self.mundo.videos["video1"]
        self.assertEqual((video["status"]["privacyStatus"], video["bytes"]), ("private", self.conteudo[:1500]))
        self.assertEqual((len(self.novos()), len(self.recados), "SUBIU e foi lido" in self.recados[0]), (1, 1, True))
        self.assertFalse([pedido for pedido in self.escreveu() if pedido[1] != test_envio.VIDEOS])

    def test_o_longo_recusado_nao_impede_o_curto(self):
        self.armar(libera_repetido=[])
        self.bater()
        self.assertIn("já tem um vídeo com este título", self.recados[0])
        self.codigo, self.agora = self.guardar_curto(), MEIA_NOITE - MINUTO
        self.armar(libera_repetido=[])
        self.bater()
        self.assertEqual((len(self.novos()), "SUBIU e foi lido" in self.recados[1]), (1, True))

    def test_canal_que_devolve_outra_privacidade_acusa(self):
        self.armar()
        criar = self.mundo.criar_video

        def nao_listado(sessao):
            video = criar(sessao)
            self.mundo.videos[video]["status"]["privacyStatus"] = "unlisted"
            return video

        self.mundo.criar_video = nao_listado
        self.bater()
        self.assertIn("NÃO CONFERE: privacidade", self.recados[0])

    def test_so_a_agenda_aceita_pacote_curto(self):
        guardado = unico.PASTA / self.guardar_curto() / "pacote.json"
        with self.assertRaisesRegex(ErroDeEnvio, "precisa ter exatamente"):
            pacote.ler(guardado)


class Travas(unittest.TestCase):
    def problemas(self, sem=(), **modo):
        with tempfile.TemporaryDirectory() as nome:
            dados = {"video": "v", "descricao": "d", "miniatura": "m", "legenda": "l"}
            for arquivo in dados.values():
                (Path(nome) / arquivo).write_text("x")
            dados |= {"titulo": "T", "duracao_s": 99, "privacidade": "private", "para_criancas": False}
            feito = pacote.Pacote(Path(nome), {campo: valor for campo, valor in dados.items() if campo not in sem}, **modo)
            sonda = {"format": {"duration": "2.5"}, "streams": []}
            with mock.patch.multiple(pacote, problemas_do_video=lambda *_: ["qualidade"], problemas_do_longo=lambda *_: ["longo"]):
                with mock.patch("scripts.video.conferir.base.sondar", return_value=sonda):
                    return pacote.problemas(feito)

    def test_privado_so_passa_pela_agenda(self):
        self.assertIn("só envia como 'unlisted'", self.problemas()[0])
        self.assertEqual(self.problemas(privado=True), ["longo", "qualidade"])

    def test_rascunho_dispensa_so_a_qualidade_do_video(self):
        self.assertEqual(self.problemas(privado=True, rascunho=True), ["longo", "o vídeo tem 2.5 s, esperado 99.0 s"])

    def test_o_curto_nao_pede_capa_legenda_nem_capitulos(self):
        self.assertEqual(self.problemas(sem=pacote.DO_LONGO, privado=True), ["qualidade"])
