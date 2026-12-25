import itertools
import json
import threading
import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import fila, item, redes, redes_falsas
from scripts.posts_x import test_redes as base
from scripts.video.publicar import acesso, youtube_falso
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import FalhaPassageira

AGORA, MINUTO, VIDEO = base.AGORA, base.MINUTO, base.VIDEO


class ComPacote(base.ComRedes):
    def pacote(self, video=VIDEO, titulo="Long one", descricao=b"All of it."):
        dados = {"video": "v.mp4", "titulo": titulo, "descricao": "d.txt", "miniatura": "m.png", "legenda": "l.srt"}
        dados |= {"canal": youtube_falso.CANAL, "privacidade": "unlisted", "para_criancas": False, "duracao_s": 2.5}
        srt = b"1\n00:00:00,000 --> 00:00:02,000\nHi\n"
        for nome, corpo in {"v.mp4": video, "d.txt": descricao, "m.png": b"\x89PNG1", "l.srt": srt, "p.json": json.dumps(dados).encode()}.items():
            (self.raiz / nome).write_bytes(corpo)

    def incluir_pacote(self, quando):
        pedido = {"origem": "aberta", "quando": quando.isoformat(), "pacote": str(self.raiz / "p.json"), "redes": {"youtube": {}}}
        return self.mexer(lambda e: item.incluir(e, pedido, self.pasta, AGORA - 60 * MINUTO))[0]["item"]

    def publicos(self):
        return [v for v in self.tubo.videos.values() if v["status"]["privacyStatus"] == "public"]


