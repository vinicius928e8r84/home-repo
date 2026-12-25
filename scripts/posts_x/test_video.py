import json
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import api, fila, publicar
from scripts.posts_x.test_publicar import AGORA, Base

VIDEO = b"\x00\x00\x00\x18ftypisom um corte curto"


class ComVideo(Base):
    def mp4(self, conteudo=VIDEO, nome="corte.mp4"):
        arquivo = self.raiz / nome
        arquivo.write_bytes(conteudo)
        return str(arquivo)

    def durante_a_subida(self, acao):
        original = type(self.api)._subir_video

        def subir(*dados):
            acao()
            return original(self.api, *dados)

        self.api._subir_video = subir


class Video(ComVideo):
    def test_o_corte_aprovado_sobe_inteiro_em_pedacos_e_espera_ficar_pronto(self):
        numero = self.por("um", imagem=self.mp4())
        self.x.processamento = ["pending", "in_progress", "succeeded"]
        with mock.patch.object(api, "PEDACO", 8):
            self.assertEqual(self.rodar(), [])
        self.assertEqual(self.x.videos, [VIDEO])
        indices = [c["segment_index"] for rota, c in self.x.pedidos if rota == "video_pedaco"]
        self.assertEqual(indices, list(range(len(indices))))
        self.assertGreater(len(indices), 1)
        self.assertEqual(sum(rota == "andamento" for rota, _ in self.x.pedidos), 2)
        self.assertEqual(self.x.postados(), [{"text": "um", "media": {"media_ids": ["v1"]}}])
        self.assertEqual(self.post(numero)["estado"], "publicado")

    def test_video_que_o_x_nao_processa_ou_demora_nao_vira_post(self):
        for processamento, motivo in ((["failed"], "processar"), (["pending"] * 40, "a tempo")):
            numero = self.por(motivo, imagem=self.mp4())
            self.x.processamento = processamento
            self.assertIn(motivo, self.rodar()[0])
            self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))

    def test_botao_de_parar_durante_a_subida(self):
        numero = self.por("um", imagem=self.mp4())
        original = self.api._subir_video

        def subir_e_parar(*dados):
            (self.pasta / "PARAR").touch()
            return original(*dados)

        self.api._subir_video = subir_e_parar
        self.assertIn("botão de parar", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))

    def test_video_trocado_volta_para_aprovacao(self):
        numero = self.por("um", imagem=self.mp4())
        (self.pasta / "anexos" / self.post(numero)["anexo"]).write_bytes(VIDEO + b"!")
        self.assertIn("não é o que foi aprovado", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_arquivo_que_nao_e_o_que_a_extensao_diz_nao_entra(self):
        estado = fila.ler(self.pasta)
        for anexo in (self.mp4(b"nada de video"), self.mp4(VIDEO, "corte.png")):
            pedido = {"partes": ["um"], "anexo": anexo}
            self.assertRaises(ValueError, fila.incluir, estado, pedido, self.pasta, AGORA)


class DuranteASubida(ComVideo):
    def setUp(self):
        super().setUp()
        pasta = mock.patch.object(fila, "PASTA", self.pasta)
        pasta.start()
        self.addCleanup(pasta.stop)

    def comandar(self, *comando):
        linha = threading.Thread(target=linha_de_comando.main, args=(comando,))
        linha.start()
        self.addCleanup(linha.join)
        linha.join(2)

    def votar(self, votos):
        arquivo = self.raiz / "votos.txt"
        arquivo.write_text(votos, encoding="utf-8")
        self.comandar("votos", str(arquivo))

    def rodar_votando(self, votos):
        self.durante_a_subida(lambda: self.votar(votos))
        return self.rodar()

    def test_o_que_ele_postou_na_mao_nao_sai_de_novo(self):
        numero = self.por("um", imagem=self.mp4())
        self.durante_a_subida(lambda: self.x.publicar({"text": "um"}))
        avisos = self.rodar()
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "publicado"))
        self.assertIn("já estava na conta", avisos[0])

    def test_o_que_outro_caminho_anotou_no_registro_nao_sai_de_novo(self):
        numero = self.por("um", imagem=self.mp4())
        linha = {"quando": AGORA.isoformat(), "rede": "x", "conta": "fromvinicius", "peca": None, "chave": "um", "id": "9"}
        self.durante_a_subida(lambda: (self.pasta / "saiu.jsonl").write_text(json.dumps(linha) + "\n"))
        avisos = self.rodar()
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))
        self.assertIn("28 dias", avisos[0])

    def test_o_nao_dito_vale(self):
        numero = self.por("um", imagem=self.mp4())
        avisos = self.rodar_votando(f"{numero}: Não")
        self.assertEqual((self.x.postados(), self.post(numero)["estado"], avisos), ([], "recusado", []))

    def test_o_nao_vale_mesmo_se_a_subida_falhar(self):
        numero = self.por("um", imagem=self.mp4())
        self.x.falhas["video_fim"] = ["cai"]
        avisos = self.rodar_votando(f"{numero}: Não")
        self.assertEqual((self.x.postados(), self.post(numero)["estado"], avisos), ([], "recusado", []))

    def test_desligar_o_caminho_segura_o_post(self):
        numero = self.por("um", imagem=self.mp4())
        self.durante_a_subida((self.pasta / "LIGADO-api").unlink)
        self.assertEqual(self.rodar(), [])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "aprovado"))

    def test_o_anexo_ja_pago_nao_conta_de_novo_no_teto(self):
        self.mexer(lambda e: e["gasto"].update({"2025-12-20": 1.878}))
        self.por("um", imagem=self.mp4())
        self.assertEqual((self.rodar(), len(self.x.postados())), ([], 1))

    def test_o_nao_sem_numero_para_tudo(self):
        numero = self.por("um", imagem=self.mp4())
        avisos = self.rodar_votando("o do vídeo: Não")
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))
        self.assertIn("botão de parar", avisos[0])

    def test_trocar_para_o_site_nao_leva_o_video_da_api(self):
        numero = self.por("um", imagem=self.mp4())
        (self.pasta / "LIGADO-site").touch()
        self.durante_a_subida(lambda: self.comandar("caminho", "site", numero))
        self.assertEqual((self.rodar(), self.x.postados(), self.site.enviados), ([], [], []))
        self.rodar()
        self.assertEqual((self.x.postados(), self.site.enviados), ([], ["um"]))

    def test_queda_do_processo_para_o_post_sem_subir_de_novo(self):
        numero = self.por("um", imagem=self.mp4())
        self.durante_a_subida(mock.Mock(side_effect=SystemExit))
        self.assertRaises(SystemExit, self.rodar)
        self.assertIn("caiu durante a subida", self.rodar()[0])
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "parado"))

    def test_outra_rodada_espera_esta_acabar(self):
        numero = self.por("um", imagem=self.mp4())
        outra = threading.Thread(target=self.rodar)
        self.durante_a_subida(lambda: (outra.start(), outra.join(0.3)))
        self.assertEqual(self.rodar(), [])
        outra.join()
        self.assertEqual((len(self.x.videos), len(self.x.postados()), self.post(numero)["estado"]), (1, 1, "publicado"))


