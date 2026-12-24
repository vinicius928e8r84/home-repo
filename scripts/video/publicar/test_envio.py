import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.publicar import acesso, envio, pacote, youtube_falso
from scripts.video.publicar.api import Api, ErroDeEnvio, FalhaPassageira, Pedido

VIDEOS = "/upload/youtube/v3/videos"
LEGENDAS = "/upload/youtube/v3/captions"
SRT = "1\n00:00:00,000 --> 00:00:02,000\nHi\n"


class ComServidor(unittest.TestCase):
    def setUp(self):
        self.servidor, self.base = youtube_falso.ligar()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)
        self.mundo = self.servidor.mundo
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        acesso.gravar(self.pasta / "cliente.json", {"installed": {"client_id": "a", "client_secret": "b"}})
        acesso.gravar(self.pasta / "acesso.json", {"refresh_token": "r"})
        self.conteudo = bytes(range(250)) * 10
        self.pacote = self.fazer_pacote()
        self.esperas = []
        for alvo in (mock.patch.object(pacote, "problemas", return_value=[]), mock.patch.object(envio, "PEDACO", 1000)):
            alvo.start()
            self.addCleanup(alvo.stop)

    def fazer_pacote(self, **mudancas):
        arquivos = {"v.mp4": self.conteudo, "d.txt": b"What this is.\n", "m.png": b"\x89PNG123", "l.srt": SRT.encode()}
        for nome, corpo in arquivos.items():
            (self.pasta / nome).write_bytes(corpo)
        dados = {
            "video": "v.mp4", "titulo": "I fix my codebase", "descricao": "d.txt", "miniatura": "m.png", "legenda": "l.srt",
            "canal": youtube_falso.CANAL, "privacidade": "unlisted", "para_criancas": False, "duracao_s": 2.5, **mudancas,
        }
        (self.pasta / "pacote.json").write_text(json.dumps(dados))
        return pacote.ler(self.pasta / "pacote.json")

    def enviar(self):
        api = Api(acesso.Credencial(self.pasta, self.base + "/token"), self.base, self.esperas.append)
        return envio.enviar(api, self.pacote, self.pasta)

    def perder_a_ultima_resposta(self):
        original = self.mundo.criar_video

        def criar(sessao):
            self.mundo.falhas.append(("RESPOSTA", VIDEOS, 1))
            return original(sessao)

        self.mundo.criar_video = criar

    def recusa(self, trecho):
        with self.assertRaises(ErroDeEnvio) as erro:
            self.enviar()
        self.assertIn(trecho, str(erro.exception))


class Envio(ComServidor):
    def test_envia_nao_listado_com_miniatura_e_legenda_e_le_tudo_de_volta(self):
        self.assertEqual(self.enviar(), ("https://youtu.be/video1", [], []))
        video = self.mundo.videos["video1"]
        self.assertEqual(video["bytes"], self.conteudo)
        self.assertEqual((video["status"]["privacyStatus"], video["status"]["selfDeclaredMadeForKids"]), ("unlisted", False))
        self.assertTrue(video["contentDetails"]["hasCustomThumbnail"])
        self.assertEqual([t["srt"] for t in self.mundo.legendas["video1"]], [SRT])

    def test_rodar_de_novo_nao_repete_nada(self):
        self.enviar()
        antes = len(self.mundo.pedidos)
        self.assertEqual(self.enviar()[0], "https://youtu.be/video1")
        self.assertEqual({m for m, c in self.mundo.pedidos[antes:] if c != "/token"}, {"GET"})
        self.assertEqual(len(self.mundo.videos), 1)

    def test_continua_o_mesmo_envio_depois_de_cair(self):
        original = envio.mandar_pedaco

        def cair_no_terceiro(api, diario, arquivo, faixa):
            if faixa[0] == 2000:
                raise KeyboardInterrupt
            return original(api, diario, arquivo, faixa)

        with mock.patch.object(envio, "mandar_pedaco", cair_no_terceiro), self.assertRaises(KeyboardInterrupt):
            self.enviar()
        antes = len(self.mundo.pedidos)
        self.enviar()
        subidas = [p for p in self.mundo.pedidos[antes:] if p == ("PUT", VIDEOS)]
        self.assertEqual((len(self.mundo.sessoes), len(self.mundo.videos), len(subidas)), (1, 1, 2))
        self.assertEqual(self.mundo.videos["video1"]["bytes"], self.conteudo)

    def test_resposta_final_perdida_nao_cria_outro_video(self):
        self.perder_a_ultima_resposta()
        self.assertEqual(self.enviar()[0], "https://youtu.be/video1")
        self.assertEqual((len(self.mundo.sessoes), len(self.mundo.videos)), (1, 1))

    def test_resposta_perdida_no_meio_pergunta_de_onde_continuar(self):
        original = envio.mandar_pedaco

        def perder_a_resposta(api, diario, arquivo, faixa):
            if faixa[0] == 1000:
                self.mundo.falhas.append(("RESPOSTA", VIDEOS, 1))
            return original(api, diario, arquivo, faixa)

        with mock.patch.object(envio, "mandar_pedaco", perder_a_resposta):
            self.enviar()
        self.assertEqual(self.mundo.videos["video1"]["bytes"], self.conteudo)

    def test_resposta_da_legenda_perdida_nao_cria_outra(self):
        self.mundo.falhas.append(("RESPOSTA", LEGENDAS, 1))
        self.enviar()
        self.assertEqual(len(self.mundo.legendas["video1"]), 1)

    def test_erro_passageiro_espera_e_continua(self):
        self.mundo.falhas += [("PUT", VIDEOS, 503), ("PUT", VIDEOS, 500)]
        self.enviar()
        self.assertEqual(self.mundo.videos["video1"]["bytes"], self.conteudo)
        self.assertEqual(self.esperas, [2, 4])

    def test_erro_que_nao_passa_desiste(self):
        self.mundo.falhas += [("PUT", VIDEOS, 503)] * 9
        with self.assertRaises(FalhaPassageira):
            self.enviar()

    def test_sessao_vencida_depois_do_ultimo_pedaco_nao_reenvia(self):
        self.perder_a_ultima_resposta()
        with mock.patch.object(envio, "TENTATIVAS", 1), self.assertRaises(FalhaPassageira):
            self.enviar()
        self.mundo.sessoes.clear()
        self.recusa("já tem um vídeo com este título")
        self.mundo.videos.clear()
        self.recusa("não envio outro")
        self.assertEqual(self.mundo.sessoes, {})

    def test_sessao_vencida_antes_do_fim_recomeca_na_proxima(self):
        self.mundo.falhas.append(("PUT", VIDEOS, 404))
        self.recusa("venceu antes do fim")
        self.enviar()
        self.assertEqual(len(self.mundo.videos), 1)

    def test_token_vencido_e_renovado_no_meio(self):
        self.mundo.token_recusado = "acesso-1"
        self.enviar()
        self.assertEqual(self.mundo.tokens, 2)

    def test_dois_processos_nao_enviam_o_mesmo_video(self):
        with envio.abrir_diario(self.pasta, self.pacote):
            self.recusa("outro processo")