class Revisao559(ComPacote):
    def test_3a_parar_durante_a_ultima_leitura(self):
        for chave, rede in itertools.product(("PARAR", "PARADO", "LIGADO"), item.REDES):
            with self.subTest(f"{chave} {rede}"):
                self.setUp()
                self.ligar(rede)
                self.por(rede)
                original = self.redes[rede].achar

                def achar(post, original=original, rede=rede, chave=chave):
                    lido = original(post)
                    if chave == "LIGADO":
                        (self.pasta / f"LIGADO-{rede}").unlink()
                    else:
                        (self.pasta / ("PARAR" if chave == "PARAR" else f"PARADO-{rede}")).touch()
                    return lido

                with mock.patch.object(self.redes[rede], "achar", achar):
                    self.rodar()
                self.assertEqual(self.no_ar(rede), [])

    def test_3b_parar_entre_as_tentativas_do_youtube(self):
        self.ligar("youtube")
        self.por("youtube")
        api = self.redes["youtube"].api
        original, puts = api.pedir, []

        def pedir(pedido):
            if pedido.metodo == "PUT" and "upload_id" not in pedido.url:
                puts.append(1)
                if len(puts) == 1:
                    (self.pasta / "PARAR").touch()
                    raise FalhaPassageira("503")
            return original(pedido)

        with mock.patch.object(api, "pedir", pedir):
            self.rodar()
        self.assertEqual(self.no_ar("youtube"), [])

    def test_1a_video_trocado_depois_da_subida_e_novo_sim(self):
        self.ligar("youtube")
        with mock.patch.object(pacotes, "problemas", return_value=[]):
            self.pacote()
            numero = self.incluir_pacote(AGORA + 30 * MINUTO)
            self.assertEqual(self.votar(f"{numero}: Aprovar"), [])
            self.rodar()
            novo = VIDEO + b"consertado"
            self.pacote(video=novo)
            self.assertIn("não é o que foi aprovado", self.rodar(31)[0])
            self.votar(f"{numero}#2: Aprovar", AGORA + 32 * MINUTO)
            self.rodar(33)
        for video in self.publicos():
            self.assertEqual(bytes(video["bytes"]), novo, "ficou público o vídeo VELHO, com o sim dado ao novo")

    def test_1b_pacote_mudou_entre_a_fila_e_o_sim(self):
        self.ligar("youtube")
        with mock.patch.object(pacotes, "problemas", return_value=[]):
            self.pacote()
            numero = self.incluir_pacote(AGORA)
            self.pacote(titulo="Another title", descricao=b"Never shown.", video=VIDEO + b"outro")
            self.votar(f"{numero}: Aprovar")
            self.rodar()
        na_fila = (self.posts()["youtube"]["titulo"], self.posts()["youtube"]["partes"][0])
        fora = [(v["snippet"]["title"], v["snippet"]["description"]) for v in self.publicos()]
        self.assertIn(fora, ([], [na_fila]))

    def test_1c_anexo_trocado_no_disco_antes_do_sim(self):
        self.ligar("tiktok")
        numero = self.por("tiktok", sim=False)
        item.arquivo(self.posts()["tiktok"], self.pasta).write_bytes(VIDEO + b"outro")
        self.votar(f"{numero}: Aprovar")
        self.rodar()
        self.assertEqual(self.no_ar("tiktok"), [])

    def test_2a_facebook_ainda_processando_com_resposta_perdida(self):
        self.ligar("facebook")
        original = redes_falsas.Atendente.reel_ler

        def lendo(atendente, mundo, caminho):
            codigo, dados = original(atendente, mundo, caminho)
            if "status" in dados and mundo.reels[caminho.split("/")[-1]]["publicado"] and self.processando:
                dados["status"] |= {"video_status": "processing", "processing_phase": {"status": "in_progress"}, "publishing_phase": {"status": "not_started"}}
            return codigo, dados

        self.processando = True
        self.mundo.falhas["reel_finish"] = ["cai depois"]
        with mock.patch.object(redes_falsas.Atendente, "reel_ler", lendo):
            numero = self.por("facebook")
            self.rodar()
            self.rodar(15)
            self.processando = False
            self.votar(f"{numero}#2: Aprovar", AGORA + 20 * MINUTO)
            self.rodar(21)
        self.assertEqual(len(self.no_ar("facebook")), 1)

    def test_2b_duas_execucoes_ao_mesmo_tempo(self):
        self.ligar(*item.REDES)
        self.por(*item.REDES)
        linhas = [threading.Thread(target=self.rodar) for _ in range(4)]
        [linha.start() for linha in linhas]
        [linha.join() for linha in linhas]
        self.assertEqual([len(self.no_ar(rede)) for rede in item.REDES], [1] * 5)

    def test_2c_queda_depois_de_publicar_antes_de_gravar(self):
        for rede in item.REDES:
            with self.subTest(rede):
                self.setUp()
                self.ligar(rede)
                self.por(rede)
                original = self.redes[rede].publicar

                def morrer(*dados, original=original):
                    original(*dados)
                    raise KeyboardInterrupt

                with mock.patch.object(self.redes[rede], "publicar", morrer), self.assertRaises(KeyboardInterrupt):
                    self.rodar()
                for minutos in (5, 20, 60, 90):
                    self.rodar(minutos)
                self.assertEqual((len(self.no_ar(rede)), self.posts()[rede]["estado"]), (1, "publicado"))

    def test_1d_subida_lenta_passa_das_2_horas(self):
        self.ligar("tiktok")
        self.por("tiktok")
        original, hora = self.redes["tiktok"].subir, [AGORA + 110 * MINUTO]

        class Relogio(base.datetime):
            @classmethod
            def now(cls, tz=None):
                return hora[0]

        def subir(*dados):
            hora[0] += timedelta(minutes=60)
            return original(*dados)

        with mock.patch.object(self.redes["tiktok"], "subir", subir), mock.patch.object(redes, "datetime", Relogio):
            redes.rodar(self.pasta, None, self.redes)
        self.assertEqual(self.no_ar("tiktok"), [], "saiu 2h50 depois do horário aprovado")

    def test_5_chave_estragada_nao_vaza(self):
        segredo = "SEGREDO123"
        acesso.gravar(self.segredos / "chave.json", {"chave": segredo + "\n"})
        acesso.gravar(self.segredos / "pagina.json", {"pagina": "777", "token": segredo + "\n"})
        self.ligar("tiktok", "facebook")
        self.por("tiktok", "facebook")
        try:
            avisos = str(self.rodar())
        except Exception as erro:
            avisos = repr(erro)
        self.assertNotIn(segredo, avisos + json.dumps(fila.ler(self.pasta)))

    def test_6_instalacao_nova_nao_abre_conexao(self):
        self.por(*item.REDES)
        with mock.patch("http.client.HTTPConnection.connect", side_effect=AssertionError("abriu conexão")), mock.patch.object(redes.uso, "ligado", return_value=False):
            self.assertEqual(self.rodar(), [])
            self.ligar("youtube")
            self.assertEqual(self.rodar(), [])
        self.assertEqual((self.mundo.pedidos, self.tubo.videos), ([], {}))