class EsperaDepoisDoEnvio(ComVideo):
    def passar(self, **tempo):
        self.x.agora += timedelta(**tempo)

    def rodar_no_relogio(self):
        relogio = mock.Mock(wraps=datetime)
        relogio.now.side_effect = lambda: self.x.agora
        with mock.patch.object(publicar, "datetime", relogio):
            return publicar.rodar(self.pasta, None, {"api": self.api})

    def ler_a_conta_devagar(self):
        original = type(self.api).procurar

        def procurar(*dados):
            self.passar(minutes=12)
            return original(self.api, *dados)

        self.api.procurar = procurar

    def test_os_10_minutos_contam_do_envio_e_nao_do_comeco_da_rodada(self):
        for demora in (lambda: self.durante_a_subida(lambda: self.passar(minutes=12)), self.ler_a_conta_devagar):
            self.setUp()
            numero = self.por("um", imagem=self.mp4())
            self.x.agora, self.x.atraso = AGORA, timedelta(seconds=60)
            self.x.falhas["post"] = ["cai_depois"]
            demora()
            self.assertIn("Não sei se saiu", self.rodar_no_relogio()[0])
            self.api = api.Api(self.api.entrar, self.x.base, self.api.parar)
            self.passar(seconds=5)
            resposta = self.retomar(numero, self.x.agora)
            self.passar(seconds=15)
            self.rodar_no_relogio()
            self.assertEqual(len(self.x.postados()), 1, resposta)
            self.assertIn("espere 10 minutos", resposta)
            self.passar(minutes=10)
            self.assertIn("publicado, 1 de 1", self.retomar(numero, self.x.agora))


if __name__ == "__main__":
    unittest.main()