class Recusas(ComServidor):
    def sem_envio(self, trecho):
        self.recusa(trecho)
        self.assertNotIn(("POST", VIDEOS), self.mundo.pedidos)

    def test_pacote_reprovado(self):
        with mock.patch.object(pacote, "problemas", return_value=["ruim"]):
            self.sem_envio("ruim")
        self.assertEqual(self.mundo.pedidos, [])

    def test_titulo_que_ja_esta_no_canal(self):
        self.mundo.videos["velho"] = {"snippet": {"title": "I fix my codebase"}}
        self.sem_envio("youtu.be/velho")

    def test_canal_errado_sem_canal_ou_sem_telefone(self):
        self.mundo.canal["status"]["longUploadsStatus"] = "eligible"
        self.sem_envio("confirme o telefone")
        self.mundo.canal["id"] = "UCoutro"
        self.sem_envio("UCoutro")
        self.mundo.canal = None
        self.sem_envio("não tem canal")

    def test_pacote_mudado_depois_de_enviar(self):
        self.enviar()
        self.pacote = self.fazer_pacote(titulo="Outro")
        self.recusa("outro título")

    def test_leitura_acusa_o_que_o_youtube_mudou(self):
        self.enviar()
        video = self.mundo.videos["video1"]
        video["status"].update(privacyStatus="public", selfDeclaredMadeForKids=True)
        video["snippet"].update(title="x", description="y", channelId="z")
        erros = " ".join(self.enviar()[1])
        for campo in ("privacidade", "crianças", "título", "descrição", "canal"):
            self.assertIn(campo, erros)

    def test_processando_e_pendencia_e_recusa_e_erro(self):
        self.enviar()
        self.mundo.videos["video1"]["status"]["uploadStatus"] = "uploaded"
        self.assertEqual(self.enviar()[1:], ([], ["o YouTube ainda processa o vídeo"]))
        self.mundo.videos["video1"]["status"]["uploadStatus"] = "rejected"
        self.assertIn("recusou", self.enviar()[1][0])


class Destino(unittest.TestCase):
    def test_so_os_pedidos_da_lista_saem(self):
        api = Api(None)
        base = "https://youtube.googleapis.com"
        for metodo, url in (
            ("DELETE", base + "/youtube/v3/videos?id=1"), ("PUT", base + "/youtube/v3/videos?part=status"),
            ("POST", base + "/youtube/v3/playlists"), ("PUT", base + VIDEOS), ("POST", "https://exemplo.com" + VIDEOS),
            ("POST", "http://youtube.googleapis.com" + VIDEOS),
        ):
            with self.subTest(metodo=metodo, url=url), self.assertRaises(ErroDeEnvio):
                api.pedir(Pedido(metodo, url))