class DepoisDoConserto(ComPacote):
    def test_pacote_trocado_sai_com_o_novo_sim_e_so_o_novo(self):
        self.ligar("youtube")
        with mock.patch.object(pacotes, "problemas", return_value=[]):
            self.pacote()
            numero = self.incluir_pacote(AGORA + 30 * MINUTO)
            self.votar(f"{numero}: Aprovar")
            self.rodar()
            self.pacote(video=VIDEO + b"novo", titulo="New one")
            self.assertIn("apague no canal a subida antiga", self.rodar(31)[0])
            self.assertEqual((self.posts()["youtube"]["titulo"], "midia" in self.posts()["youtube"]), ("New one", False))
            self.assertEqual(self.votar(f"{numero}#2: Aprovar", AGORA + 32 * MINUTO), [])
            self.rodar(33)
        self.assertEqual([(v["snippet"]["title"], bytes(v["bytes"])) for v in self.publicos()], [("New one", VIDEO + b"novo")])

    def test_o_sim_recusado_por_mudanca_nao_vale_de_novo(self):
        self.ligar("youtube")
        with mock.patch.object(pacotes, "problemas", return_value=[]):
            self.pacote()
            numero = self.incluir_pacote(AGORA)
            self.pacote(titulo="Another title")
            self.assertIn(f"o novo sim é para {numero}#2", self.votar(f"{numero}: Aprovar")[0])
            self.assertIn("pedido antigo", self.votar(f"{numero}: Aprovar")[0])
            self.assertEqual(self.votar(f"{numero}#2: Aprovar"), [])
            self.rodar()
        self.assertEqual([v["snippet"]["title"] for v in self.publicos()], ["Another title"])

    def test_desligar_na_ultima_hora_e_religar_publica_uma_vez(self):
        for rede in item.REDES:
            with self.subTest(rede):
                self.ligar(rede)
                self.por(rede)
                original = self.redes[rede].achar

                def achar(post, original=original):
                    (self.pasta / "PARAR").touch()
                    return original(post)

                with mock.patch.object(self.redes[rede], "achar", achar):
                    self.assertEqual(self.rodar(), [])
                self.assertEqual((self.posts()[rede]["estado"], fila.ler(self.pasta)["registro"]), ("aprovado", []))
                (self.pasta / "PARAR").unlink()
                self.rodar(5)
                self.rodar(10)
                self.assertEqual((self.posts()[rede]["estado"], len(self.no_ar(rede))), ("publicado", 1))
                self.setUp()

    def test_desligar_enquanto_o_youtube_renova_o_acesso_segura(self):
        self.ligar("youtube")
        self.por("youtube")
        api = self.redes["youtube"].api
        original = api.credencial.token

        def token(renovar=False):
            if api.antes_de_publicar:
                (self.pasta / "PARAR").touch()
            return original(renovar)

        with mock.patch.object(api.credencial, "token", token):
            self.rodar()
        self.assertEqual((self.no_ar("youtube"), self.posts()["youtube"]["estado"]), ([], "aprovado"))

    def test_facebook_sem_estado_claro_continua_em_duvida(self):
        self.ligar("facebook")
        self.mundo.falhas["reel_finish"] = ["cai"]
        self.por("facebook")
        self.rodar()
        parado = {"publishing_phase": {"status": "not_started"}}
        for minutos, status in enumerate(({}, parado, parado | {"video_status": "processing"}, parado | {"video_status": "upload_complete"}), 15):
            with self.subTest(status), mock.patch.object(self.redes["facebook"], "_status", return_value=status):
                self.rodar(minutos)
                self.assertEqual(self.posts()["facebook"]["estado"], "duvida")


if __name__ == "__main__":
    unittest.main()
